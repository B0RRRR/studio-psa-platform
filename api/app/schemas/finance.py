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


class WorklogUpdate(BaseModel):
    """Корректировка записи учёта времени (допустима только пока задача в статусе in_progress или review)."""

    model_config = ConfigDict(extra="forbid")

    hours: Decimal | None = Field(
        default=None, max_digits=3, decimal_places=1, description="Исправленное количество часов (проверяется БД)"
    )
    note: str | None = Field(default=None, max_length=200, description="Комментарий к списанию")


class EmployeeRateCreate(BaseModel):
    """Добавление периода часовой ставки себестоимости сотрудника."""

    model_config = ConfigDict(extra="forbid")

    hourly_cost: Decimal = Field(..., max_digits=10, decimal_places=2, description="Часовая ставка себестоимости, ₽/ч")
    valid_from: date = Field(..., description="Дата начала действия ставки (включительно)")
    valid_to: date | None = Field(
        default=None, description="Дата окончания действия ставки (NULL — действует бессрочно)"
    )
    close_previous: bool = Field(
        default=False,
        description="Закрыть текущую бессрочную ставку днём ранее (valid_from - 1 день) в той же транзакции",
    )


class EmployeeRateOut(BaseModel):
    """Запись истории ставки себестоимости сотрудника."""

    rate_id: int
    user_id: int
    hourly_cost: Decimal
    valid_from: date
    valid_to: date | None = None


class EmployeeRateLookupOut(BaseModel):
    """Действующая часовая ставка сотрудника на указанную дату (employee_rate_on)."""

    user_id: int
    on_date: date
    hourly_cost: Decimal | None = None
