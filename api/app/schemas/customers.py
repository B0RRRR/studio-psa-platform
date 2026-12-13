"""Схемы заказчиков (таблица customers): создание, частичное обновление и ответ API."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class CustomerCreate(BaseModel):
    """Тело запроса на создание заказчика."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1, max_length=150, description="Наименование заказчика (уникальное)")
    contact_name: str | None = Field(default=None, max_length=100, description="Контактное лицо")
    email: str = Field(..., max_length=100, description="Адрес электронной почты")


class CustomerUpdate(BaseModel):
    """Тело запроса на частичное обновление заказчика (передаются только изменяемые поля)."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=150, description="Наименование заказчика (уникальное)")
    contact_name: str | None = Field(default=None, max_length=100, description="Контактное лицо")
    email: str | None = Field(default=None, max_length=100, description="Адрес электронной почты")


class CustomerOut(BaseModel):
    """Представление заказчика в ответе API."""

    customer_id: int = Field(..., description="Идентификатор заказчика")
    name: str = Field(..., description="Наименование заказчика")
    contact_name: str | None = Field(default=None, description="Контактное лицо")
    email: str = Field(..., description="Адрес электронной почты")
