"""Схемы финансового учёта: списание часов (worklogs) и этапы оплаты договоров (contract_milestones)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class WorklogCreate(BaseModel):
    """Списание часов сотрудника на задачу за день. Повторное списание за тот же день изменяет запись."""

    model_config = ConfigDict(extra="forbid")

    task_id: int = Field(..., description="Идентификатор задачи")
    user_id: int = Field(..., description="Идентификатор сотрудника")
    work_date: date = Field(..., description="Дата работ")
    hours: Decimal = Field(..., gt=0, le=24, max_digits=3, decimal_places=1, description="Списанные часы (от 0.1 до 24)")
    note: str | None = Field(default=None, max_length=200, description="Комментарий к списанию")


class WorklogOut(BaseModel):
    """Запись о списании часов."""

    worklog_id: int = Field(..., description="Идентификатор записи")
    task_id: int = Field(..., description="Идентификатор задачи")
    user_id: int = Field(..., description="Идентификатор сотрудника")
    work_date: date = Field(..., description="Дата работ")
    hours: Decimal = Field(..., description="Списанные часы")
    note: str | None = Field(default=None, description="Комментарий к списанию")
    created_at: datetime = Field(..., description="Дата и время создания записи")


class MilestoneCreate(BaseModel):
    """Создание этапа оплаты по договору проекта. Статус всегда planned."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., min_length=1, max_length=200, description="Название этапа оплаты")
    amount: Decimal = Field(..., gt=0, max_digits=12, decimal_places=2, description="Сумма этапа")
    due_date: date = Field(..., description="Срок оплаты")


class MilestoneOut(BaseModel):
    """Этап оплаты договора."""

    milestone_id: int = Field(..., description="Идентификатор этапа")
    project_id: int = Field(..., description="Идентификатор проекта (договора)")
    title: str = Field(..., description="Название этапа оплаты")
    amount: Decimal = Field(..., description="Сумма этапа")
    due_date: date = Field(..., description="Срок оплаты")
    status: Literal["planned", "invoiced", "paid"] = Field(..., description="Статус этапа")
    invoiced_at: datetime | None = Field(default=None, description="Дата и время выставления акта")
    paid_at: datetime | None = Field(default=None, description="Дата и время оплаты")


class MilestoneAdvance(BaseModel):
    """Перевод этапа оплаты на следующий статус. Если status не передан — следующий шаг жизненного цикла."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["invoiced", "paid"] | None = Field(
        default=None, description="Целевой статус; не передан — следующий шаг planned → invoiced → paid"
    )
    at: datetime | None = Field(default=None, description="Момент перехода; не передан — текущее время")
