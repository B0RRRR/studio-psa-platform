"""Схемы сценария перехода статуса задачи с комментарием."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.comments import CommentOut
from app.schemas.tasks import TaskCard


class TaskTransition(BaseModel):
    """Запрос на смену статуса задачи с необязательным комментарием."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["todo", "in_progress", "review", "done"] = Field(..., description="Новый статус задачи")
    comment: str | None = Field(
        default=None, min_length=1, max_length=5000, description="Комментарий к переходу (необязательно)"
    )
    author_id: int | None = Field(default=None, description="Автор комментария; обязателен, если передан комментарий")

    @model_validator(mode="after")
    def _author_required_with_comment(self) -> TaskTransition:
        if self.comment is not None and self.author_id is None:
            raise ValueError("author_id обязателен, если передан комментарий")
        return self


class StatusHistoryOut(BaseModel):
    """Запись истории смены статусов (task_status_history)."""

    history_id: int
    task_id: int
    old_status: str | None = Field(default=None, description="Предыдущий статус (NULL для начальной записи)")
    new_status: str
    changed_at: datetime
    changed_by: int | None = Field(default=None, description="Пользователь, изменивший статус")


class TaskTransitionOut(BaseModel):
    """Результат перехода: карточка задачи, созданный комментарий и последние записи истории."""

    task: TaskCard
    comment: CommentOut | None = Field(default=None, description="Созданный комментарий, если он был передан")
    history: list[StatusHistoryOut] = Field(description="Последние 10 записей истории задачи, новые первыми")
