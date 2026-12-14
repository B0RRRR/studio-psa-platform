"""Схемы журнала аудита (audit_log)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel


class AuditLogOut(BaseModel):
    audit_id: int
    table_name: str
    operation: Literal["INSERT", "UPDATE", "DELETE"]
    row_key: str
    changed_at: datetime
    db_user: str
    app_user_id: int | None = None
    old_data: dict[str, Any] | None = None
    new_data: dict[str, Any] | None = None
