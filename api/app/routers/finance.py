"""Финансовый учёт: списание часов (worklogs) и этапы оплаты договоров (contract_milestones)."""

from __future__ import annotations

from datetime import date
from typing import Any

import psycopg
from fastapi import APIRouter, Depends, Query
from psycopg import sql

from app.db import get_tx
from app.errors import AppError
from app.listing import COMMON_ERROR_RESPONSES, PageParams, fetch_page, not_found, order_by_sql
from app.schemas.common import PaginatedResponse, SortDir
from app.schemas.finance import (
    EmployeeRateCreate,
    EmployeeRateLookupOut,
    EmployeeRateOut,
    MilestoneAdvance,
    MilestoneCreate,
    MilestoneOut,
    WorklogCreate,
    WorklogOut,
    WorklogUpdate,
)

router = APIRouter(tags=["finance"])

WORKLOG_SORT_FIELDS = {
    "worklog_id": "q.worklog_id",
    "work_date": "q.work_date",
    "hours": "q.hours",
}


@router.get(
    "/api/worklogs",
    response_model=PaginatedResponse[WorklogOut],
    summary="Список списаний часов с фильтрами, сортировкой и пагинацией",
    description="Списания часов с присоединённым проектом задачи. Все фильтры необязательны и объединяются через AND. Даты фильтруются включительно.",
    responses=COMMON_ERROR_RESPONSES,
)
def list_worklogs(
    task_id: int | None = Query(None, description="Идентификатор задачи"),
    user_id: int | None = Query(None, description="Идентификатор сотрудника"),
    project_id: int | None = Query(None, description="Идентификатор проекта задачи"),
    date_from: date | None = Query(None, description="Дата работ не раньше (включительно)"),
    date_to: date | None = Query(None, description="Дата работ не позже (включительно)"),
    sort_by: str | None = Query(None, description=f"Поле сортировки: {', '.join(WORKLOG_SORT_FIELDS)}"),
    sort_dir: SortDir = SortDir.asc,
    page: PageParams = Depends(PageParams),
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> dict[str, Any]:
    if date_from is not None and date_to is not None and date_from > date_to:
        raise AppError(422, "INVALID_RANGE", "date_from не может быть позже date_to")

    where: list[sql.Composable] = []
    params: dict[str, object] = {}

    if task_id is not None:
        where.append(sql.SQL("q.task_id = %(task_id)s"))
        params["task_id"] = task_id
    if user_id is not None:
        where.append(sql.SQL("q.user_id = %(user_id)s"))
        params["user_id"] = user_id
    if project_id is not None:
        where.append(sql.SQL("q.project_id = %(project_id)s"))
        params["project_id"] = project_id
    if date_from is not None:
        where.append(sql.SQL("q.work_date >= %(date_from)s"))
        params["date_from"] = date_from
    if date_to is not None:
        where.append(sql.SQL("q.work_date <= %(date_to)s"))
        params["date_to"] = date_to

    base = sql.SQL(
        "SELECT w.*, t.project_id AS project_id FROM worklogs w JOIN tasks t ON t.task_id = w.task_id"
    )
    order_by = order_by_sql(sort_by, sort_dir, WORKLOG_SORT_FIELDS, "q.work_date", tiebreak="q.worklog_id")
    return fetch_page(conn, base, where, params, order_by, page)


@router.post(
    "/api/worklogs",
    status_code=201,
    response_model=WorklogOut,
    summary="Списать часы на задачу",
    description="Списание за день по задаче у сотрудника; повторное списание за тот же день по той же задаче отклоняется (409, uq_worklogs_day). Правила (статус задачи, участие в проекте, дата работ, суточный лимит 24 ч) проверяются СУБД.",
    responses=COMMON_ERROR_RESPONSES,
)
def create_worklog(body: WorklogCreate, conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx)) -> dict[str, Any]:
    data = body.model_dump(exclude_unset=True)
    columns = sql.SQL(", ").join(sql.Identifier(c) for c in data)
    values = sql.SQL(", ").join(sql.Placeholder(c) for c in data)
    row = conn.execute(
        sql.SQL("INSERT INTO worklogs ({}) VALUES ({}) RETURNING *").format(columns, values), data
    ).fetchone()
    assert row is not None
    return row


