"""Пакетная загрузка бэклога задач из CSV через staging-таблицы и функцию import_tasks()."""

from __future__ import annotations

import csv
import io
from typing import Any

import psycopg
from fastapi import APIRouter, Depends, File, Query, UploadFile

from app.db import get_tx
from app.errors import AppError
from app.listing import COMMON_ERROR_RESPONSES, not_found
from app.schemas.imports import ImportBatchDetailOut

router = APIRouter(prefix="/api/imports", tags=["imports"])

EXPECTED_COLUMNS = (
    "project_code",
    "title",
    "description",
    "priority",
    "estimate_hours",
    "due_date",
    "assignee_email",
)


def _fetch_batch_detail(
    conn: psycopg.Connection[dict[str, Any]],
    batch_id: int,
    *,
    only_errors: bool = False,
) -> dict[str, Any]:
    batch = conn.execute(
        "SELECT batch_id, file_name, created_at, status, COALESCE(loaded, 0) AS loaded, "
        "COALESCE(rejected, 0) AS rejected, error "
        "FROM import_batches WHERE batch_id = %(batch_id)s",
        {"batch_id": batch_id},
    ).fetchone()
    if batch is None:
        raise not_found("Пакет импорта", batch_id)

    rows_sql = (
        "SELECT line_no, project_code, title, description, priority, estimate_hours, due_date, "
        "assignee_email, error, task_id "
        "FROM import_task_rows WHERE batch_id = %(batch_id)s"
    )
    if only_errors:
        rows_sql += " AND error IS NOT NULL"
    rows_sql += " ORDER BY line_no"

    rows = conn.execute(rows_sql, {"batch_id": batch_id}).fetchall()
    return {**batch, "rows": rows}


@router.post(
    "/tasks",
    response_model=ImportBatchDetailOut,
    status_code=201,
    summary="Пакетный импорт задач из CSV-файла (import_tasks)",
    description=(
        "Загружает CSV со столбцами `project_code,title,description,priority,estimate_hours,due_date,assignee_email` "
        "в промежуточную таблицу `import_task_rows` и вызывает функцию БД `import_tasks(batch_id)`. "
        "Корректные строки вставляются в `tasks`, для отклонённых возвращаются номера строк и причины отказа."
    ),
    responses=COMMON_ERROR_RESPONSES,
)
def import_tasks_csv(
    file: UploadFile = File(..., description="CSV-файл в кодировке UTF-8 с заголовком"),
    only_errors: bool = Query(False, description="Вернуть в поле rows только отклонённые строки"),
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> dict[str, Any]:
    raw_bytes = file.file.read()
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise AppError(422, "INVALID_CSV", "Файл должен быть в кодировке UTF-8") from exc

    reader = csv.reader(io.StringIO(text))
    try:
        header = next(reader)
    except StopIteration as exc:
        raise AppError(422, "INVALID_CSV", "CSV-файл пуст (отсутствует строка заголовка)") from exc

    normalized_header = tuple(col.strip() for col in header)
    if normalized_header != EXPECTED_COLUMNS:
        raise AppError(
            422,
            "INVALID_CSV",
            "Некорректный заголовок CSV-файла",
            hint=f"Ожидается заголовок: {','.join(EXPECTED_COLUMNS)}",
        )

    parsed_rows: list[tuple[int, list[str]]] = []
    for idx, row in enumerate(reader, start=2):
        if not row or all(cell == "" for cell in row):
            continue
        if len(row) != len(EXPECTED_COLUMNS):
            raise AppError(
                422,
                "INVALID_CSV",
                f"Неверное количество колонок в строке {idx}: получено {len(row)}, ожидается {len(EXPECTED_COLUMNS)}",
            )
        parsed_rows.append((idx, row))

    if not parsed_rows:
        raise AppError(422, "INVALID_CSV", "CSV-файл не содержит строк с данными")

    batch = conn.execute(
        "INSERT INTO import_batches (file_name) VALUES (%(file_name)s) RETURNING batch_id",
        {"file_name": file.filename or "upload.csv"},
    ).fetchone()
    assert batch is not None
    batch_id = batch["batch_id"]

    with conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO import_task_rows (
                batch_id, line_no, project_code, title, description,
                priority, estimate_hours, due_date, assignee_email
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            [(batch_id, line_no, *cells) for line_no, cells in parsed_rows],
        )

    conn.execute("SELECT * FROM import_tasks(%(batch_id)s)", {"batch_id": batch_id}).fetchone()
    return _fetch_batch_detail(conn, batch_id, only_errors=only_errors)


@router.get(
    "/{batch_id}",
    response_model=ImportBatchDetailOut,
    summary="Получить статус и результаты пакета CSV-импорта",
    responses=COMMON_ERROR_RESPONSES,
)
def get_import_batch(
    batch_id: int,
    only_errors: bool = Query(False, description="Вернуть в поле rows только отклонённые строки"),
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> dict[str, Any]:
    return _fetch_batch_detail(conn, batch_id, only_errors=only_errors)
