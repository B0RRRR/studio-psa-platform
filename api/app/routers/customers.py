"""CRUD заказчиков (таблица customers)."""

from __future__ import annotations

from typing import Any

import psycopg
from fastapi import APIRouter, Depends, Query
from psycopg import sql

from app.db import get_tx
from app.errors import AppError
from app.listing import COMMON_ERROR_RESPONSES, PageParams, fetch_page, not_found, order_by_sql
from app.schemas.common import PaginatedResponse, SortDir
from app.schemas.customers import CustomerCreate, CustomerOut, CustomerUpdate

router = APIRouter(prefix="/api/customers", tags=["customers"])

CUSTOMER_COLUMNS = sql.SQL("customer_id, name, contact_name, email")

SORT_FIELDS = {
    "customer_id": "q.customer_id",
    "name": "q.name",
    "email": "q.email",
}


@router.get(
    "",
    response_model=PaginatedResponse[CustomerOut],
    summary="Список заказчиков с поиском, сортировкой и пагинацией",
    responses=COMMON_ERROR_RESPONSES,
)
def list_customers(
    q: str | None = Query(None, description="Поиск по наименованию или email (частичное совпадение)"),
    sort_by: str | None = Query(None, description="Поле сортировки: customer_id, name, email"),
    sort_dir: SortDir = Query(SortDir.asc, description="Направление сортировки"),
    page: PageParams = Depends(PageParams),
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> dict[str, Any]:
    where: list[sql.Composable] = []
    params: dict[str, Any] = {}
    if q:
        where.append(sql.SQL("(q.name ILIKE %(q)s OR q.email ILIKE %(q)s)"))
        params["q"] = f"%{q}%"
    order = order_by_sql(sort_by, sort_dir, SORT_FIELDS, "q.customer_id", tiebreak="q.customer_id")
    return fetch_page(
        conn,
        sql.SQL("SELECT customer_id, name, contact_name, email FROM customers"),
        where,
        params,
        order,
        page,
    )


@router.get(
    "/{customer_id}",
    response_model=CustomerOut,
    summary="Получить заказчика по идентификатору",
    responses=COMMON_ERROR_RESPONSES,
)
def get_customer(
    customer_id: int,
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> CustomerOut:
    row = conn.execute(
        sql.SQL("SELECT {} FROM customers WHERE customer_id = %(customer_id)s").format(CUSTOMER_COLUMNS),
        {"customer_id": customer_id},
    ).fetchone()
    if row is None:
        raise not_found("Заказчик", customer_id)
    return CustomerOut(**row)


@router.post(
    "",
    response_model=CustomerOut,
    status_code=201,
    summary="Создать заказчика",
    responses=COMMON_ERROR_RESPONSES,
)
def create_customer(
    body: CustomerCreate,
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> CustomerOut:
    row = conn.execute(
        sql.SQL(
            "INSERT INTO customers (name, contact_name, email) "
            "VALUES (%(name)s, %(contact_name)s, %(email)s) RETURNING {}"
        ).format(CUSTOMER_COLUMNS),
        body.model_dump(),
    ).fetchone()
    assert row is not None
    return CustomerOut(**row)


@router.patch(
    "/{customer_id}",
    response_model=CustomerOut,
    summary="Частично обновить заказчика",
    responses=COMMON_ERROR_RESPONSES,
)
def update_customer(
    customer_id: int,
    body: CustomerUpdate,
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> CustomerOut:
    data = body.model_dump(exclude_unset=True)
    if not data:
        raise AppError(422, "EMPTY_UPDATE", "Нет полей для обновления")
    assignments = sql.SQL(", ").join(
        sql.SQL("{} = {}").format(sql.Identifier(c), sql.Placeholder(c)) for c in data
    )
    row = conn.execute(
        sql.SQL("UPDATE customers SET {} WHERE customer_id = %(_id)s RETURNING {}").format(
            assignments, CUSTOMER_COLUMNS
        ),
        {**data, "_id": customer_id},
    ).fetchone()
    if row is None:
        raise not_found("Заказчик", customer_id)
    return CustomerOut(**row)


@router.delete(
    "/{customer_id}",
    status_code=204,
    summary="Удалить заказчика",
    responses=COMMON_ERROR_RESPONSES,
)
def delete_customer(
    customer_id: int,
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> None:
    row = conn.execute(
        "DELETE FROM customers WHERE customer_id = %(customer_id)s RETURNING customer_id",
        {"customer_id": customer_id},
    ).fetchone()
    if row is None:
        raise not_found("Заказчик", customer_id)
    return None
