"""Эндпоинт проверки работоспособности API и подключения к PostgreSQL под ролью pm_app."""

from __future__ import annotations

from typing import Any

import psycopg
from fastapi import APIRouter, Depends

from app.db import get_tx
from app.schemas.common import HealthResponse

router = APIRouter(tags=["system"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Проверка готовности API и соединения с PostgreSQL",
)
def health(conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx)) -> HealthResponse:
    row = conn.execute(
        "SELECT current_user AS db_user, current_database() AS database, now() AS server_time"
    ).fetchone()
    assert row is not None
    return HealthResponse(
        status="ok",
        db_user=row["db_user"],
        database=row["database"],
        server_time=row["server_time"],
    )