def _ensure_project(conn: psycopg.Connection[dict[str, Any]], project_id: int) -> None:
    """404, если проекта нет (иначе пустой список или ошибка внешнего ключа выглядели бы как другие ошибки)."""
    if conn.execute("SELECT 1 FROM projects WHERE project_id = %(id)s", {"id": project_id}).fetchone() is None:
        raise not_found("Проект", project_id)


@router.get(
    "/api/projects/{project_id}/milestones",
    response_model=list[MilestoneOut],
    summary="Этапы оплаты договора проекта",
    responses=COMMON_ERROR_RESPONSES,
)
def list_milestones(project_id: int, conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx)) -> list[dict[str, Any]]:
    _ensure_project(conn, project_id)
    return conn.execute(
        "SELECT * FROM contract_milestones WHERE project_id = %(project_id)s ORDER BY due_date, milestone_id",
        {"project_id": project_id},
    ).fetchall()


@router.post(
    "/api/projects/{project_id}/milestones",
    status_code=201,
    response_model=MilestoneOut,
    summary="Создать этап оплаты договора",
    description="Новый этап всегда создаётся в статусе planned. Сумма всех этапов не может превышать сумму договора; проверка выполняется СУБД.",
    responses=COMMON_ERROR_RESPONSES,
)
def create_milestone(
    project_id: int, body: MilestoneCreate, conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx)
) -> dict[str, Any]:
    _ensure_project(conn, project_id)
    row = conn.execute(
        "INSERT INTO contract_milestones (project_id, title, amount, due_date) "
        "VALUES (%(project_id)s, %(title)s, %(amount)s, %(due_date)s) RETURNING *",
        {"project_id": project_id, "title": body.title, "amount": body.amount, "due_date": body.due_date},
    ).fetchone()
    assert row is not None
    return row


