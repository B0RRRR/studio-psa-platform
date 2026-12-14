"""Автотесты конкурентного доступа и защиты бизнес-инвариантов

Моделируются параллельные транзакции двух независимых подключений под ролью pm_app:
  1. Конкурентное планирование задач в один спринт (FOR UPDATE -> PM004).
  2. Конкурентное добавление этапов оплаты к одному договору (FOR UPDATE -> PM008).
  3. Конкурентное назначение сотрудника в два активных проекта (FOR NO KEY UPDATE -> PM010).
  4. Межтабличная гонка: добавление участника в planned-проект параллельно с активацией проекта (миграция 017 -> PM010).
  5. Уровень изоляции SERIALIZABLE с автоматическим повтором при ошибке 40001 (run_in_tx).
"""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal

import psycopg
from psycopg import IsolationLevel
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row

from app.config import load_settings
from app.db import run_in_tx
from helpers import db_today, project_code, unique


def _open_conn() -> psycopg.Connection:
    cfg = load_settings()
    return psycopg.connect(make_conninfo(**cfg.conninfo_kwargs()), row_factory=dict_row)


def _run_two_concurrent(fn_a, fn_b):
    """Запускает две функции в параллельных потоках с синхронным стартом на барьере."""
    barrier = threading.Barrier(2, timeout=10)

    def wrap(fn):
        barrier.wait()
        return fn()

    with ThreadPoolExecutor(max_workers=2) as pool:
        fut_a = pool.submit(wrap, fn_a)
        fut_b = pool.submit(wrap, fn_b)
        return fut_a.result(timeout=15), fut_b.result(timeout=15)


def test_concurrent_sprint_capacity_pm004(client, sql, make_project, make_sprint, make_task):
    """Спринт 10 ч, две задачи по 6 ч планируются параллельно: одна фиксируется, вторая получает PM004."""
    pid = make_project()["project_id"]
    sprint_id = make_sprint(pid, capacity_hours=10, status="active")["sprint_id"]
    ta = make_task(pid, estimate_hours=6)["task_id"]
    tb = make_task(pid, estimate_hours=6)["task_id"]

    def plan_task(tid: int, sleep_sec: float) -> str:
        with _open_conn() as conn:
            try:
                with conn.transaction():
                    conn.execute("UPDATE tasks SET sprint_id = %s WHERE task_id = %s", (sprint_id, tid))
                    if sleep_sec > 0:
                        conn.execute("SELECT pg_sleep(%s)", (sleep_sec,))
                return "OK"
            except psycopg.Error as exc:
                return exc.sqlstate or "ERR"

    res_a, res_b = _run_two_concurrent(lambda: plan_task(ta, 0.15), lambda: plan_task(tb, 0.0))
    assert sorted([res_a, res_b]) == ["OK", "PM004"]

    load = sql("SELECT planned_hours, capacity_hours FROM v_sprint_load WHERE sprint_id = %s", (sprint_id,))[0]
    assert Decimal(load["planned_hours"]) == Decimal("6.0")
    assert Decimal(load["planned_hours"]) <= Decimal(load["capacity_hours"])


def test_concurrent_contract_milestones_pm008(client, sql, make_user, make_customer):
    """Договор на 1 000 ₽, параллельно добавляются два этапа по 600 ₽: один фиксируется, второй получает PM008."""
    today = db_today().isoformat()
    created = client.post(
        "/api/projects/full",
        json={
            "name": f"ConcMS {unique()}",
            "code": project_code(),
            "owner_id": make_user()["user_id"],
            "start_date": today,
            "customer_id": make_customer()["customer_id"],
            "contract": {"number": f"CM-{unique()}", "signed_on": today, "amount": "1000.00", "budget_hours": "50.0"},
        },
    )
    assert created.status_code == 201, created.text
    pid = created.json()["project"]["project_id"]
    due = (db_today() + timedelta(days=14)).isoformat()

    def add_ms(title: str, sleep_sec: float) -> str:
        with _open_conn() as conn:
            try:
                with conn.transaction():
                    conn.execute(
                        "INSERT INTO contract_milestones (project_id, title, amount, due_date) VALUES (%s, %s, 600, %s)",
                        (pid, title, due),
                    )
                    if sleep_sec > 0:
                        conn.execute("SELECT pg_sleep(%s)", (sleep_sec,))
                return "OK"
            except psycopg.Error as exc:
                return exc.sqlstate or "ERR"

    res_a, res_b = _run_two_concurrent(lambda: add_ms("Этап A", 0.15), lambda: add_ms("Этап B", 0.0))
    assert sorted([res_a, res_b]) == ["OK", "PM008"]

    total = sql("SELECT COALESCE(sum(amount), 0) AS s FROM contract_milestones WHERE project_id = %s", (pid,))[0]["s"]
    assert total == Decimal("600.00")


