"""Вспомогательные функции автотестов (импорт: ``from helpers import ...``)."""

from __future__ import annotations

import random
import string
import uuid
from datetime import date
from typing import Any

_DB_TODAY: date | None = None


def set_db_today(value: date) -> None:
    """Запоминает CURRENT_DATE базы; вызывается фикстурой client при старте сессии."""
    global _DB_TODAY
    _DB_TODAY = value


def db_today() -> date:
    """Сегодняшняя дата по часам БД (CURRENT_DATE), а не по часам машины с тестами.

    Триггеры и представления сравнивают даты с CURRENT_DATE, поэтому тестовые даты берутся отсюда:
    иначе при разных часовых поясах клиента и сервера около полуночи «сегодня» разъезжается.
    """
    if _DB_TODAY is None:
        raise RuntimeError("db_today() доступна после старта фикстуры client")
    return _DB_TODAY


def unique(prefix: str = "") -> str:
    """Короткий случайный токен для уникальных имён и e-mail: prefix + 8 hex-символов."""
    return f"{prefix}{uuid.uuid4().hex[:8]}"


def project_code() -> str:
    """Код проекта из 5 символов A-Z0-9, начинается с буквы (ограничения БД: длина 2-5, верхний регистр, UNIQUE)."""
    first = random.choice(string.ascii_uppercase)
    rest = "".join(random.choices(string.ascii_uppercase + string.digits, k=4))
    return first + rest


def assert_error(resp: Any, status: int, code: str | None = None) -> dict:
    """Проверяет HTTP-статус и (если задан) поле ``code`` единого формата ошибки; возвращает тело ответа.

    Для ошибок валидации Pydantic (422) ключа ``code`` нет — тогда ``code`` должен быть None.
    """
    assert resp.status_code == status, f"ожидался статус {status}, получен {resp.status_code}: {resp.text}"
    body = resp.json()
    if code is not None:
        assert isinstance(body, dict) and body.get("code") == code, (
            f"ожидался code={code!r}, получено {body.get('code') if isinstance(body, dict) else body!r}: {resp.text}"
        )
    return body
