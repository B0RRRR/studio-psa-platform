"""Спринты: CRUD в рамках проекта, сценарий закрытия спринта и диаграмма сгорания."""

from __future__ import annotations

from typing import Any, Literal

import psycopg
from fastapi import APIRouter, Depends, Query
from psycopg import sql

from app.db import get_tx
from app.errors import AppError
from app.listing import COMMON_ERROR_RESPONSES, PageParams, fetch_page, not_found, order_by_sql
from app.schemas.common import PaginatedResponse, SortDir
from app.schemas.sprints import BurndownPoint, SprintCloseOut, SprintCreate, SprintOut, SprintUpdate

router = APIRouter(tags=["sprints"])

SORT_FIELDS = {
    "number": "q.number",
    "start_date": "q.start_date",
    "load_pct": "q.load_pct",
}

BASE_SQL = "SELECT l.*, s.goal FROM v_sprint_load l JOIN sprints s USING (sprint_id)"

CLOSE_DESCRIPTION = """
Бизнес-сценарий закрытия спринта. Вызывает функцию БД `close_sprint`.

**Что происходит:**
1. Активный спринт получает статус `closed`.
2. Незавершённые задачи переносятся в ближайший следующий плановый спринт проекта.
3. Этот плановый спринт становится активным.

**Изменяемые таблицы:** `sprints`, `tasks` (история задач и аудит заполняются триггерами).

**Ошибки:**
- `PM003` (409) — закрыть можно только активный спринт;
- `PM004` (409) — перенос превышает ёмкость следующего спринта;
- `P0002` (404) — спринт не найден.

После закрытия в той же транзакции обновляется сводка `mv_project_stats` (`refresh_project_stats`);
момент обновления возвращается в поле `stats_refreshed_at`.

При любой ошибке все изменения откатываются (единая транзакция), в том числе обновление сводки:
если закрыть спринт не удалось, ничего не меняется.
"""


def _get_sprint(conn: psycopg.Connection[dict[str, Any]], sprint_id: int) -> dict[str, Any] | None:
    return conn.execute(
        sql.SQL("SELECT * FROM ({}) AS q WHERE q.sprint_id = %(id)s").format(sql.SQL(BASE_SQL)),  # type: ignore[arg-type]
        {"id": sprint_id},
    ).fetchone()


def _ensure_project(conn: psycopg.Connection[dict[str, Any]], project_id: int) -> None:
    row = conn.execute("SELECT 1 AS ok FROM projects WHERE project_id = %(id)s", {"id": project_id}).fetchone()
    if row is None:
        raise not_found("Проект", project_id)


@router.get(
    "/api/projects/{project_id}/sprints",
    response_model=PaginatedResponse[SprintOut],
    summary="Список спринтов проекта",
    description="Спринты проекта с показателями нагрузки. Можно фильтровать по статусу.",
    responses=COMMON_ERROR_RESPONSES,
)
def list_sprints(
    project_id: int,
    status: Literal["planned", "active", "closed"] | None = Query(None, description="Статус спринта"),
    sort_by: str | None = Query(None, description=f"Поле сортировки: {', '.join(SORT_FIELDS)}"),
    sort_dir: SortDir = SortDir.asc,
    page: PageParams = Depends(PageParams),
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> dict[str, Any]:
    _ensure_project(conn, project_id)
    where: list[sql.Composable] = [sql.SQL("q.project_id = %(project_id)s")]
    params: dict[str, object] = {"project_id": project_id}
    if status is not None:
        where.append(sql.SQL("q.status = %(status)s"))
        params["status"] = status
    order_by = order_by_sql(sort_by, sort_dir, SORT_FIELDS, "q.number", tiebreak="q.sprint_id")
    return fetch_page(conn, sql.SQL(BASE_SQL), where, params, order_by, page)  # type: ignore[arg-type]


@router.post(
    "/api/projects/{project_id}/sprints",
    status_code=201,
    response_model=SprintOut,
    summary="Создать спринт в проекте",
    description="Пересечение периодов спринтов и второй активный спринт проекта отклоняются СУБД (409).",
    responses=COMMON_ERROR_RESPONSES,
)
def create_sprint(
    project_id: int, body: SprintCreate, conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx)
) -> dict[str, Any]:
    _ensure_project(conn, project_id)
    data = {**body.model_dump(), "project_id": project_id}
    columns = sql.SQL(", ").join(sql.Identifier(c) for c in data)
    values = sql.SQL(", ").join(sql.Placeholder(c) for c in data)
    row = conn.execute(
        sql.SQL("INSERT INTO sprints ({}) VALUES ({}) RETURNING sprint_id").format(columns, values), data
    ).fetchone()
    assert row is not None
    sprint = _get_sprint(conn, row["sprint_id"])
    assert sprint is not None
    return sprint


