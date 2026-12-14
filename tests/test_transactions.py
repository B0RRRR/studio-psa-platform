"""Атомарность и полный откат составных операций (Т8.3, Т5.2).

На каждую составную операцию - пара тестов: успех (счётчики растут на точные величины) и сбой
В СЕРЕДИНЕ операции, когда часть строк уже записана внутри транзакции: снимок состояния «до» == «после».
Снимок - глобальные count(*) по таблицам; тесты идут последовательно в одном процессе и других записей не делают.
"""

from __future__ import annotations

import json
from datetime import timedelta

from helpers import assert_error, db_today, project_code, unique

MISSING_USER_ID = 2_000_000_000
SNAPSHOT_TABLES = ("projects", "project_members", "contracts", "comments", "task_status_history", "audit_log")


def _snapshot(sql) -> dict[str, int]:
    """Снимок: число строк в каждой таблице, затрагиваемой составными операциями."""
    return {t: sql(f"SELECT count(*) AS n FROM {t}")[0]["n"] for t in SNAPSHOT_TABLES}


def _delta(before: dict[str, int], after: dict[str, int]) -> dict[str, int]:
    return {t: after[t] - before[t] for t in SNAPSHOT_TABLES}


def _project_payload(owner_id: int, code: str | None = None, **extra) -> dict:
    payload = {
        "name": f"Project {unique()}",
        "code": code or project_code(),
        "owner_id": owner_id,
        "start_date": db_today().isoformat(),
    }
    payload.update(extra)
    return payload


def _contract(number: str) -> dict:
    return {"number": number, "signed_on": db_today().isoformat(), "amount": "1000.00", "budget_hours": "100.0"}


def _no_project(sql, code: str) -> None:
    assert sql("SELECT 1 FROM projects WHERE code = %s", (code,)) == [], f"проект {code} не должен существовать"


# --- POST /api/projects/full -------------------------------------------------------------------------------------


def test_project_full_success_counts(client, sql, make_user, make_customer):
    """Успех: проект +1, участники +(владелец + 2), договор +1, аудит +2 (projects и contracts; project_members не аудируется)."""
    owner, m1, m2 = make_user(), make_user(), make_user()
    customer = make_customer()
    before = _snapshot(sql)
    payload = _project_payload(
        owner["user_id"],
        customer_id=customer["customer_id"],
        members=[{"user_id": m1["user_id"], "allocation_pct": 20}, {"user_id": m2["user_id"], "allocation_pct": 20}],
        contract=_contract(f"TX-{unique()}"),
    )
    resp = client.post("/api/projects/full", json=payload)
    assert resp.status_code == 201, resp.text
    after = _snapshot(sql)
    assert _delta(before, after) == {
        "projects": 1,
        "project_members": 3,
        "contracts": 1,
        "comments": 0,
        "task_status_history": 0,
        "audit_log": 2,
    }


def test_project_full_rollback_on_second_member_missing(client, sql, make_user):
    """Сбой на втором участнике (23503): проект, владелец и первый участник уже вставлены - откат полный."""
    owner, m1 = make_user(), make_user()
    code = project_code()
    before = _snapshot(sql)
    payload = _project_payload(
        owner["user_id"],
        code=code,
        members=[{"user_id": m1["user_id"], "allocation_pct": 20}, {"user_id": MISSING_USER_ID, "allocation_pct": 20}],
    )
    assert_error(client.post("/api/projects/full", json=payload), 409, "23503")
    assert _snapshot(sql) == before
    _no_project(sql, code)


def test_project_full_rollback_on_duplicate_contract_number(client, sql, make_user, make_customer):
    """Сбой на последней вставке (дубликат номера договора, 23505): проект и вся команда откатываются."""
    customer = make_customer()
    number = f"TX-{unique()}"
    first = client.post(
        "/api/projects/full",
        json=_project_payload(make_user()["user_id"], customer_id=customer["customer_id"], contract=_contract(number)),
    )
    assert first.status_code == 201, first.text

    code = project_code()
    before = _snapshot(sql)
    payload = _project_payload(
        make_user()["user_id"],
        code=code,
        customer_id=customer["customer_id"],
        members=[{"user_id": make_user()["user_id"], "allocation_pct": 20}],
        contract=_contract(number),
    )
    assert_error(client.post("/api/projects/full", json=payload), 409, "23505")
    assert _snapshot(sql) == before
    _no_project(sql, code)


