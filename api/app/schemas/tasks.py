"""Схемы задач: создание, частичное обновление и карточка (представление v_task_cards)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class TaskCreate(BaseModel):
    """Создание задачи. Статус не передаётся: новая задача всегда создаётся в статусе todo."""

    model_config = ConfigDict(extra="forbid")

    project_id: int = Field(..., description="Идентификатор проекта")
    title: str = Field(..., min_length=1, max_length=200, description="Название задачи (уникально в проекте)")
    description: str | None = Field(default=None, description="Описание задачи")
    priority: int = Field(default=3, ge=1, le=5, description="Приоритет от 1 до 5")
    estimate_hours: Decimal | None = Field(
        default=None, ge=0, max_digits=5, decimal_places=1, description="Оценка трудозатрат в часах"
    )
    due_date: date | None = Field(default=None, description="Срок выполнения")
    assignee_id: int | None = Field(default=None, description="Исполнитель (участник проекта)")
    sprint_id: int | None = Field(default=None, description="Спринт того же проекта")


class TaskUpdate(BaseModel):
    """Частичное обновление задачи. Статус меняется только через сценарий перехода статусов."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=200, description="Название задачи")
    description: str | None = Field(default=None, description="Описание задачи")
    priority: int | None = Field(default=None, ge=1, le=5, description="Приоритет от 1 до 5")
    estimate_hours: Decimal | None = Field(
        default=None, ge=0, max_digits=5, decimal_places=1, description="Оценка трудозатрат в часах"
    )
    due_date: date | None = Field(default=None, description="Срок выполнения")
    assignee_id: int | None = Field(default=None, description="Исполнитель (участник проекта)")
    sprint_id: int | None = Field(default=None, description="Спринт того же проекта")


class TaskCard(BaseModel):
    """Карточка задачи из представления v_task_cards."""

    task_id: int = Field(..., description="Идентификатор задачи")
    task_key: str = Field(..., description="Ключ задачи вида CODE-123")
    project_id: int = Field(..., description="Идентификатор проекта")
    project_code: str = Field(..., description="Код проекта")
    title: str = Field(..., description="Название задачи")
    status: Literal["todo", "in_progress", "review", "done"] = Field(..., description="Статус задачи")
    priority: int = Field(..., description="Приоритет от 1 до 5")
    estimate_hours: Decimal | None = Field(default=None, description="Оценка трудозатрат в часах")
    due_date: date | None = Field(default=None, description="Срок выполнения")
    overdue: bool | None = Field(default=None, description="Просрочена ли задача (NULL, если срок не задан)")
    assignee_id: int | None = Field(default=None, description="Идентификатор исполнителя")
    assignee_name: str | None = Field(default=None, description="ФИО исполнителя")
    sprint_id: int | None = Field(default=None, description="Идентификатор спринта")
    sprint_number: int | None = Field(default=None, description="Номер спринта в проекте")
    created_at: datetime = Field(..., description="Дата и время создания")
    completed_at: datetime | None = Field(default=None, description="Дата и время завершения")
    marks: list[str] = Field(default_factory=list, description="Названия меток задачи")
