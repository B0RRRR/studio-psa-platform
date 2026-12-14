"""Общие фикстуры автотестов API PSA-платформы (pytest + TestClient поверх реальной PostgreSQL).

Как запускать.

Локально (PostgreSQL с применённой схемой доступен, параметры подключения - из окружения)::

    pip install -r api/requirements.txt -r tests/requirements.txt
    export DB_HOST=localhost DB_PORT=5432 DB_NAME=project_mgmt DB_USER=pm_app DB_PASSWORD=...
    python -m pytest tests -q

В Docker::

    docker compose run --rm tests

Приложение создаётся как ``create_app(load_settings())``, поэтому настройки берутся только
из переменных окружения (DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD, DB_POOL_*).
Тесты не зависят от порядка и от seed-данных: каждый тест создаёт собственные записи.
"""

from __future__ import annotations

import sys
from datetime import timedelta
from pathlib import Path

import psycopg
import pytest

API_DIR = Path(__file__).resolve().parent.parent / "api"
TESTS_DIR = Path(__file__).resolve().parent
for _p in (str(API_DIR), str(TESTS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from fastapi.testclient import TestClient  # noqa: E402

from app.config import load_settings  # noqa: E402
from app.db import get_pool  # noqa: E402
from app.main import create_app  # noqa: E402
from helpers import db_today, project_code, set_db_today, unique  # noqa: E402


def _post(client, url: str, payload: dict) -> dict:
    resp = client.post(url, json=payload)
    assert resp.status_code == 201, f"POST {url} -> {resp.status_code}: {resp.text}"
    return resp.json()


@pytest.fixture(scope="session")
def client():
    """HTTP-клиент к приложению; после создания актора все запросы несут заголовок X-User-Id."""
    app = create_app(load_settings())
    with TestClient(app) as c:
        with get_pool().connection() as conn:
            set_db_today(conn.execute("SELECT CURRENT_DATE AS d").fetchone()["d"])
        actor = _post(c, "/api/users", {"full_name": "Test Actor", "email": f"{unique('actor-')}@test.local"})
        c.actor_id = actor["user_id"]
        c.headers["X-User-Id"] = str(actor["user_id"])
        yield c


@pytest.fixture(scope="session")
def actor_id(client) -> int:
    """Идентификатор пользователя-автора, созданного один раз за сессию."""
    return client.actor_id


@pytest.fixture(scope="session")
def sql(client):
    """sql(query, params=None) -> list[dict]: выполняет SQL, возвращает строки (или []), коммитит и освобождает соединение."""

    def run(query: str, params: dict | tuple | None = None) -> list[dict]:
        with get_pool().connection() as conn:
            cur = conn.execute(query, params)
            rows = cur.fetchall() if cur.description is not None else []
            conn.commit()
            return rows

    return run


@pytest.fixture(scope="session")
def sql_error(client):
    """sql_error(query, params=None) -> str: ожидает ошибку psycopg и возвращает её sqlstate (транзакция откатывается)."""

    def run(query: str, params: dict | tuple | None = None) -> str:
        with get_pool().connection() as conn:
            try:
                conn.execute(query, params)
            except psycopg.Error as exc:
                conn.rollback()
                return exc.sqlstate
            conn.rollback()
        pytest.fail(f"запрос не вызвал ошибку БД: {query}")

    return run


@pytest.fixture(scope="session")
def make_user(client):
    """make_user(**overrides) -> dict: POST /api/users, возвращает UserOut."""

    def make(**overrides) -> dict:
        payload = {"full_name": f"User {unique()}", "email": f"{unique('u-')}@test.local"}
        payload.update(overrides)
        return _post(client, "/api/users", payload)

    return make


@pytest.fixture(scope="session")
def make_customer(client):
    """make_customer(**overrides) -> dict: POST /api/customers, возвращает CustomerOut."""

    def make(**overrides) -> dict:
        payload = {"name": f"Customer {unique()}", "email": f"{unique('c-')}@test.local"}
        payload.update(overrides)
        return _post(client, "/api/customers", payload)

    return make


@pytest.fixture(scope="session")
def make_project(client, make_user):
    """make_project(**overrides) -> dict: POST /api/projects; без owner_id создаётся новый владелец (избегаем лимита 100 %)."""

    def make(**overrides) -> dict:
        payload = {
            "name": f"Project {unique()}",
            "code": project_code(),
            "start_date": db_today().isoformat(),
        }
        payload.update(overrides)
        if "owner_id" not in payload:
            payload["owner_id"] = make_user()["user_id"]
        return _post(client, "/api/projects", payload)

    return make


@pytest.fixture(scope="session")
def add_member(client, make_user):
    """add_member(project_id, user_id=None, role="developer", allocation_pct=20) -> dict: возвращает MemberOut."""

    def add(project_id: int, user_id: int | None = None, role: str = "developer", allocation_pct: int = 20) -> dict:
        if user_id is None:
            user_id = make_user()["user_id"]
        payload = {"user_id": user_id, "role": role, "allocation_pct": allocation_pct}
        return _post(client, f"/api/projects/{project_id}/members", payload)

    return add


@pytest.fixture(scope="session")
def make_task(client):
    """make_task(project_id, **overrides) -> dict: POST /api/tasks, возвращает TaskCard."""

    def make(project_id: int, **overrides) -> dict:
        payload = {"project_id": project_id, "title": f"Task {unique()}"}
        payload.update(overrides)
        return _post(client, "/api/tasks", payload)

    return make


@pytest.fixture(scope="session")
def make_sprint(client):
    """make_sprint(project_id, **overrides) -> dict: POST /api/projects/{id}/sprints, возвращает SprintOut."""

    def make(project_id: int, **overrides) -> dict:
        today = db_today()
        payload = {
            "number": 1,
            "start_date": today.isoformat(),
            "end_date": (today + timedelta(days=13)).isoformat(),
            "capacity_hours": 80,
            "status": "planned",
        }
        payload.update(overrides)
        return _post(client, f"/api/projects/{project_id}/sprints", payload)

    return make