def test_concurrent_member_allocation_pm010(client, sql, make_project, make_user):
    """Два активных проекта, сотрудник параллельно назначается по 60 % в каждый: итог 60 % <= 100 % (PM010)."""
    uid = make_user()["user_id"]
    p1 = make_project()["project_id"]
    p2 = make_project()["project_id"]
    assert client.patch(f"/api/projects/{p1}", json={"status": "active"}).status_code == 200
    assert client.patch(f"/api/projects/{p2}", json={"status": "active"}).status_code == 200

    def assign(pid: int, sleep_sec: float) -> str:
        with _open_conn() as conn:
            try:
                with conn.transaction():
                    conn.execute(
                        "INSERT INTO project_members (project_id, user_id, role, allocation_pct) "
                        "VALUES (%s, %s, 'developer', 60)",
                        (pid, uid),
                    )
                    if sleep_sec > 0:
                        conn.execute("SELECT pg_sleep(%s)", (sleep_sec,))
                return "OK"
            except psycopg.Error as exc:
                return exc.sqlstate or "ERR"

    res_a, res_b = _run_two_concurrent(lambda: assign(p1, 0.15), lambda: assign(p2, 0.0))
    assert sorted([res_a, res_b]) == ["OK", "PM010"]

    active_sum = sql(
        "SELECT COALESCE(sum(pm.allocation_pct), 0) AS s "
        "FROM project_members pm JOIN projects p USING (project_id) "
        "WHERE pm.user_id = %s AND p.status = 'active'",
        (uid,),
    )[0]["s"]
    assert active_sum == 60


def test_concurrent_add_member_and_project_activation_pm010(client, sql, make_project, add_member, make_user):
    """Межтабличная гонка (миграция 017): добавление участника в planned-проект параллельно с его активацией."""
    uid = make_user()["user_id"]
    p1 = make_project()["project_id"]
    p2 = make_project()["project_id"]  # остаётся planned
    add_member(p1, uid, allocation_pct=60)
    assert client.patch(f"/api/projects/{p1}", json={"status": "active"}).status_code == 200

    def insert_member() -> str:
        with _open_conn() as conn:
            try:
                with conn.transaction():
                    conn.execute(
                        "INSERT INTO project_members (project_id, user_id, role, allocation_pct) "
                        "VALUES (%s, %s, 'developer', 60)",
                        (p2, uid),
                    )
                    conn.execute("SELECT pg_sleep(0.1)")
                return "OK"
            except psycopg.Error as exc:
                return exc.sqlstate or "ERR"

    def activate_project() -> str:
        with _open_conn() as conn:
            try:
                with conn.transaction():
                    conn.execute("UPDATE projects SET status = 'active' WHERE project_id = %s", (p2,))
                    conn.execute("SELECT pg_sleep(0.1)")
                return "OK"
            except psycopg.Error as exc:
                return exc.sqlstate or "ERR"

    res_a, res_b = _run_two_concurrent(insert_member, activate_project)
    assert sorted([res_a, res_b]) == ["OK", "PM010"]

    active_sum = sql(
        "SELECT COALESCE(sum(pm.allocation_pct), 0) AS s "
        "FROM project_members pm JOIN projects p USING (project_id) "
        "WHERE pm.user_id = %s AND p.status = 'active'",
        (uid,),
    )[0]["s"]
    assert active_sum <= 100


def test_serializable_run_in_tx_retries_on_40001(client, sql, make_project, make_task):
    """run_in_tx на уровне SERIALIZABLE автоматически повторяет транзакцию при ошибке сериализации 40001."""
    pid = make_project()["project_id"]
    t1 = make_task(pid, priority=1)["task_id"]
    t2 = make_task(pid, priority=1)["task_id"]
    calls = {"b": 0}
    b_read_done = threading.Event()
    a_can_commit = threading.Event()

    # Классический write skew на SERIALIZABLE: обе читают обе задачи проекта и пишут в разные строки
    def worker_a() -> int:
        def op(conn):
            total = conn.execute("SELECT sum(priority) AS s FROM tasks WHERE project_id = %s", (pid,)).fetchone()["s"]
            b_read_done.wait(timeout=5)
            conn.execute("UPDATE tasks SET priority = %s WHERE task_id = %s", (min(5, total + 1), t1))
            a_can_commit.set()
            return total

        return run_in_tx(op, isolation_level=IsolationLevel.SERIALIZABLE, max_retries=3, base_delay=0.01)

    def worker_b() -> int:
        def op(conn):
            calls["b"] += 1
            total = conn.execute("SELECT sum(priority) AS s FROM tasks WHERE project_id = %s", (pid,)).fetchone()["s"]
            if calls["b"] == 1:
                b_read_done.set()
                a_can_commit.wait(timeout=5)
            conn.execute("UPDATE tasks SET priority = %s WHERE task_id = %s", (min(5, total + 1), t2))
            return total

        return run_in_tx(op, isolation_level=IsolationLevel.SERIALIZABLE, max_retries=3, base_delay=0.01)

    with ThreadPoolExecutor(max_workers=2) as pool:
        fa = pool.submit(worker_a)
        fb = pool.submit(worker_b)
        fa.result(timeout=15)
        fb.result(timeout=15)

    assert calls["b"] >= 2, "ожидался повтор транзакции после ошибки сериализации 40001"
    priorities = sorted(r["priority"] for r in sql("SELECT priority FROM tasks WHERE project_id = %s", (pid,)))
    # При последовательном выполнении: первая видит sum=2 -> ставит 3 (sum становится 4), вторая видит sum=4 -> ставит 5
    assert priorities == [3, 5]
