"""Эндпоинты комментариев к задачам."""

from __future__ import annotations

from typing import Any

import psycopg
from fastapi import APIRouter, Depends, Query, Response
from psycopg import sql

from app.db import get_tx
from app.listing import COMMON_ERROR_RESPONSES, PageParams, fetch_page, not_found, order_by_sql
from app.schemas.comments import CommentCreate, CommentOut, CommentUpdate
from app.schemas.common import PaginatedResponse, SortDir

router = APIRouter(tags=["comments"])

COMMENT_SELECT = (
    "SELECT c.comment_id, c.task_id, c.author_id, u.full_name AS author_name, c.body, c.created_at "
    "FROM comments c JOIN users u ON u.user_id = c.author_id"
)

COMMENT_SORT_FIELDS: dict[str, str] = {
    "created_at": "q.created_at",
    "comment_id": "q.comment_id",
}


def fetch_comment(conn: psycopg.Connection[dict[str, Any]], comment_id: int) -> dict[str, Any] | None:
    """Возвращает комментарий с именем автора или None, если комментарий не найден."""
    return conn.execute(
        sql.SQL("{base} WHERE c.comment_id = %(comment_id)s").format(base=sql.SQL(COMMENT_SELECT)),
        {"comment_id": comment_id},
    ).fetchone()


@router.get(
    "/api/tasks/{task_id}/comments",
    response_model=PaginatedResponse[CommentOut],
    summary="Список комментариев к задаче с постраничной выдачей и сортировкой",
    responses=COMMON_ERROR_RESPONSES,
)
def list_comments(
    task_id: int,
    sort_by: str | None = Query(None, description="Поле сортировки: created_at или comment_id"),
    sort_dir: SortDir = SortDir.asc,
    page: PageParams = Depends(PageParams),
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> PaginatedResponse[CommentOut]:
    task = conn.execute(
        "SELECT task_id FROM tasks WHERE task_id = %(task_id)s", {"task_id": task_id}
    ).fetchone()
    if task is None:
        raise not_found("Задача", task_id)

    order_by = order_by_sql(sort_by, sort_dir, COMMENT_SORT_FIELDS, "q.created_at", tiebreak="q.comment_id")
    return fetch_page(
        conn,
        sql.SQL(COMMENT_SELECT),
        [sql.SQL("q.task_id = %(task_id)s")],
        {"task_id": task_id},
        order_by,
        page,
    )


@router.post(
    "/api/tasks/{task_id}/comments",
    response_model=CommentOut,
    status_code=201,
    summary="Добавить комментарий к задаче",
    responses=COMMON_ERROR_RESPONSES,
)
def create_comment(
    task_id: int,
    payload: CommentCreate,
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> CommentOut:
    row = conn.execute(
        "INSERT INTO comments (task_id, author_id, body) "
        "VALUES (%(task_id)s, %(author_id)s, %(body)s) RETURNING comment_id",
        {"task_id": task_id, "author_id": payload.author_id, "body": payload.body},
    ).fetchone()
    assert row is not None
    comment = fetch_comment(conn, row["comment_id"])
    assert comment is not None
    return CommentOut(**comment)


@router.patch(
    "/api/comments/{comment_id}",
    response_model=CommentOut,
    summary="Изменить текст комментария",
    responses=COMMON_ERROR_RESPONSES,
)
def update_comment(
    comment_id: int,
    payload: CommentUpdate,
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> CommentOut:
    row = conn.execute(
        "UPDATE comments SET body = %(body)s WHERE comment_id = %(comment_id)s RETURNING comment_id",
        {"body": payload.body, "comment_id": comment_id},
    ).fetchone()
    if row is None:
        raise not_found("Комментарий", comment_id)
    comment = fetch_comment(conn, comment_id)
    assert comment is not None
    return CommentOut(**comment)


@router.delete(
    "/api/comments/{comment_id}",
    status_code=204,
    summary="Удалить комментарий",
    responses=COMMON_ERROR_RESPONSES,
)
def delete_comment(
    comment_id: int,
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> Response:
    row = conn.execute(
        "DELETE FROM comments WHERE comment_id = %(comment_id)s RETURNING comment_id",
        {"comment_id": comment_id},
    ).fetchone()
    if row is None:
        raise not_found("Комментарий", comment_id)
    return Response(status_code=204)
