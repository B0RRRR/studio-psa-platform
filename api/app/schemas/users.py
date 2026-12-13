"""Схемы сотрудников (таблица users): создание, частичное обновление и ответ API."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class UserCreate(BaseModel):
    """Тело запроса на создание пользователя."""

    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(..., min_length=1, max_length=100, description="Полное имя")
    email: str = Field(..., max_length=100, description="Адрес электронной почты (уникальный)")


class UserUpdate(BaseModel):
    """Тело запроса на частичное обновление пользователя (передаются только изменяемые поля)."""

    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, min_length=1, max_length=100, description="Полное имя")
    email: str | None = Field(default=None, max_length=100, description="Адрес электронной почты (уникальный)")


class UserOut(BaseModel):
    """Представление пользователя в ответе API."""

    user_id: int = Field(..., description="Идентификатор пользователя")
    full_name: str = Field(..., description="Полное имя")
    email: str = Field(..., description="Адрес электронной почты")
    created_at: datetime = Field(..., description="Дата и время создания записи")
