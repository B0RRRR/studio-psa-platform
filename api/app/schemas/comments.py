"""Схемы комментариев к задачам."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class CommentCreate(BaseModel):
    """Создание комментария к задаче; пустой текст отсекается CHECK-ограничением БД."""

    model_config = ConfigDict(extra="forbid")

    author_id: int = Field(..., description="Идентификатор автора (пользователя)")
    body: str = Field(..., min_length=1, max_length=5000, description="Текст комментария")


class CommentUpdate(BaseModel):
    """Изменение текста комментария."""

    model_config = ConfigDict(extra="forbid")

    body: str = Field(..., min_length=1, max_length=5000, description="Новый текст комментария")


class CommentOut(BaseModel):
    """Комментарий в ответе API."""

    comment_id: int
    task_id: int
    author_id: int
    author_name: str | None = Field(default=None, description="ФИО автора (users.full_name)")
    body: str
    created_at: datetime
