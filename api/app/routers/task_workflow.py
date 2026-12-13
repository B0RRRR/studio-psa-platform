"""Сценарий 3: смена статуса задачи с комментарием в одной транзакции."""

from __future__ import annotations

from typing import Any

import psycopg
from fastapi import APIRouter, Depends

from app.db import get_tx
from app.listing import COMMON_ERROR_RESPONSES, not_found
from app.routers.comments import fetch_comment
from app.routers.tasks import fetch_task_card
from app.schemas.comments import CommentOut
from app.schemas.task_workflow import StatusHistoryOut, TaskTransition, TaskTransitionOut

router = APIRouter(tags=["scenarios"])

HISTORY_LIMIT = 10


@router.post(
    "/api/tasks/{task_id}/transition",
    response_model=TaskTransitionOut,
    summary="Перевести задачу в новый статус с комментарием",
    description="""
**Бизнес-сценарий.** Исполнитель или менеджер переводит задачу в новый статус и, при желании,
оставляет комментарий. Смена статуса и комментарий выполняются в **одной транзакции**.

**Изменяемые таблицы:**
- `tasks` — обновляется статус (триггер выставляет `completed_at`);
- `task_status_history` — запись о переходе создаётся триггером;
- `comments` — новый комментарий (если передан);
- `audit_log` — запись аудита создаётся триггером.

Чтобы в истории фиксировался автор изменения, передавайте заголовок `X-User-Id`.

**Ошибки (при любой ошибке ничего не сохраняется):**
- `PM001` / `PM002` — недопустимый переход статуса (правила проверяет триггер БД);
- `23514` — пустой (из пробелов) комментарий нарушает CHECK, откатывается и смена статуса;
- `23503` — неизвестный автор комментария;
- `404` — задача не найдена.
""",
    responses=COMMON_ERROR_RESPONSES,
)
def transition_task(
    task_id: int,
    payload: TaskTransition,
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> TaskTransitionOut:
    row = conn.execute(
        "UPDATE tasks SET status = %(status)s WHERE task_id = %(task_id)s RETURNING task_id",
        {"status": payload.status, "task_id": task_id},
    ).fetchone()
    if row is None:
        raise not_found("Задача", task_id)

    comment: CommentOut | None = None
    if payload.comment is not None:
        created = conn.execute(
            "INSERT INTO comments (task_id, author_id, body) "
            "VALUES (%(task_id)s, %(author_id)s, %(body)s) RETURNING comment_id",
            {"task_id": task_id, "author_id": payload.author_id, "body": payload.comment},
        ).fetchone()
        assert created is not None
        comment_row = fetch_comment(conn, created["comment_id"])
        assert comment_row is not None
        comment = CommentOut(**comment_row)

    card = fetch_task_card(conn, task_id)
    assert card is not None
    history = conn.execute(
        "SELECT history_id, task_id, old_status, new_status, changed_at, changed_by "
        "FROM task_status_history WHERE task_id = %(task_id)s "
        "ORDER BY changed_at DESC, history_id DESC LIMIT %(limit)s",
        {"task_id": task_id, "limit": HISTORY_LIMIT},
    ).fetchall()
    return TaskTransitionOut(
        task=card,
        comment=comment,
        history=[StatusHistoryOut(**h) for h in history],
    )
