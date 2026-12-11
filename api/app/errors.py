"""Глобальная обработка ошибок PostgreSQL (PM001–PM010 и стандартные SQLSTATE)."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

try:
    import psycopg
except ImportError:  # pragma: no cover — позволяет тестировать чистый маппинг без psycopg
    psycopg = None  # type: ignore[assignment]


class AppError(Exception):
    """Прикладная ошибка API с единым форматом ответа."""

    def __init__(
        self,
        status_code: int,
        code: str,
        detail: str,
        hint: str | None = None,
    ) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.code = code
        self.detail = detail
        self.hint = hint


# Соответствие SQLSTATE PostgreSQL → (HTTP-статус, сообщение по умолчанию).
# Детали контракта: docs/db_contract.md, раздел 4.
SQLSTATE_MAP: dict[str, tuple[int, str]] = {
    # Бизнес-правила БД (класс PM)
    "PM001": (409, "Недопустимый переход статуса задачи"),
    "PM002": (422, "Нельзя взять в работу задачу без исполнителя"),
    "PM003": (409, "Операция недопустима в текущем состоянии спринта"),
    "PM004": (409, "Превышена ёмкость спринта"),
    "PM005": (422, "Договор возможен только у проекта с заказчиком"),
    "PM006": (409, "Превышен суточный лимит 24 ч списания на сотрудника"),
    "PM007": (422, "Списание часов недопустимо"),
    "PM008": (409, "Сумма этапов оплаты превышает сумму договора"),
    "PM009": (409, "Недопустимый переход статуса этапа оплаты"),
    "PM010": (409, "Превышена суммарная аллокация сотрудника по активным проектам (лимит 100 %)"),
    # Стандартные ограничения целостности и конкурентного доступа PostgreSQL
    "23505": (409, "Нарушение уникальности данных"),
    "23P01": (409, "Пересечение периодов (ограничение EXCLUDE)"),
    "23503": (409, "Нарушение ссылочной целостности или запрет удаления (FOREIGN KEY / RESTRICT)"),
    "23514": (422, "Нарушение проверочного ограничения (CHECK)"),
    "23502": (422, "Не заполнено обязательное поле (NOT NULL)"),
    "22P02": (422, "Некорректный формат входного значения"),
    "22003": (422, "Числовое значение вне допустимого диапазона"),
    "22007": (422, "Некорректный формат даты или времени"),
    "22008": (422, "Значение даты или времени вне допустимого диапазона"),
    "P0002": (404, "Запрошенная запись не найдена"),
    "40001": (409, "Конфликт сериализации транзакций; повторите операцию"),
    "42501": (403, "Недостаточно прав роли приложения для выполнения операции"),
}


def map_pg_error(exc: BaseException) -> tuple[int, dict[str, Any]]:
    """Преобразует исключение psycopg в пару (http_status, json_body)."""
    sqlstate: str | None = getattr(exc, "sqlstate", None)
    diag = getattr(exc, "diag", None)

    primary = getattr(diag, "message_primary", None) if diag is not None else None
    hint = getattr(diag, "message_hint", None) if diag is not None else None
    constraint = getattr(diag, "constraint_name", None) if diag is not None else None

    if sqlstate and sqlstate in SQLSTATE_MAP:
        status_code, default_msg = SQLSTATE_MAP[sqlstate]
        detail = primary or default_msg
        code = sqlstate
    else:
        status_code = 500
        code = sqlstate or "DB_ERROR"
        detail = "Внутренняя ошибка базы данных"

    body: dict[str, Any] = {
        "code": code,
        "detail": detail,
        "hint": hint,
        "constraint": constraint,
    }
    return status_code, body


def register_error_handlers(app: FastAPI) -> None:
    """Регистрирует глобальные обработчики прикладных и СУБД-исключений."""

    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "code": exc.code,
                "detail": exc.detail,
                "hint": exc.hint,
                "constraint": None,
            },
        )

    if psycopg is not None:
        @app.exception_handler(psycopg.Error)
        async def handle_pg_error(_request: Request, exc: psycopg.Error) -> JSONResponse:
            status_code, body = map_pg_error(exc)
            return JSONResponse(status_code=status_code, content=body)
