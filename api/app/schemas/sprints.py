"""Схемы спринтов: создание, обновление, карточка с нагрузкой, результат закрытия и burndown."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class SprintCreate(BaseModel):
    """Создание спринта в проекте. Пересечение периодов и второй активный спринт отклоняет СУБД."""

    model_config = ConfigDict(extra="forbid")

    number: int = Field(..., ge=1, description="Номер спринта в проекте")
    goal: str | None = Field(default=None, max_length=200, description="Цель спринта")
    start_date: date = Field(..., description="Дата начала спринта")
    end_date: date = Field(..., description="Дата окончания спринта")
    capacity_hours: Decimal = Field(
        ..., gt=0, max_digits=6, decimal_places=1, description="Ёмкость спринта в часах"
    )
    status: Literal["planned", "active"] = Field(default="planned", description="Начальный статус спринта")


class SprintUpdate(BaseModel):
    """Частичное обновление спринта. Статус и даты не меняются: закрытие выполняется отдельным сценарием."""

    model_config = ConfigDict(extra="forbid")

    goal: str | None = Field(default=None, max_length=200, description="Цель спринта")
    capacity_hours: Decimal | None = Field(
        default=None, gt=0, max_digits=6, decimal_places=1, description="Ёмкость спринта в часах"
    )


class SprintOut(BaseModel):
    """Спринт с показателями нагрузки (представление v_sprint_load) и целью."""

    sprint_id: int = Field(..., description="Идентификатор спринта")
    project_id: int = Field(..., description="Идентификатор проекта")
    project_code: str = Field(..., description="Код проекта")
    number: int = Field(..., description="Номер спринта в проекте")
    goal: str | None = Field(default=None, description="Цель спринта")
    status: Literal["planned", "active", "closed"] = Field(..., description="Статус спринта")
    start_date: date = Field(..., description="Дата начала спринта")
    end_date: date = Field(..., description="Дата окончания спринта")
    capacity_hours: Decimal = Field(..., description="Ёмкость спринта в часах")
    planned_hours: Decimal = Field(..., description="Запланировано часов (сумма оценок задач)")
    done_hours: Decimal = Field(..., description="Выполнено часов (оценки завершённых задач)")
    tasks: int = Field(..., description="Количество задач в спринте")
    tasks_done: int = Field(..., description="Количество завершённых задач")
    load_pct: Decimal = Field(..., description="Загрузка спринта, % от ёмкости")


class SprintCloseOut(BaseModel):
    """Результат закрытия спринта."""

    closed_sprint_id: int = Field(..., description="Идентификатор закрытого спринта")
    moved_tasks: int = Field(..., description="Количество перенесённых незавершённых задач")
    sprints: list[SprintOut] = Field(..., description="Все спринты проекта после закрытия, по номеру")
    stats_refreshed_at: datetime | None = Field(
        default=None, description="Момент обновления сводки mv_project_stats в той же транзакции"
    )


class BurndownPoint(BaseModel):
    """Точка диаграммы сгорания спринта за день."""

    day: date = Field(..., description="День спринта")
    remaining_hours: Decimal = Field(..., description="Остаток часов по фактическому выполнению")
    ideal_hours: Decimal = Field(..., description="Остаток часов по идеальной линии")
