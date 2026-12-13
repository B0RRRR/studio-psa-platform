"""Сценарий 1: создание проекта с командой и договором одной транзакцией."""

from __future__ import annotations

from typing import Any

import psycopg
from fastapi import APIRouter, Depends
from psycopg import sql
from psycopg.types.json import Jsonb

from app.db import get_tx
from app.listing import COMMON_ERROR_RESPONSES
from app.routers.projects import PROJECT_COLUMNS
from app.schemas.project_setup import ProjectSetupCreate, ProjectSetupOut

router = APIRouter(prefix="/api/projects", tags=["scenarios"])


@router.post(
    "/full",
    response_model=ProjectSetupOut,
    status_code=201,
    summary="Создать проект с командой и договором одной транзакцией",
    description=(
        "Бизнес-сценарий: через функцию БД `create_project` создаются проект, его команда и (опционально) договор. "
        "Руководитель добавляется участником с ролью `manager` автоматически.\n\n"
        "**Изменяемые таблицы:** `projects`, `project_members`, `contracts` (+ `audit_log` через триггеры).\n\n"
        "**Ошибки БД:**\n"
        "- `PM005` — договор передан для проекта без заказчика;\n"
        "- `PM010` — нарушение бизнес-правила проекта/команды, проверяемого триггерами;\n"
        "- `23505` — дублирование кода проекта или номера договора;\n"
        "- `23503` — несуществующий пользователь или заказчик.\n\n"
        "Любая ошибка откатывает все изменения целиком: на запрос приходится одна транзакция."
    ),
    responses=COMMON_ERROR_RESPONSES,
)
def create_project_full(
    body: ProjectSetupCreate,
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> dict[str, Any]:
    params = body.model_dump(exclude={"members", "contract"})
    params["members"] = Jsonb([m.model_dump(mode="json", exclude_none=True) for m in body.members])
    params["contract"] = Jsonb(body.contract.model_dump(mode="json")) if body.contract is not None else None
    created = conn.execute(
        """
        SELECT create_project(
            p_name => %(name)s,
            p_code => %(code)s,
            p_owner => %(owner_id)s,
            p_start => %(start_date)s,
            p_end => %(end_date)s,
            p_customer => %(customer_id)s,
            p_description => %(description)s,
            p_members => %(members)s,
            p_contract => %(contract)s
        ) AS project_id
        """,
        params,
    ).fetchone()
    assert created is not None
    project_id = created["project_id"]

    project = conn.execute(
        sql.SQL(f"SELECT {PROJECT_COLUMNS} FROM projects WHERE project_id = %(project_id)s"),
        {"project_id": project_id},
    ).fetchone()
    members = conn.execute(
        """
        SELECT pm.project_id, pm.user_id, u.full_name, pm.role, pm.joined_at, pm.allocation_pct
        FROM project_members pm
        JOIN users u ON u.user_id = pm.user_id
        WHERE pm.project_id = %(project_id)s
        ORDER BY pm.user_id
        """,
        {"project_id": project_id},
    ).fetchall()
    contract = conn.execute(
        """
        SELECT project_id, customer_id, number, signed_on, amount, budget_hours
        FROM contracts
        WHERE project_id = %(project_id)s
        """,
        {"project_id": project_id},
    ).fetchone()
    return {"project": project, "members": members, "contract": contract}
