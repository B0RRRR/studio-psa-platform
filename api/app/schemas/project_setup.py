"""Схемы сценария «проект + команда + договор одной транзакцией»."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.projects import MemberOut, MemberRole, ProjectOut


class MemberSpec(BaseModel):
    """Участник команды в запросе; ключи совпадают с теми, что читает create_project из jsonb."""

    model_config = ConfigDict(extra="forbid")

    user_id: int = Field(..., description="Идентификатор пользователя")
    role: MemberRole | None = Field(default=None, description="Роль в проекте (по умолчанию определяется БД)")
    allocation_pct: int | None = Field(
        default=None, ge=5, le=100, description="Аллокация, % рабочего времени (по умолчанию определяется БД)"
    )


class ContractSpec(BaseModel):
    """Договор в запросе; ключи совпадают с теми, что читает create_project из jsonb."""

    model_config = ConfigDict(extra="forbid")

    number: str = Field(..., min_length=1, max_length=30, description="Номер договора", examples=["Д-2026/001"])
    signed_on: date = Field(..., description="Дата подписания")
    amount: Decimal = Field(..., ge=0, max_digits=12, decimal_places=2, description="Сумма договора")
    budget_hours: Decimal = Field(..., gt=0, max_digits=7, decimal_places=1, description="Бюджет часов по договору")


class ProjectSetupCreate(BaseModel):
    """Создание проекта вместе с командой и договором."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1, max_length=150, description="Название проекта", examples=["CRM внедрение"])
    code: str = Field(..., min_length=2, max_length=5, description="Код проекта (2–5 заглавных латинских символов)", examples=["CRM"])
    owner_id: int = Field(..., description="Идентификатор руководителя проекта (пользователь)")
    start_date: date = Field(..., description="Дата начала проекта")
    end_date: date | None = Field(default=None, description="Дата окончания проекта")
    customer_id: int | None = Field(default=None, description="Идентификатор заказчика")
    description: str | None = Field(default=None, description="Описание проекта")
    members: list[MemberSpec] = Field(default_factory=list, description="Участники команды (руководитель добавляется автоматически)")
    contract: ContractSpec | None = Field(default=None, description="Договор проекта (требует заказчика)")


class ContractOut(BaseModel):
    """Договор в ответе API."""

    project_id: int = Field(..., description="Идентификатор проекта")
    customer_id: int = Field(..., description="Идентификатор заказчика")
    number: str = Field(..., description="Номер договора")
    signed_on: date = Field(..., description="Дата подписания")
    amount: Decimal = Field(..., description="Сумма договора")
    budget_hours: Decimal = Field(..., description="Бюджет часов по договору")


class ProjectSetupOut(BaseModel):
    """Результат сценария: проект, его команда и договор."""

    project: ProjectOut = Field(..., description="Созданный проект")
    members: list[MemberOut] = Field(..., description="Участники проекта, включая руководителя")
    contract: ContractOut | None = Field(default=None, description="Договор, если он был передан")
