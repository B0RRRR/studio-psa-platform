"""Общий слой коллекций: пагинация, безопасная сортировка и фильтры."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from fastapi import Query
from psycopg import sql

from app.errors import AppError
from app.schemas.common import ErrorResponse, SortDir, build_order_by


@dataclass
class PageParams:
    """Параметры постраничной выдачи; используется как зависимость: Depends(PageParams)."""

    limit: int = Query(20, ge=1, le=100, description="Размер страницы")
    offset: int = Query(0, ge=0, description="Смещение от начала выборки")


COMMON_ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    404: {"model": ErrorResponse, "description": "Запись не найдена"},
    409: {"model": ErrorResponse, "description": "Конфликт: нарушено бизнес-правило или ограничение БД"},
    422: {"model": ErrorResponse, "description": "Некорректные входные данные"},
}


def order_by_sql(
    sort_by: str | None,
    sort_dir: SortDir,
    allowed: Mapping[str, str],
    default: str,
    tiebreak: str | None = None,
) -> sql.SQL:
    """Возвращает ORDER BY по белому списку колонок (ошибка 422 INVALID_SORT для неизвестного поля).

    tiebreak — уникальный столбец из кода (например, "q.task_id"), который добавляется
    последним ключом, чтобы страницы не перемешивались при равных значениях сортировки.
    """
    clause = build_order_by(sort_by, sort_dir, allowed, default)
    if tiebreak:
        clause = f"{clause}, {tiebreak}"
    return sql.SQL(clause)  # type: ignore[arg-type]


def fetch_page(
    conn: Any,
    base_sql: sql.Composable,
    where: Sequence[sql.Composable],
    params: Mapping[str, object],
    order_by: sql.Composable,
    page: PageParams,
) -> dict[str, Any]:
    """Выполняет запросы count и страницы поверх base_sql и возвращает PaginatedResponse-словарь.

    Условия where объединяются через AND (пустой список даёт TRUE); значения
    передаются только через именованные параметры %(name)s.
    """
    condition = sql.SQL(" AND ").join(where) if where else sql.SQL("TRUE")
    count_query = sql.SQL("SELECT count(*) AS total FROM ({base}) AS q WHERE {cond}").format(
        base=base_sql, cond=condition
    )
    page_query = sql.SQL(
        "SELECT * FROM ({base}) AS q WHERE {cond} {order} LIMIT %(_limit)s OFFSET %(_offset)s"
    ).format(base=base_sql, cond=condition, order=order_by)

    with conn.cursor() as cur:
        cur.execute(count_query, dict(params))
        total = cur.fetchone()["total"]
        cur.execute(page_query, {**params, "_limit": page.limit, "_offset": page.offset})
        rows = cur.fetchall()
    return {"items": rows, "total": total, "limit": page.limit, "offset": page.offset}


def not_found(entity: str, key: object) -> AppError:
    """Создаёт ошибку 404 NOT_FOUND: raise not_found("Задача", task_id)."""
    return AppError(404, "NOT_FOUND", f"{entity} {key} не найден(а)")
