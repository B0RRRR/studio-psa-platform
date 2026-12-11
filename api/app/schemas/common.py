"""Базовые схемы ответов, пагинации, ошибок и безопасной сортировки."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from enum import Enum
from typing import Generic, TypeVar

from pydantic import BaseModel, Field

from app.errors import AppError

T = TypeVar("T")


class ErrorResponse(BaseModel):
    code: str = Field(..., examples=["PM004"])
    detail: str = Field(..., examples=["Ёмкость спринта превышена"])
    hint: str | None = Field(default=None, examples=["Порядок: planned → invoiced → paid."])
    constraint: str | None = Field(default=None, examples=["excl_rates_overlap"])


class HealthResponse(BaseModel):
    status: str = Field(..., examples=["ok"])
    db_user: str = Field(..., examples=["pm_app"])
    database: str = Field(..., examples=["project_mgmt"])
    server_time: datetime


class SortDir(str, Enum):
    asc = "asc"
    desc = "desc"


class PaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    total: int = Field(..., ge=0)
    limit: int = Field(..., ge=1)
    offset: int = Field(..., ge=0)


def build_order_by(
    sort_by: str | None,
    sort_dir: SortDir,
    allowed: Mapping[str, str],
    default: str,
) -> str:
    """Строит безопасный SQL-фрагмент ORDER BY строго по белому списку колонок."""
    if not sort_by:
        return f"ORDER BY {default}"
    column_expr = allowed.get(sort_by)
    if column_expr is None:
        allowed_list = ", ".join(sorted(allowed.keys()))
        raise AppError(
            status_code=422,
            code="INVALID_SORT",
            detail=f"Недопустимое поле сортировки: {sort_by}",
            hint=f"Допустимые поля: {allowed_list}",
        )
    direction = "DESC" if sort_dir == SortDir.desc else "ASC"
    return f"ORDER BY {column_expr} {direction}"
