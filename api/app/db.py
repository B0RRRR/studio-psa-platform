"""Пул подключений PostgreSQL (psycopg v3, роль pm_app), транзакции с аудитом и retry на 40001."""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from typing import Any, TypeVar

import psycopg
from fastapi import Depends, Header
from psycopg import IsolationLevel
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.config import Settings, get_settings

T = TypeVar("T")

_pool: ConnectionPool[psycopg.Connection[dict[str, Any]]] | None = None


def init_pool(settings: Settings | None = None) -> ConnectionPool[psycopg.Connection[dict[str, Any]]]:
    """Инициализирует и открывает пул подключений под ролью приложения pm_app."""
    global _pool
    cfg = settings or get_settings()
    conninfo = make_conninfo(**cfg.conninfo_kwargs())
    pool: ConnectionPool[psycopg.Connection[dict[str, Any]]] = ConnectionPool(
        conninfo=conninfo,
        min_size=cfg.db_pool_min_size,
        max_size=cfg.db_pool_max_size,
        timeout=cfg.db_pool_timeout,
        open=False,
        kwargs={"row_factory": dict_row},
    )
    pool.open(wait=True, timeout=cfg.db_pool_timeout)
    _pool = pool
    return pool


def close_pool() -> None:
    """Корректно закрывает пул подключений при остановке приложения."""
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


def get_pool() -> ConnectionPool[psycopg.Connection[dict[str, Any]]]:
    if _pool is None:
        raise RuntimeError("Database connection pool is not initialized")
    return _pool


def get_actor_user_id(
    x_user_id: int | None = Header(
        default=None,
        alias="X-User-Id",
        ge=1,
        description="Идентификатор пользователя приложения; передаётся в PostgreSQL через set_config('app.user_id', ..., true) для audit_log и task_status_history.",
    ),
) -> int | None:
    return x_user_id


def set_audit_user(conn: psycopg.Connection[Any], actor_user_id: int | None) -> None:
    """Устанавливает параметр транзакции app.user_id (локально до COMMIT/ROLLBACK)."""
    if actor_user_id is not None:
        conn.execute("SELECT set_config('app.user_id', %s, true)", (str(actor_user_id),))


def get_tx(
    actor_user_id: int | None = Depends(get_actor_user_id),
) -> Iterator[psycopg.Connection[dict[str, Any]]]:
    """FastAPI dependency: выдаёт соединение с активной транзакцией и контекстом app.user_id.

    При успешном завершении обработчика транзакция фиксируется (COMMIT),
    при любом исключении — полностью откатывается (ROLLBACK).
    """
    with get_pool().connection() as conn:
        with conn.transaction():
            set_audit_user(conn, actor_user_id)
            yield conn


def run_in_tx(
    fn: Callable[[psycopg.Connection[dict[str, Any]]], T],
    *,
    actor_user_id: int | None = None,
    isolation_level: IsolationLevel | None = None,
    max_retries: int | None = None,
    base_delay: float | None = None,
) -> T:
    """Выполняет функцию в транзакции БД с автоматическим повтором при ошибке сериализации (40001).

    Используется для составных бизнес-операций и транзакций с уровнем SERIALIZABLE.
    """
    cfg = get_settings()
    attempts = max(1, max_retries if max_retries is not None else cfg.serialization_max_retries)
    delay = base_delay if base_delay is not None else cfg.serialization_retry_base_delay

    for attempt in range(attempts):
        with get_pool().connection() as conn:
            prev_isolation = conn.isolation_level
            try:
                if isolation_level is not None:
                    conn.isolation_level = isolation_level
                with conn.transaction():
                    set_audit_user(conn, actor_user_id)
                    return fn(conn)
            except psycopg.errors.SerializationFailure:
                if attempt + 1 >= attempts:
                    raise
                time.sleep(delay * (2**attempt))
            finally:
                if isolation_level is not None and not conn.closed:
                    conn.isolation_level = prev_isolation

    raise RuntimeError("Unreachable retry loop exit")
