"""CRUD сотрудников (таблица users)."""

from __future__ import annotations

from typing import Any

import psycopg
from fastapi import APIRouter, Depends, Query
from psycopg import sql

from app.db import get_tx
from app.errors import AppError
from app.listing import COMMON_ERROR_RESPONSES, PageParams, fetch_page, not_found, order_by_sql
from app.schemas.common import PaginatedResponse, SortDir
from app.schemas.users import UserCreate, UserOut, UserUpdate

router = APIRouter(prefix="/api/users", tags=["users"])

USER_COLUMNS = sql.SQL("user_id, full_name, email, created_at")

SORT_FIELDS = {
    "user_id": "q.user_id",
    "full_name": "q.full_name",
    "email": "q.email",
    "created_at": "q.created_at",
}


@router.get(
    "",
    response_model=PaginatedResponse[UserOut],
    summary="Список пользователей с поиском, сортировкой и пагинацией",
    responses=COMMON_ERROR_RESPONSES,
)
def list_users(
    q: str | None = Query(None, description="Поиск по полному имени или email (частичное совпадение)"),
    sort_by: str | None = Query(None, description="Поле сортировки: user_id, full_name, email, created_at"),
    sort_dir: SortDir = Query(SortDir.asc, description="Направление сортировки"),
    page: PageParams = Depends(PageParams),
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> dict[str, Any]:
    where: list[sql.Composable] = []
    params: dict[str, Any] = {}
    if q:
        where.append(sql.SQL("(q.full_name ILIKE %(q)s OR q.email ILIKE %(q)s)"))
        params["q"] = f"%{q}%"
    order = order_by_sql(sort_by, sort_dir, SORT_FIELDS, "q.user_id", tiebreak="q.user_id")
    return fetch_page(conn, sql.SQL("SELECT user_id, full_name, email, created_at FROM users"), where, params, order, page)


@router.get(
    "/{user_id}",
    response_model=UserOut,
    summary="Получить пользователя по идентификатору",
    responses=COMMON_ERROR_RESPONSES,
)
def get_user(
    user_id: int,
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> UserOut:
    row = conn.execute(
        sql.SQL("SELECT {} FROM users WHERE user_id = %(user_id)s").format(USER_COLUMNS),
        {"user_id": user_id},
    ).fetchone()
    if row is None:
        raise not_found("Пользователь", user_id)
    return UserOut(**row)


@router.post(
    "",
    response_model=UserOut,
    status_code=201,
    summary="Создать пользователя",
    responses=COMMON_ERROR_RESPONSES,
)
def create_user(
    body: UserCreate,
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> UserOut:
    row = conn.execute(
        sql.SQL("INSERT INTO users (full_name, email) VALUES (%(full_name)s, %(email)s) RETURNING {}").format(
            USER_COLUMNS
        ),
        body.model_dump(),
    ).fetchone()
    assert row is not None
    return UserOut(**row)


@router.patch(
    "/{user_id}",
    response_model=UserOut,
    summary="Частично обновить пользователя",
    responses=COMMON_ERROR_RESPONSES,
)
def update_user(
    user_id: int,
    body: UserUpdate,
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> UserOut:
    data = body.model_dump(exclude_unset=True)
    if not data:
        raise AppError(422, "EMPTY_UPDATE", "Нет полей для обновления")
    assignments = sql.SQL(", ").join(
        sql.SQL("{} = {}").format(sql.Identifier(c), sql.Placeholder(c)) for c in data
    )
    row = conn.execute(
        sql.SQL("UPDATE users SET {} WHERE user_id = %(_id)s RETURNING {}").format(assignments, USER_COLUMNS),
        {**data, "_id": user_id},
    ).fetchone()
    if row is None:
        raise not_found("Пользователь", user_id)
    return UserOut(**row)


@router.delete(
    "/{user_id}",
    status_code=204,
    summary="Удалить пользователя",
    responses=COMMON_ERROR_RESPONSES,
)
def delete_user(
    user_id: int,
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> None:
    row = conn.execute(
        "DELETE FROM users WHERE user_id = %(user_id)s RETURNING user_id",
        {"user_id": user_id},
    ).fetchone()
    if row is None:
        raise not_found("Пользователь", user_id)
    return None
