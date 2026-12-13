"""Схемы проектов и участников проекта (запросы и ответы)."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ProjectStatus = Literal["planned", "active", "completed", "cancelled"]
MemberRole = Literal["manager", "developer", "tester", "analyst"]


class ProjectCreate(BaseModel):
    """Создание проекта через create_project; код проекта проверяется ограничениями БД."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1, max_length=150, description="Название проекта", examples=["CRM внедрение"])
    code: str = Field(..., min_length=2, max_length=5, description="Код проекта (2–5 заглавных латинских символов)", examples=["CRM"])
    owner_id: int = Field(..., description="Идентификатор руководителя проекта (пользователь)")
    start_date: date = Field(..., description="Дата начала проекта")
    end_date: date | None = Field(default=None, description="Дата окончания проекта")
    customer_id: int | None = Field(default=None, description="Идентификатор заказчика")
    description: str | None = Field(default=None, description="Описание проекта")


class ProjectUpdate(BaseModel):
    """Частичное обновление проекта: передаются только изменяемые поля."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=150, description="Название проекта")
    description: str | None = Field(default=None, description="Описание проекта")
    status: ProjectStatus | None = Field(default=None, description="Статус проекта")
    start_date: date | None = Field(default=None, description="Дата начала проекта")
    end_date: date | None = Field(default=None, description="Дата окончания проекта")
    customer_id: int | None = Field(default=None, description="Идентификатор заказчика")


class ProjectOut(BaseModel):
    """Проект в ответе API."""

    project_id: int = Field(..., description="Идентификатор проекта")
    name: str = Field(..., description="Название проекта")
    description: str | None = Field(default=None, description="Описание проекта")
    owner_id: int = Field(..., description="Идентификатор руководителя проекта")
    status: ProjectStatus = Field(..., description="Статус проекта")
    start_date: date = Field(..., description="Дата начала проекта")
    end_date: date | None = Field(default=None, description="Дата окончания проекта")
    code: str = Field(..., description="Код проекта")
    customer_id: int | None = Field(default=None, description="Идентификатор заказчика")


class MemberCreate(BaseModel):
    """Добавление участника в проект."""

    model_config = ConfigDict(extra="forbid")

    user_id: int = Field(..., description="Идентификатор пользователя")
    role: MemberRole = Field(..., description="Роль в проекте")
    joined_at: date | None = Field(default=None, description="Дата вхождения в проект (по умолчанию — текущая дата БД)")
    allocation_pct: int = Field(default=50, ge=5, le=100, description="Аллокация, % рабочего времени")


class MemberUpdate(BaseModel):
    """Частичное обновление участника проекта."""

    model_config = ConfigDict(extra="forbid")

    role: MemberRole | None = Field(default=None, description="Роль в проекте")
    allocation_pct: int | None = Field(default=None, ge=5, le=100, description="Аллокация, % рабочего времени")


class MemberOut(BaseModel):
    """Участник проекта в ответе API."""

    project_id: int = Field(..., description="Идентификатор проекта")
    user_id: int = Field(..., description="Идентификатор пользователя")
    full_name: str = Field(..., description="ФИО пользователя")
    role: MemberRole = Field(..., description="Роль в проекте")
    joined_at: date = Field(..., description="Дата вхождения в проект")
    allocation_pct: int = Field(..., description="Аллокация, % рабочего времени")
