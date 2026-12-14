"""Схемы сводки по проектам (материализованное представление mv_project_stats)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


class ProjectStatsRow(BaseModel):
    """Строка сводки по проекту из mv_project_stats (снимок на момент refreshed_at)."""

    project_id: int = Field(..., description="Идентификатор проекта")
    code: str = Field(..., description="Код проекта")
    name: str = Field(..., description="Название проекта")
    status: Literal["planned", "active", "completed", "cancelled"] = Field(..., description="Статус проекта")
    tasks_total: int = Field(..., description="Всего задач")
    tasks_done: int = Field(..., description="Завершённых задач")
    tasks_overdue: int = Field(..., description="Просроченных незавершённых задач")
    hours_planned: Decimal = Field(..., description="Запланировано часов (сумма оценок задач)")
    hours_done: Decimal = Field(..., description="Выполнено часов (оценки завершённых задач)")
    budget_hours: Decimal | None = Field(default=None, description="Бюджет часов по договору")
    budget_planned_pct: Decimal | None = Field(
        default=None, description="Запланированные часы, % от бюджета договора"
    )
    avg_cycle_days: Decimal | None = Field(
        default=None, description="Средний цикл задачи (от начала работы до завершения), дней"
    )
    refreshed_at: datetime = Field(..., description="Момент последнего обновления снимка")


class ProjectStatsPage(BaseModel):
    """Страница сводки с признаками актуальности снимка."""

    items: list[ProjectStatsRow] = Field(..., description="Строки сводки")
    total: int = Field(..., description="Всего строк по фильтрам")
    limit: int = Field(..., description="Размер страницы")
    offset: int = Field(..., description="Смещение от начала выборки")
    refreshed_at: datetime | None = Field(default=None, description="Момент последнего обновления снимка")
    staleness_seconds: float | None = Field(
        default=None, description="Возраст снимка в секундах (сейчас минус refreshed_at)"
    )


class StatsRefreshOut(BaseModel):
    """Результат ручного обновления сводки."""

    refreshed_at: datetime = Field(..., description="Момент обновления снимка")
