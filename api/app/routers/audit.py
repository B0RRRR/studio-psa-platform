"""Чтение защищённого журнала аудита (audit_log — только SELECT для pm_app)."""

from __future__ import annotations

from typing import Any, Literal

import psycopg
from fastapi import APIRouter, Depends, Query
from psycopg import sql

from app.db import get_tx
from app.listing import COMMON_ERROR_RESPONSES, PageParams, fetch_page, order_by_sql
from app.schemas.audit import AuditLogOut
from app.schemas.common import PaginatedResponse, SortDir

router = APIRouter(prefix="/api/audit-log", tags=["system"])

SORT_FIELDS = {
    "audit_id": "q.audit_id",
    "changed_at": "q.changed_at",
    "table_name": "q.table_name",
}


@router.get(
    "",
    response_model=PaginatedResponse[AuditLogOut],
    summary="Журнал аудита изменений (только чтение)",
    responses=COMMON_ERROR_RESPONSES,
)
def list_audit_log(
    table_name: str | None = Query(None, description="Фильтр по имени таблицы (projects, tasks, contracts, ...)"),
    row_key: str | None = Query(None, description="Значение первичного ключа строки"),
    app_user_id: int | None = Query(None, description="Идентификатор пользователя приложения (X-User-Id)"),
    operation: Literal["INSERT", "UPDATE", "DELETE"] | None = Query(None, description="Тип операции"),
    sort_by: str | None = Query(None, description=f"Поле сортировки: {', '.join(SORT_FIELDS)}"),
    sort_dir: SortDir = SortDir.desc,
    page: PageParams = Depends(PageParams),
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> dict[str, Any]:
    where: list[sql.Composable] = []
    params: dict[str, object] = {}
    if table_name is not None:
        where.append(sql.SQL("q.table_name = %(table_name)s"))
        params["table_name"] = table_name
    if row_key is not None:
        where.append(sql.SQL("q.row_key = %(row_key)s"))
        params["row_key"] = row_key
    if app_user_id is not None:
        where.append(sql.SQL("q.app_user_id = %(app_user_id)s"))
        params["app_user_id"] = app_user_id
    if operation is not None:
        where.append(sql.SQL("q.operation = %(operation)s"))
        params["operation"] = operation

    if sort_by is None:
        order_by = order_by_sql(None, sort_dir, SORT_FIELDS, "q.audit_id DESC")
    else:
        order_by = order_by_sql(sort_by, sort_dir, SORT_FIELDS, "q.audit_id", tiebreak="q.audit_id")
    return fetch_page(conn, sql.SQL("SELECT * FROM audit_log"), where, params, order_by, page)