@router.post(
    "/api/milestones/{milestone_id}/advance",
    response_model=MilestoneOut,
    summary="Перевести этап оплаты на следующий статус",
    description=(
        "Жизненный цикл этапа оплаты: planned → invoiced → paid. "
        "Если status не передан, этап переводится на следующий шаг; иначе — на указанный статус (если переход допустим). "
        "Зафиксированные факты (даты выставления и оплаты) не редактируются и не удаляются; "
        "этапы оплаты через этот API не изменяются и не удаляются."
    ),
    responses=COMMON_ERROR_RESPONSES,
)
def advance_milestone(
    milestone_id: int,
    body: MilestoneAdvance | None = None,
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> dict[str, Any]:
    if body is None:
        body = MilestoneAdvance()
    row = conn.execute(
        "SELECT * FROM advance_milestone_status(p_milestone_id => %(id)s, p_new_status => %(status)s, p_at => %(at)s::timestamp)",
        {"id": milestone_id, "status": body.status, "at": body.at},
    ).fetchone()
    assert row is not None
    return row


@router.patch(
    "/api/worklogs/{worklog_id}",
    response_model=WorklogOut,
    summary="Скорректировать запись учёта времени",
    description=(
        "Позволяет исправить часы или комментарий у списания на незавершённой задаче (`in_progress` / `review`). "
        "Удаление трудозатрат запрещено правами роли `pm_app`; изменение часов закрытой задачи отклоняется триггером (`PM007`), "
        "превышение суточного лимита 24 ч — триггером (`PM006`)."
    ),
    responses=COMMON_ERROR_RESPONSES,
)
def update_worklog(
    worklog_id: int,
    body: WorklogUpdate,
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> dict[str, Any]:
    data = body.model_dump(exclude_unset=True)
    if not data:
        raise AppError(422, "EMPTY_UPDATE", "Нет полей для обновления")
    assignments = sql.SQL(", ").join(
        sql.SQL("{} = {}").format(sql.Identifier(c), sql.Placeholder(c)) for c in data
    )
    row = conn.execute(
        sql.SQL("UPDATE worklogs SET {} WHERE worklog_id = %(_id)s RETURNING *").format(assignments),
        {**data, "_id": worklog_id},
    ).fetchone()
    if row is None:
        raise not_found("Списание часов", worklog_id)
    return row


def _ensure_user(conn: psycopg.Connection[dict[str, Any]], user_id: int) -> None:
    if conn.execute("SELECT 1 FROM users WHERE user_id = %(id)s", {"id": user_id}).fetchone() is None:
        raise not_found("Пользователь", user_id)


@router.get(
    "/api/users/{user_id}/rates",
    response_model=list[EmployeeRateOut],
    summary="История часовых ставок себестоимости сотрудника",
    responses=COMMON_ERROR_RESPONSES,
)
def list_employee_rates(
    user_id: int,
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> list[dict[str, Any]]:
    _ensure_user(conn, user_id)
    return conn.execute(
        "SELECT rate_id, user_id, hourly_cost, valid_from, valid_to "
        "FROM employee_rates WHERE user_id = %(user_id)s ORDER BY valid_from DESC",
        {"user_id": user_id},
    ).fetchall()


@router.post(
    "/api/users/{user_id}/rates",
    status_code=201,
    response_model=EmployeeRateOut,
    summary="Добавить период часовой ставки себестоимости сотрудника",
    description="Периоды ставок одного сотрудника не могут пересекаться (EXCLUDE 23P01); запись аудируется в audit_log.",
    responses=COMMON_ERROR_RESPONSES,
)
def create_employee_rate(
    user_id: int,
    body: EmployeeRateCreate,
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> dict[str, Any]:
    _ensure_user(conn, user_id)
    if body.close_previous:
        conn.execute(
            "UPDATE employee_rates "
            "SET valid_to = %(valid_from)s::date - 1 "
            "WHERE user_id = %(user_id)s AND valid_to IS NULL AND valid_from < %(valid_from)s::date",
            {"user_id": user_id, "valid_from": body.valid_from},
        )
    row = conn.execute(
        "INSERT INTO employee_rates (user_id, hourly_cost, valid_from, valid_to) "
        "VALUES (%(user_id)s, %(hourly_cost)s, %(valid_from)s, %(valid_to)s) "
        "RETURNING rate_id, user_id, hourly_cost, valid_from, valid_to",
        {
            "user_id": user_id,
            "hourly_cost": body.hourly_cost,
            "valid_from": body.valid_from,
            "valid_to": body.valid_to,
        },
    ).fetchone()
    assert row is not None
    return row


@router.get(
    "/api/users/{user_id}/rate",
    response_model=EmployeeRateLookupOut,
    summary="Действующая часовая ставка себестоимости сотрудника на дату (employee_rate_on)",
    responses=COMMON_ERROR_RESPONSES,
)
def get_employee_rate_on(
    user_id: int,
    on_date: date | None = Query(None, description="Дата расчёта ставки (по умолчанию CURRENT_DATE в БД)"),
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> dict[str, Any]:
    _ensure_user(conn, user_id)
    row = conn.execute(
        "SELECT COALESCE(%(on_date)s::date, CURRENT_DATE) AS d, "
        "employee_rate_on(%(user_id)s, COALESCE(%(on_date)s::date, CURRENT_DATE)) AS hourly_cost",
        {"user_id": user_id, "on_date": on_date},
    ).fetchone()
    assert row is not None
    return {"user_id": user_id, "on_date": row["d"], "hourly_cost": row["hourly_cost"]}
