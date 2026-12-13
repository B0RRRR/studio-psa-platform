"""CRUD проектов и участников проекта (таблицы projects, project_members)."""

from __future__ import annotations

from typing import Any

import psycopg
from fastapi import APIRouter, Depends, Query
from psycopg import sql

from app.db import get_tx
from app.errors import AppError
from app.listing import COMMON_ERROR_RESPONSES, PageParams, fetch_page, not_found, order_by_sql
from app.schemas.common import PaginatedResponse, SortDir
from app.schemas.projects import (
    MemberCreate,
    MemberOut,
    MemberUpdate,
    ProjectCreate,
    ProjectOut,
    ProjectStatus,
    ProjectUpdate,
)

router = APIRouter(prefix="/api/projects", tags=["projects"])

PROJECT_COLUMNS = "project_id, name, description, owner_id, status, start_date, end_date, code, customer_id"

SORT_FIELDS: dict[str, str] = {
    "project_id": "q.project_id",
    "name": "q.name",
    "code": "q.code",
    "start_date": "q.start_date",
    "status": "q.status",
}


def _assignments(data: dict[str, Any]) -> sql.Composable:
    """Строит список «колонка = %(колонка)s» только из полей модели (имена не из пользовательского ввода)."""
    return sql.SQL(", ").join(
        sql.SQL("{} = {}").format(sql.Identifier(column), sql.Placeholder(column)) for column in data
    )


def _fetch_member(conn: psycopg.Connection[dict[str, Any]], project_id: int, user_id: int) -> dict[str, Any] | None:
    return conn.execute(
        """
        SELECT pm.project_id, pm.user_id, u.full_name, pm.role, pm.joined_at, pm.allocation_pct
        FROM project_members pm
        JOIN users u ON u.user_id = pm.user_id
        WHERE pm.project_id = %(project_id)s AND pm.user_id = %(user_id)s
        """,
        {"project_id": project_id, "user_id": user_id},
    ).fetchone()


