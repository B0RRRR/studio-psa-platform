"""Задачи: CRUD и главная коллекция с фильтрами, сортировкой и пагинацией."""

from __future__ import annotations

from datetime import date
from typing import Any, Literal

import psycopg
from fastapi import APIRouter, Depends, Query, Response
from psycopg import sql

from app.db import get_tx
from app.errors import AppError
from app.listing import COMMON_ERROR_RESPONSES, PageParams, fetch_page, not_found, order_by_sql
from app.schemas.common import PaginatedResponse, SortDir
from app.schemas.tasks import TaskCard, TaskCreate, TaskUpdate

router = APIRouter(prefix="/api/tasks", tags=["tasks"])

SORT_FIELDS = {
    "task_id": "q.task_id",
    "priority": "q.priority",
    "due_date": "q.due_date",
    "created_at": "q.created_at",
    "status": "q.status",
    "estimate_hours": "q.estimate_hours",
    "title": "q.title",
}


def fetch_task_card(conn: psycopg.Connection[dict[str, Any]], task_id: int) -> dict[str, Any] | None:
    return conn.execute("SELECT * FROM v_task_cards WHERE task_id = %(id)s", {"id": task_id}).fetchone()


@router.get(
    "",
    response_model=PaginatedResponse[TaskCard],
    summary="Список задач с фильтрами, сортировкой и пагинацией",
    description="Главная коллекция задач поверх представления v_task_cards. Все фильтры необязательны и объединяются через AND.",
    responses=COMMON_ERROR_RESPONSES,
)
def list_tasks(
    project_id: int | None = Query(None, description="Идентификатор проекта"),
    project_code: str | None = Query(None, max_length=5, description="Код проекта"),
    status: list[Literal["todo", "in_progress", "review", "done"]] | None = Query(
        None, description="Статусы задач (можно передать несколько)"
    ),
    assignee_id: int | None = Query(None, description="Идентификатор исполнителя"),
    unassigned: bool | None = Query(None, description="true — только без исполнителя, false — только с исполнителем"),
    sprint_id: int | None = Query(None, description="Идентификатор спринта"),
    priority_max: int | None = Query(None, ge=1, le=5, description="Максимальное значение приоритета (включительно)"),
    overdue: bool | None = Query(None, description="Признак просроченности задачи"),
    due_from: date | None = Query(None, description="Срок выполнения не раньше (включительно)"),
    due_to: date | None = Query(None, description="Срок выполнения не позже (включительно)"),
    q: str | None = Query(None, description="Подстрока в названии задачи (без учёта регистра)"),
    sort_by: str | None = Query(None, description=f"Поле сортировки: {', '.join(SORT_FIELDS)}"),
    sort_dir: SortDir = SortDir.asc,
    page: PageParams = Depends(PageParams),
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> dict[str, Any]:
    if due_from is not None and due_to is not None and due_from > due_to:
        raise AppError(422, "INVALID_RANGE", "due_from не может быть позже due_to")

    where: list[sql.Composable] = []
    params: dict[str, object] = {}

    if project_id is not None:
        where.append(sql.SQL("q.project_id = %(project_id)s"))
        params["project_id"] = project_id
    if project_code is not None:
        where.append(sql.SQL("q.project_code = %(project_code)s"))
        params["project_code"] = project_code
    if status:
        where.append(sql.SQL("q.status = ANY(%(status)s)"))
        params["status"] = list(status)
    if assignee_id is not None:
        where.append(sql.SQL("q.assignee_id = %(assignee_id)s"))
        params["assignee_id"] = assignee_id
    if unassigned is not None:
        where.append(sql.SQL("q.assignee_id IS NULL" if unassigned else "q.assignee_id IS NOT NULL"))
    if sprint_id is not None:
        where.append(sql.SQL("q.sprint_id = %(sprint_id)s"))
        params["sprint_id"] = sprint_id
    if priority_max is not None:
        where.append(sql.SQL("q.priority <= %(priority_max)s"))
        params["priority_max"] = priority_max
    if overdue is not None:
        where.append(sql.SQL("q.overdue = %(overdue)s"))
        params["overdue"] = overdue
    if due_from is not None:
        where.append(sql.SQL("q.due_date >= %(due_from)s"))
        params["due_from"] = due_from
    if due_to is not None:
        where.append(sql.SQL("q.due_date <= %(due_to)s"))
        params["due_to"] = due_to
    if q:
        where.append(sql.SQL("q.title ILIKE %(q)s"))
        params["q"] = f"%{q}%"

    order_by = order_by_sql(sort_by, sort_dir, SORT_FIELDS, "q.task_id", tiebreak="q.task_id")
    return fetch_page(conn, sql.SQL("SELECT * FROM v_task_cards"), where, params, order_by, page)


@router.get(
    "/{task_id}",
    response_model=TaskCard,
    summary="Карточка задачи",
    responses=COMMON_ERROR_RESPONSES,
)
def get_task(task_id: int, conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx)) -> dict[str, Any]:
    row = fetch_task_card(conn, task_id)
    if row is None:
        raise not_found("Задача", task_id)
    return row


@router.post(
    "",
    status_code=201,
    response_model=TaskCard,
    summary="Создать задачу",
    description="Новая задача всегда создаётся в статусе todo. Бизнес-правила (участие исполнителя в проекте, спринт проекта, ёмкость спринта) проверяются СУБД.",
    responses=COMMON_ERROR_RESPONSES,
)
def create_task(body: TaskCreate, conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx)) -> dict[str, Any]:
    data = body.model_dump(exclude_unset=True)
    columns = sql.SQL(", ").join(sql.Identifier(c) for c in data)
    values = sql.SQL(", ").join(sql.Placeholder(c) for c in data)
    row = conn.execute(
        sql.SQL("INSERT INTO tasks ({}) VALUES ({}) RETURNING task_id").format(columns, values), data
    ).fetchone()
    assert row is not None
    card = fetch_task_card(conn, row["task_id"])
    assert card is not None
    return card


@router.patch(
    "/{task_id}",
    response_model=TaskCard,
    summary="Частично обновить задачу",
    description="Изменяются только переданные поля. Статус через этот метод менять нельзя — используйте сценарий перехода статусов.",
    responses=COMMON_ERROR_RESPONSES,
)
def update_task(
    task_id: int, body: TaskUpdate, conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx)
) -> dict[str, Any]:
    data = body.model_dump(exclude_unset=True)
    if not data:
        raise AppError(422, "EMPTY_UPDATE", "Нет полей для обновления")
    assignments = sql.SQL(", ").join(sql.SQL("{} = {}").format(sql.Identifier(c), sql.Placeholder(c)) for c in data)
    row = conn.execute(
        sql.SQL("UPDATE tasks SET {} WHERE task_id = %(_id)s RETURNING task_id").format(assignments),
        {**data, "_id": task_id},
    ).fetchone()
    if row is None:
        raise not_found("Задача", task_id)
    card = fetch_task_card(conn, task_id)
    assert card is not None
    return card


@router.delete(
    "/{task_id}",
    status_code=204,
    summary="Удалить задачу",
    responses=COMMON_ERROR_RESPONSES,
)
def delete_task(task_id: int, conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx)) -> Response:
    row = conn.execute("DELETE FROM tasks WHERE task_id = %(id)s RETURNING task_id", {"id": task_id}).fetchone()
    if row is None:
        raise not_found("Задача", task_id)
    return Response(status_code=204)
