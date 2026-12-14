"""Отчёты по материализованному представлению mv_project_stats: чтение и ручное обновление."""

from __future__ import annotations

from typing import Any, Literal

import psycopg
from fastapi import APIRouter, Depends, Query
from psycopg import sql

from app.db import get_tx
from app.listing import COMMON_ERROR_RESPONSES, PageParams, fetch_page, order_by_sql
from app.schemas.common import SortDir
from app.schemas.project_stats import ProjectStatsPage, StatsRefreshOut

router = APIRouter(prefix="/api/reports/project-stats", tags=["reports"])

SORT_FIELDS = {
    "code": "q.code",
    "name": "q.name",
    "tasks_total": "q.tasks_total",
    "tasks_overdue": "q.tasks_overdue",
    "budget_planned_pct": "q.budget_planned_pct",
    "hours_done": "q.hours_done",
}

BASE_SQL = "SELECT * FROM mv_project_stats"

LIST_DESCRIPTION = """
Сводка по проектам из материализованного представления `mv_project_stats`.

**Данные — снимок**, а не живой расчёт: они актуальны на момент `refreshed_at`.

**Кто и когда обновляет снимок:**
- сразу после закрытия спринта (`POST /api/sprints/{sprint_id}/close`) — в той же транзакции;
- вручную — `POST /api/reports/project-stats/refresh`;
- периодически — сервис обновления в Docker, интервал `STATS_REFRESH_SEC` (по умолчанию 300 секунд).

**Допустимая устарелость — не более 5 минут.** Актуальность проверяйте по полям
`refreshed_at` (момент обновления) и `staleness_seconds` (возраст снимка в секундах).
"""

REFRESH_DESCRIPTION = """
Ручное обновление сводки `mv_project_stats` (функция БД `refresh_project_stats`).

Обновление выполняется с `CONCURRENTLY` и **не блокирует читателей**: пока идёт пересчёт,
`GET /api/reports/project-stats` продолжает отдавать прежний снимок.
"""


@router.get(
    "",
    response_model=ProjectStatsPage,
    summary="Сводка по проектам (снимок)",
    description=LIST_DESCRIPTION,
    responses=COMMON_ERROR_RESPONSES,
)
def list_project_stats(
    status: Literal["planned", "active", "completed", "cancelled"] | None = Query(
        None, description="Статус проекта"
    ),
    q: str | None = Query(None, min_length=1, max_length=100, description="Поиск по коду и названию проекта"),
    sort_by: str | None = Query(None, description=f"Поле сортировки: {', '.join(SORT_FIELDS)}"),
    sort_dir: SortDir = SortDir.asc,
    page: PageParams = Depends(PageParams),
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> dict[str, Any]:
    where: list[sql.Composable] = []
    params: dict[str, object] = {}
    if status is not None:
        where.append(sql.SQL("q.status = %(status)s"))
        params["status"] = status
    if q is not None:
        where.append(sql.SQL("(q.code ILIKE %(q)s OR q.name ILIKE %(q)s)"))
        params["q"] = f"%{q}%"
    order_by = order_by_sql(sort_by, sort_dir, SORT_FIELDS, "q.code", tiebreak="q.project_id")
    result = fetch_page(conn, sql.SQL(BASE_SQL), where, params, order_by, page)  # type: ignore[arg-type]
    # refreshed_at в представлении — timestamp без часового пояса (now()::timestamp(0)), поэтому localtimestamp;
    # округление до секунд может дать значение «из будущего», отсюда GREATEST(0, ...).
    freshness = conn.execute(
        "SELECT max(refreshed_at) AS refreshed_at, "
        "GREATEST(0, EXTRACT(EPOCH FROM (localtimestamp - max(refreshed_at)))) AS staleness_seconds "
        "FROM mv_project_stats"
    ).fetchone()
    assert freshness is not None
    result["refreshed_at"] = freshness["refreshed_at"]
    result["staleness_seconds"] = (
        float(freshness["staleness_seconds"]) if freshness["staleness_seconds"] is not None else None
    )
    return result


@router.post(
    "/refresh",
    response_model=StatsRefreshOut,
    summary="Обновить сводку по проектам",
    description=REFRESH_DESCRIPTION,
    responses=COMMON_ERROR_RESPONSES,
)
def refresh_project_stats(conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx)) -> dict[str, Any]:
    row = conn.execute("SELECT refresh_project_stats() AS refreshed_at").fetchone()
    assert row is not None
    return row