@router.get(
    "/api/sprints/{sprint_id}",
    response_model=SprintOut,
    summary="Карточка спринта",
    responses=COMMON_ERROR_RESPONSES,
)
def get_sprint(sprint_id: int, conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx)) -> dict[str, Any]:
    row = _get_sprint(conn, sprint_id)
    if row is None:
        raise not_found("Спринт", sprint_id)
    return row


@router.patch(
    "/api/sprints/{sprint_id}",
    response_model=SprintOut,
    summary="Частично обновить спринт",
    description="Изменяются цель и ёмкость. Ёмкость ниже запланированных часов отклоняется СУБД (PM004).",
    responses=COMMON_ERROR_RESPONSES,
)
def update_sprint(
    sprint_id: int, body: SprintUpdate, conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx)
) -> dict[str, Any]:
    data = body.model_dump(exclude_unset=True)
    if not data:
        raise AppError(422, "EMPTY_UPDATE", "Нет полей для обновления")
    assignments = sql.SQL(", ").join(sql.SQL("{} = {}").format(sql.Identifier(c), sql.Placeholder(c)) for c in data)
    row = conn.execute(
        sql.SQL("UPDATE sprints SET {} WHERE sprint_id = %(_id)s RETURNING sprint_id").format(assignments),
        {**data, "_id": sprint_id},
    ).fetchone()
    if row is None:
        raise not_found("Спринт", sprint_id)
    sprint = _get_sprint(conn, sprint_id)
    assert sprint is not None
    return sprint


@router.post(
    "/api/sprints/{sprint_id}/close",
    response_model=SprintCloseOut,
    summary="Закрыть спринт (сценарий)",
    description=CLOSE_DESCRIPTION,
    responses=COMMON_ERROR_RESPONSES,
)
def close_sprint(sprint_id: int, conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx)) -> dict[str, Any]:
    moved = conn.execute("SELECT close_sprint(%(sprint_id)s) AS moved", {"sprint_id": sprint_id}).fetchone()
    assert moved is not None
    project = conn.execute(
        "SELECT project_id FROM sprints WHERE sprint_id = %(sprint_id)s", {"sprint_id": sprint_id}
    ).fetchone()
    assert project is not None
    sprints = conn.execute(
        sql.SQL("SELECT * FROM ({}) AS q WHERE q.project_id = %(project_id)s ORDER BY q.number").format(
            sql.SQL(BASE_SQL)  # type: ignore[arg-type]
        ),
        {"project_id": project["project_id"]},
    ).fetchall()
    refreshed = conn.execute("SELECT refresh_project_stats() AS refreshed_at").fetchone()
    assert refreshed is not None
    return {
        "closed_sprint_id": sprint_id,
        "moved_tasks": moved["moved"],
        "sprints": sprints,
        "stats_refreshed_at": refreshed["refreshed_at"],
    }


@router.get(
    "/api/sprints/{sprint_id}/burndown",
    response_model=list[BurndownPoint],
    summary="Диаграмма сгорания спринта",
    description="Остаток часов по дням спринта: фактический (по завершённым задачам) и идеальный.",
    responses=COMMON_ERROR_RESPONSES,
)
def sprint_burndown(sprint_id: int, conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx)) -> list[dict[str, Any]]:
    if conn.execute("SELECT 1 AS ok FROM sprints WHERE sprint_id = %(id)s", {"id": sprint_id}).fetchone() is None:
        raise not_found("Спринт", sprint_id)
    return conn.execute("SELECT * FROM sprint_burndown(%(sprint_id)s)", {"sprint_id": sprint_id}).fetchall()