def test_project_full_rollback_on_contract_without_customer(client, sql, make_user):
    """Договор без заказчика (PM005): ошибка до вставок - ничего не изменилось."""
    code = project_code()
    before = _snapshot(sql)
    payload = _project_payload(make_user()["user_id"], code=code, contract=_contract(f"TX-{unique()}"))
    assert_error(client.post("/api/projects/full", json=payload), 422, "PM005")
    assert _snapshot(sql) == before
    _no_project(sql, code)


# --- POST /api/tasks/{id}/transition -----------------------------------------------------------------------------


def _task_state(sql, task_id: int) -> dict:
    return sql("SELECT status, completed_at FROM tasks WHERE task_id = %s", (task_id,))[0]


def test_transition_success_counts(client, sql, actor_id, make_project, add_member, make_task):
    """Успех: статус меняется, история +1, комментарий +1."""
    pid = make_project()["project_id"]
    dev = add_member(pid)
    task = make_task(pid, assignee_id=dev["user_id"])
    before = _snapshot(sql)
    resp = client.post(
        f"/api/tasks/{task['task_id']}/transition",
        json={"status": "in_progress", "comment": "Начал работу", "author_id": actor_id},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["task"]["status"] == "in_progress"
    assert _task_state(sql, task["task_id"])["status"] == "in_progress"
    delta = _delta(before, _snapshot(sql))
    assert delta["task_status_history"] == 1
    assert delta["comments"] == 1
    assert delta["projects"] == delta["project_members"] == delta["contracts"] == 0


def test_transition_rollback_on_blank_comment(client, sql, actor_id, make_project, add_member, make_task):
    """Пустой комментарий (23514) после UPDATE статуса: статус, история, комментарии и completed_at не меняются."""
    pid = make_project()["project_id"]
    dev = add_member(pid)
    task = make_task(pid, assignee_id=dev["user_id"])
    tid = task["task_id"]
    for status in ("in_progress", "review"):
        assert client.post(f"/api/tasks/{tid}/transition", json={"status": status}).status_code == 200

    before = _snapshot(sql)
    state_before = _task_state(sql, tid)
    resp = client.post(
        f"/api/tasks/{tid}/transition", json={"status": "done", "comment": "   ", "author_id": actor_id}
    )
    assert_error(resp, 422, "23514")
    assert _snapshot(sql) == before
    assert _task_state(sql, tid) == state_before
    assert state_before["status"] == "review" and state_before["completed_at"] is None
    assert client.get(f"/api/tasks/{tid}").json()["status"] == "review"


def test_transition_rollback_on_missing_author(client, sql, make_project, add_member, make_task):
    """Допустимая смена статуса + несуществующий автор комментария (23503): ничего не сохранилось."""
    pid = make_project()["project_id"]
    dev = add_member(pid)
    task = make_task(pid, assignee_id=dev["user_id"])
    tid = task["task_id"]
    before = _snapshot(sql)
    state_before = _task_state(sql, tid)
    resp = client.post(
        f"/api/tasks/{tid}/transition",
        json={"status": "in_progress", "comment": "Текст", "author_id": MISSING_USER_ID},
    )
    assert_error(resp, 409, "23503")
    assert _snapshot(sql) == before
    assert _task_state(sql, tid) == state_before
    assert client.get(f"/api/tasks/{tid}").json()["status"] == state_before["status"] == "todo"


# --- POST /api/sprints/{id}/close --------------------------------------------------------------------------------


def _sprint_setup(make_project, add_member, make_task, make_sprint, capacity2: int):
    """Активный спринт 1 с двумя незавершёнными задачами по 4 ч и плановый спринт 2 заданной ёмкости."""
    project = make_project()
    pid = project["project_id"]
    dev = add_member(pid)
    today = db_today()
    s1 = make_sprint(
        pid,
        number=1,
        status="active",
        start_date=(today - timedelta(days=13)).isoformat(),
        end_date=today.isoformat(),
    )
    s2 = make_sprint(
        pid,
        number=2,
        status="planned",
        capacity_hours=capacity2,
        start_date=(today + timedelta(days=1)).isoformat(),
        end_date=(today + timedelta(days=14)).isoformat(),
    )
    tasks = [
        make_task(pid, sprint_id=s1["sprint_id"], estimate_hours=4, assignee_id=dev["user_id"]) for _ in range(2)
    ]
    return pid, s1, s2, [t["task_id"] for t in tasks]


def _sprint_state(sql, s1: dict, s2: dict, task_ids: list[int]) -> dict:
    sprints = sql(
        "SELECT sprint_id, status FROM sprints WHERE sprint_id IN (%s, %s) ORDER BY sprint_id",
        (s1["sprint_id"], s2["sprint_id"]),
    )
    tasks = sql("SELECT task_id, sprint_id FROM tasks WHERE task_id = ANY(%s) ORDER BY task_id", (task_ids,))
    return {"sprints": sprints, "tasks": tasks}


def test_close_sprint_success_moves_tasks(client, sql, make_project, add_member, make_task, make_sprint):
    """Успех при достаточной ёмкости: спринт 1 закрыт, спринт 2 активен, обе задачи перенесены."""
    _, s1, s2, task_ids = _sprint_setup(make_project, add_member, make_task, make_sprint, capacity2=80)
    resp = client.post(f"/api/sprints/{s1['sprint_id']}/close")
    assert resp.status_code == 200, resp.text
    assert resp.json()["moved_tasks"] == 2
    state = _sprint_state(sql, s1, s2, task_ids)
    assert [s["status"] for s in state["sprints"]] == ["closed", "active"]
    assert {t["sprint_id"] for t in state["tasks"]} == {s2["sprint_id"]}


def test_close_sprint_rollback_on_capacity_overflow(client, sql, make_project, add_member, make_task, make_sprint):
    """PM004 при переносе (после смены статусов спринтов): спринты и задачи не изменились.

    Обновление mv_project_stats в этом запросе не выполняется: PM004 возникает раньше. Проверка сводки
    вторичная и сравнивает только устойчивый столбец tasks_total, без refreshed_at: сервис refresher
    может обновить сводку в любой момент.
    """
    pid, s1, s2, task_ids = _sprint_setup(make_project, add_member, make_task, make_sprint, capacity2=5)
    sql("SELECT refresh_project_stats()")
    stats_sql = "SELECT tasks_total FROM mv_project_stats WHERE project_id = %s"
    stats_before = sql(stats_sql, (pid,))
    assert len(stats_before) == 1
    state_before = _sprint_state(sql, s1, s2, task_ids)
    assert [s["status"] for s in state_before["sprints"]] == ["active", "planned"]
    snap_before = _snapshot(sql)

    assert_error(client.post(f"/api/sprints/{s1['sprint_id']}/close"), 409, "PM004")

    state_after = _sprint_state(sql, s1, s2, task_ids)
    assert state_after == state_before
    assert {t["sprint_id"] for t in state_after["tasks"]} == {s1["sprint_id"]}
    assert sql(stats_sql, (pid,)) == stats_before
    assert _snapshot(sql) == snap_before


# --- уровень БД без API ------------------------------------------------------------------------------------------


def test_db_create_project_atomic_on_duplicate_contract(client, sql, sql_error, make_user, make_customer):
    """create_project как один оператор: дубликат номера договора (23505) не оставляет следов."""
    customer = make_customer()
    number = f"TX-{unique()}"
    first = client.post(
        "/api/projects/full",
        json=_project_payload(make_user()["user_id"], customer_id=customer["customer_id"], contract=_contract(number)),
    )
    assert first.status_code == 201, first.text

    code = project_code()
    owner, member = make_user()["user_id"], make_user()["user_id"]
    before = _snapshot(sql)
    state = sql_error(
        "SELECT create_project(p_name => %s, p_code => %s, p_owner => %s, p_start => %s, p_customer => %s, "
        "p_members => %s::jsonb, p_contract => %s::jsonb)",
        (
            "DB level",
            code,
            owner,
            db_today(),
            customer["customer_id"],
            json.dumps([{"user_id": member, "allocation_pct": 20}]),
            json.dumps(_contract(number)),
        ),
    )
    assert state == "23505"
    assert _snapshot(sql) == before
    _no_project(sql, code)


# --- гигиена соединений ------------------------------------------------------------------------------------------


def test_connection_usable_after_failed_request(client, sql, make_user):
    """После неуспешного запроса соединение пула не остаётся в прерванной транзакции."""
    owner = make_user()
    bad = _project_payload(owner["user_id"], members=[{"user_id": MISSING_USER_ID}])
    assert_error(client.post("/api/projects/full", json=bad), 409, "23503")

    assert client.get("/health").status_code == 200
    before = _snapshot(sql)
    resp = client.post("/api/projects/full", json=_project_payload(owner["user_id"]))
    assert resp.status_code == 201, resp.text
    delta = _delta(before, _snapshot(sql))
    assert (delta["projects"], delta["project_members"], delta["contracts"]) == (1, 1, 0)