@router.get(
    "",
    response_model=PaginatedResponse[ProjectOut],
    summary="Список проектов с фильтрами, сортировкой и пагинацией",
    responses=COMMON_ERROR_RESPONSES,
)
def list_projects(
    status: ProjectStatus | None = Query(default=None, description="Фильтр по статусу"),
    customer_id: int | None = Query(default=None, description="Фильтр по заказчику"),
    owner_id: int | None = Query(default=None, description="Фильтр по руководителю"),
    q: str | None = Query(default=None, min_length=1, max_length=150, description="Поиск по названию или коду"),
    sort_by: str | None = Query(default=None, description="Поле сортировки: project_id, name, code, start_date, status"),
    sort_dir: SortDir = SortDir.asc,
    page: PageParams = Depends(PageParams),
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> dict[str, Any]:
    where: list[sql.Composable] = []
    params: dict[str, Any] = {}
    if status is not None:
        where.append(sql.SQL("q.status = %(status)s"))
        params["status"] = status
    if customer_id is not None:
        where.append(sql.SQL("q.customer_id = %(customer_id)s"))
        params["customer_id"] = customer_id
    if owner_id is not None:
        where.append(sql.SQL("q.owner_id = %(owner_id)s"))
        params["owner_id"] = owner_id
    if q is not None:
        where.append(sql.SQL("(q.name ILIKE %(q)s OR q.code ILIKE %(q)s)"))
        params["q"] = f"%{q}%"
    order = order_by_sql(sort_by, sort_dir, SORT_FIELDS, "q.project_id", tiebreak="q.project_id")
    return fetch_page(conn, sql.SQL(f"SELECT {PROJECT_COLUMNS} FROM projects"), where, params, order, page)


@router.get(
    "/{project_id}",
    response_model=ProjectOut,
    summary="Получить проект по идентификатору",
    responses=COMMON_ERROR_RESPONSES,
)
def get_project(
    project_id: int,
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> dict[str, Any]:
    row = conn.execute(
        sql.SQL(f"SELECT {PROJECT_COLUMNS} FROM projects WHERE project_id = %(project_id)s"),
        {"project_id": project_id},
    ).fetchone()
    if row is None:
        raise not_found("Проект", project_id)
    return row


@router.post(
    "",
    response_model=ProjectOut,
    status_code=201,
    summary="Создать проект (руководитель добавляется участником с ролью manager)",
    responses=COMMON_ERROR_RESPONSES,
)
def create_project(
    body: ProjectCreate,
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> dict[str, Any]:
    created = conn.execute(
        """
        SELECT create_project(
            p_name => %(name)s,
            p_code => %(code)s,
            p_owner => %(owner_id)s,
            p_start => %(start_date)s,
            p_end => %(end_date)s,
            p_customer => %(customer_id)s,
            p_description => %(description)s
        ) AS project_id
        """,
        body.model_dump(),
    ).fetchone()
    assert created is not None
    row = conn.execute(
        sql.SQL(f"SELECT {PROJECT_COLUMNS} FROM projects WHERE project_id = %(project_id)s"),
        {"project_id": created["project_id"]},
    ).fetchone()
    assert row is not None
    return row


@router.patch(
    "/{project_id}",
    response_model=ProjectOut,
    summary="Частично обновить проект",
    responses=COMMON_ERROR_RESPONSES,
)
def update_project(
    project_id: int,
    body: ProjectUpdate,
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> dict[str, Any]:
    data = body.model_dump(exclude_unset=True)
    if not data:
        raise AppError(422, "EMPTY_UPDATE", "Нет полей для обновления")
    row = conn.execute(
        sql.SQL(f"UPDATE projects SET {{}} WHERE project_id = %(_id)s RETURNING {PROJECT_COLUMNS}").format(
            _assignments(data)
        ),
        {**data, "_id": project_id},
    ).fetchone()
    if row is None:
        raise not_found("Проект", project_id)
    return row


@router.delete(
    "/{project_id}",
    status_code=204,
    summary="Удалить проект",
    responses=COMMON_ERROR_RESPONSES,
)
def delete_project(
    project_id: int,
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> None:
    row = conn.execute(
        "DELETE FROM projects WHERE project_id = %(project_id)s RETURNING project_id",
        {"project_id": project_id},
    ).fetchone()
    if row is None:
        raise not_found("Проект", project_id)


@router.get(
    "/{project_id}/members",
    response_model=list[MemberOut],
    summary="Список участников проекта",
    responses=COMMON_ERROR_RESPONSES,
)
def list_members(
    project_id: int,
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> list[dict[str, Any]]:
    project = conn.execute(
        "SELECT project_id FROM projects WHERE project_id = %(project_id)s",
        {"project_id": project_id},
    ).fetchone()
    if project is None:
        raise not_found("Проект", project_id)
    return conn.execute(
        """
        SELECT pm.project_id, pm.user_id, u.full_name, pm.role, pm.joined_at, pm.allocation_pct
        FROM project_members pm
        JOIN users u ON u.user_id = pm.user_id
        WHERE pm.project_id = %(project_id)s
        ORDER BY pm.user_id
        """,
        {"project_id": project_id},
    ).fetchall()


@router.post(
    "/{project_id}/members",
    response_model=MemberOut,
    status_code=201,
    summary="Добавить участника в проект",
    responses=COMMON_ERROR_RESPONSES,
)
def add_member(
    project_id: int,
    body: MemberCreate,
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> dict[str, Any]:
    data: dict[str, Any] = {
        "project_id": project_id,
        "user_id": body.user_id,
        "role": body.role,
        "allocation_pct": body.allocation_pct,
    }
    # joined_at передаётся только если задан: иначе действует DEFAULT CURRENT_DATE из БД
    if body.joined_at is not None:
        data["joined_at"] = body.joined_at
    conn.execute(
        sql.SQL("INSERT INTO project_members ({}) VALUES ({}) RETURNING project_id").format(
            sql.SQL(", ").join(sql.Identifier(c) for c in data),
            sql.SQL(", ").join(sql.Placeholder(c) for c in data),
        ),
        data,
    ).fetchone()
    row = _fetch_member(conn, project_id, body.user_id)
    assert row is not None
    return row


@router.patch(
    "/{project_id}/members/{user_id}",
    response_model=MemberOut,
    summary="Изменить роль или аллокацию участника проекта",
    responses=COMMON_ERROR_RESPONSES,
)
def update_member(
    project_id: int,
    user_id: int,
    body: MemberUpdate,
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> dict[str, Any]:
    data = body.model_dump(exclude_unset=True)
    if not data:
        raise AppError(422, "EMPTY_UPDATE", "Нет полей для обновления")
    updated = conn.execute(
        sql.SQL("UPDATE project_members SET {} WHERE project_id = %(_pid)s AND user_id = %(_uid)s RETURNING user_id").format(
            _assignments(data)
        ),
        {**data, "_pid": project_id, "_uid": user_id},
    ).fetchone()
    if updated is None:
        raise not_found("Участник проекта", f"{project_id}/{user_id}")
    row = _fetch_member(conn, project_id, user_id)
    assert row is not None
    return row


@router.delete(
    "/{project_id}/members/{user_id}",
    status_code=204,
    summary="Удалить участника из проекта",
    responses=COMMON_ERROR_RESPONSES,
)
def delete_member(
    project_id: int,
    user_id: int,
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> None:
    row = conn.execute(
        "DELETE FROM project_members WHERE project_id = %(pid)s AND user_id = %(uid)s RETURNING user_id",
        {"pid": project_id, "uid": user_id},
    ).fetchone()
    if row is None:
        raise not_found("Участник проекта", f"{project_id}/{user_id}")
