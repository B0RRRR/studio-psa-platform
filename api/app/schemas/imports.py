"""Схемы пакетного импорта задач из CSV (import_batches, import_task_rows, import_tasks)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ImportRowOut(BaseModel):
    """Строка CSV-пакета и результат её валидации/загрузки."""

    line_no: int = Field(..., description="Номер строки в исходном CSV-файле (начиная с 2)")
    project_code: str | None = None
    title: str | None = None
    description: str | None = None
    priority: str | None = None
    estimate_hours: str | None = None
    due_date: str | None = None
    assignee_email: str | None = None
    error: str | None = Field(default=None, description="Причина отказа (NULL, если строка успешно загружена)")
    task_id: int | None = Field(default=None, description="Идентификатор созданной задачи")


class ImportBatchDetailOut(BaseModel):
    """Паспорт пакета CSV-импорта со статистикой и строками."""

    batch_id: int
    file_name: str
    created_at: datetime
    status: Literal["new", "done", "failed"]
    loaded: int
    rejected: int
    error: str | None = None
    rows: list[ImportRowOut] = Field(default_factory=list)
