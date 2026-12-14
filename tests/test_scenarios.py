"""Автотесты бизнес-операций: позитивные сценарии и их побочные эффекты в связанных таблицах (Т8.2).

Проверяются: создание проекта с командой и договором, закрытие спринта, переход статуса задачи,
списание часов, этапы оплаты и ручное обновление материализованной сводки. Нарушения ограничений
и откаты транзакций проверяются в других модулях.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal

from helpers import assert_error, db_today, project_code, unique


def _dt(value: str) -> datetime:
    return datetime.fromisoformat(value)


def _stats_row(client, project_id: int, code: str) -> dict | None:
    """Строка проекта из GET /api/reports/project-stats (None, если проекта нет в снимке)."""
    resp = client.get("/api/reports/project-stats", params={"q": code, "limit": 100})
    assert resp.status_code == 200, resp.text
    rows = [r for r in resp.json()["items"] if r["project_id"] == project_id]
    return rows[0] if rows else None


# Запрос сверки из docs/derived_data.md (§5.2), ограниченный одним проектом: пустой результат = снимок совпадает с данными.
RECONCILE_SQL = """
WITH live AS (
    SELECT project_id,
           count(*)                                                       AS tasks_total,
           count(*) FILTER (WHERE status = 'done')                        AS tasks_done,
           count(*) FILTER (WHERE status <> 'done' AND due_date < CURRENT_DATE) AS tasks_overdue,
           COALESCE(sum(estimate_hours), 0)                               AS hours_planned,
           COALESCE(sum(estimate_hours) FILTER (WHERE status = 'done'), 0) AS hours_done
    FROM tasks
    WHERE project_id = %(pid)s
    GROUP BY project_id
)
SELECT m.project_id
FROM mv_project_stats m
FULL JOIN live ON live.project_id = m.project_id
WHERE COALESCE(m.project_id, live.project_id) = %(pid)s
  AND (m.tasks_total   IS DISTINCT FROM COALESCE(live.tasks_total, 0)
    OR m.tasks_done    IS DISTINCT FROM COALESCE(live.tasks_done, 0)
    OR m.tasks_overdue IS DISTINCT FROM COALESCE(live.tasks_overdue, 0)
    OR m.hours_planned IS DISTINCT FROM COALESCE(live.hours_planned, 0)
    OR m.hours_done    IS DISTINCT FROM COALESCE(live.hours_done, 0))
"""


def _to_in_progress(client, task_id: int, actor_id: int) -> None:
    resp = client.post(f"/api/tasks/{task_id}/transition", json={"status": "in_progress", "author_id": actor_id})
    assert resp.status_code == 200, resp.text


def _create_full(client, make_user, make_customer, contract_amount: str = "250000.00") -> dict:
    """POST /api/projects/full с заказчиком, двумя участниками и договором; возвращает тело запроса и ответ."""
    owner = make_user()
    dev = make_user()
    tester = make_user()
    customer = make_customer()
    payload = {
        "name": f"Full {unique()}",
        "code": project_code(),
        "owner_id": owner["user_id"],
        "start_date": db_today().isoformat(),
        "customer_id": customer["customer_id"],
        "members": [
            {"user_id": dev["user_id"], "role": "tester", "allocation_pct": 35},
            {"user_id": tester["user_id"]},
        ],
        "contract": {
            "number": f"Д-{unique()}",
            "signed_on": db_today().isoformat(),
            "amount": contract_amount,
            "budget_hours": "400.0",
        },
    }
    resp = client.post("/api/projects/full", json=payload)
    assert resp.status_code == 201, resp.text
    return {"payload": payload, "body": resp.json(), "owner": owner, "dev": dev, "tester": tester}


def test_create_project_full(client, actor_id, sql, make_user, make_customer):
    """Проект, команда и договор создаются одной операцией; видны в API, БД и аудите."""
    created = _create_full(client, make_user, make_customer)
    payload, body = created["payload"], created["body"]
    owner, dev, tester = created["owner"], created["dev"], created["tester"]
    project = body["project"]
    pid = project["project_id"]

    assert project["code"] == payload["code"]
    assert project["owner_id"] == owner["user_id"]
    assert project["customer_id"] == payload["customer_id"]

    members = {m["user_id"]: m for m in body["members"]}
    assert len(body["members"]) == 3
    assert members[owner["user_id"]]["role"] == "manager"
    assert members[owner["user_id"]]["allocation_pct"] == 30
    assert members[dev["user_id"]]["role"] == "tester"
    assert members[dev["user_id"]]["allocation_pct"] == 35
    # значения по умолчанию задаёт функция БД create_project
    assert members[tester["user_id"]]["role"] == "developer"
    assert members[tester["user_id"]]["allocation_pct"] == 50

    contract = body["contract"]
    assert contract["number"] == payload["contract"]["number"]
    assert contract["customer_id"] == payload["customer_id"]
    assert Decimal(contract["amount"]) == Decimal("250000.00")
    assert Decimal(contract["budget_hours"]) == Decimal("400.0")

    listed = client.get(f"/api/projects/{pid}/members")
    assert listed.status_code == 200, listed.text
    assert {(m["user_id"], m["role"], m["allocation_pct"]) for m in listed.json()} == {
        (m["user_id"], m["role"], m["allocation_pct"]) for m in body["members"]
    }

    rows = sql("SELECT number, amount, budget_hours, customer_id FROM contracts WHERE project_id = %s", (pid,))
    assert len(rows) == 1
    assert rows[0]["number"] == payload["contract"]["number"]
    assert rows[0]["amount"] == Decimal("250000.00")
    assert rows[0]["customer_id"] == payload["customer_id"]
    assert sql("SELECT count(*) AS n FROM project_members WHERE project_id = %s", (pid,))[0]["n"] == 3

    audit = sql(
        "SELECT table_name, operation, app_user_id FROM audit_log "
        "WHERE table_name IN ('projects', 'contracts') AND row_key = %s ORDER BY audit_id",
        (str(pid),),
    )
    assert {(a["table_name"], a["operation"]) for a in audit} == {("projects", "INSERT"), ("contracts", "INSERT")}
    assert len(audit) == 2
    assert all(a["app_user_id"] == actor_id for a in audit)


def test_close_sprint_moves_unfinished_and_refreshes_stats(
    client, actor_id, sql, make_project, add_member, make_task, make_sprint
):
    """Закрытие спринта переносит незавершённые задачи, активирует следующий спринт и обновляет сводку."""
    project = make_project()
    pid = project["project_id"]
    dev = add_member(pid, role="developer", allocation_pct=20)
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
        start_date=(today + timedelta(days=1)).isoformat(),
        end_date=(today + timedelta(days=14)).isoformat(),
    )

    def new_task() -> dict:
        return make_task(pid, sprint_id=s1["sprint_id"], estimate_hours=4, assignee_id=dev["user_id"])

    done_task, open_a, open_b = new_task(), new_task(), new_task()
    for status in ("in_progress", "review", "done"):
        resp = client.post(f"/api/tasks/{done_task['task_id']}/transition", json={"status": status})
        assert resp.status_code == 200, resp.text
    _to_in_progress(client, open_b["task_id"], actor_id)

    resp = client.post(f"/api/sprints/{s1['sprint_id']}/close")
    assert resp.status_code == 200, resp.text
    result = resp.json()
    assert result["closed_sprint_id"] == s1["sprint_id"]
    assert result["moved_tasks"] == 2
    assert result["stats_refreshed_at"] is not None

    by_number = {s["number"]: s for s in result["sprints"]}
    assert by_number[1]["status"] == "closed"
    assert by_number[2]["status"] == "active"

    sprint_of = {
        r["task_id"]: r["sprint_id"]
        for r in sql("SELECT task_id, sprint_id FROM tasks WHERE project_id = %s", (pid,))
    }
    assert sprint_of[done_task["task_id"]] == s1["sprint_id"]
    assert sprint_of[open_a["task_id"]] == s2["sprint_id"]
    assert sprint_of[open_b["task_id"]] == s2["sprint_id"]

    # сверка сводки с живыми данными (М3.4)
    stats = _stats_row(client, pid, project["code"])
    assert stats is not None
    assert _dt(stats["refreshed_at"]) >= _dt(result["stats_refreshed_at"])
    live = sql(
        "SELECT count(*) AS total, count(*) FILTER (WHERE status = 'done') AS done FROM tasks WHERE project_id = %s",
        (pid,),
    )[0]
    assert (live["total"], live["done"]) == (3, 1)
    assert stats["tasks_total"] == live["total"]
    assert stats["tasks_done"] == live["done"]
    assert sql(RECONCILE_SQL, {"pid": pid}) == [], "снимок mv_project_stats расходится с таблицей tasks"


def test_task_transition_flow(client, actor_id, sql, make_project, add_member, make_task):
    """Переход статуса пишет историю с автором, комментарий и completed_at при завершении."""
    project = make_project()
    pid = project["project_id"]
    dev = add_member(pid)
    task = make_task(pid, assignee_id=dev["user_id"])
    tid = task["task_id"]
    assert task["status"] == "todo"
    assert task["completed_at"] is None

    resp = client.post(
        f"/api/tasks/{tid}/transition",
        json={"status": "in_progress", "comment": "Беру в работу", "author_id": actor_id},
    )
    assert resp.status_code == 200, resp.text
    out = resp.json()
    assert out["task"]["status"] == "in_progress"
    assert out["comment"]["body"] == "Беру в работу"
    assert out["comment"]["author_id"] == actor_id
    assert out["history"][0]["old_status"] == "todo"
    assert out["history"][0]["new_status"] == "in_progress"
    assert out["history"][0]["changed_by"] == actor_id

    assert client.get(f"/api/tasks/{tid}").json()["status"] == "in_progress"
    comments = client.get(f"/api/tasks/{tid}/comments")
    assert comments.status_code == 200, comments.text
    assert [c["body"] for c in comments.json()["items"]] == ["Беру в работу"]

    for status in ("review", "done"):
        resp = client.post(f"/api/tasks/{tid}/transition", json={"status": status})
        assert resp.status_code == 200, resp.text
    card = client.get(f"/api/tasks/{tid}").json()
    assert card["status"] == "done"
    assert card["completed_at"] is not None
    assert sql("SELECT completed_at FROM tasks WHERE task_id = %s", (tid,))[0]["completed_at"] is not None

    history = sql(
        "SELECT old_status, new_status, changed_by FROM task_status_history WHERE task_id = %s ORDER BY history_id",
        (tid,),
    )
    assert [(h["old_status"], h["new_status"]) for h in history] == [
        (None, "todo"),
        ("todo", "in_progress"),
        ("in_progress", "review"),
        ("review", "done"),
    ]
    assert all(h["changed_by"] == actor_id for h in history)


def test_worklogs_create_and_filter(client, actor_id, sql, make_project, add_member, make_task):
    """Списание часов создаёт запись; фильтры по задаче и датам возвращают только подходящие."""
    project = make_project()
    pid = project["project_id"]
    dev = add_member(pid)
    task = make_task(pid, assignee_id=dev["user_id"])
    tid = task["task_id"]
    _to_in_progress(client, tid, actor_id)

    today = sql("SELECT CURRENT_DATE AS d")[0]["d"]
    # дата работ не может быть раньше создания задачи, поэтому сдвигаем создание в прошлое напрямую в БД
    sql("UPDATE tasks SET created_at = created_at - interval '10 days' WHERE task_id = %s", (tid,))
    earlier = today - timedelta(days=3)

    resp = client.post(
        "/api/worklogs",
        json={"task_id": tid, "user_id": dev["user_id"], "work_date": today.isoformat(), "hours": 2.5},
    )
    assert resp.status_code == 201, resp.text
    first = resp.json()
    assert Decimal(first["hours"]) == Decimal("2.5")
    assert first["task_id"] == tid
    assert first["user_id"] == dev["user_id"]

    listed = client.get("/api/worklogs", params={"task_id": tid})
    assert listed.status_code == 200, listed.text
    assert listed.json()["total"] == 1
    assert Decimal(listed.json()["items"][0]["hours"]) == Decimal("2.5")

    resp = client.post(
        "/api/worklogs",
        json={"task_id": tid, "user_id": dev["user_id"], "work_date": earlier.isoformat(), "hours": 1.5},
    )
    assert resp.status_code == 201, resp.text
    second = resp.json()

    assert client.get("/api/worklogs", params={"task_id": tid}).json()["total"] == 2
    window = client.get(
        "/api/worklogs",
        params={"task_id": tid, "date_from": earlier.isoformat(), "date_to": earlier.isoformat()},
    )
    assert window.status_code == 200, window.text
    assert window.json()["total"] == 1
    assert window.json()["items"][0]["worklog_id"] == second["worklog_id"]
    assert Decimal(window.json()["items"][0]["hours"]) == Decimal("1.5")

    rows = sql("SELECT sum(hours) AS h, count(*) AS n FROM worklogs WHERE task_id = %s", (tid,))[0]
    assert (rows["n"], rows["h"]) == (2, Decimal("4.0"))


def test_milestones_lifecycle(client, sql, make_user, make_customer):
    """Этапы оплаты проходят planned -> invoiced -> paid с метками времени; явный момент перехода сохраняется."""
    created = _create_full(client, make_user, make_customer, contract_amount="100000.00")
    pid = created["body"]["project"]["project_id"]
    due = (db_today() + timedelta(days=30)).isoformat()

    ids = []
    for title, amount in (("Аванс", "40000.00"), ("Финал", "60000.00")):
        resp = client.post(f"/api/projects/{pid}/milestones", json={"title": title, "amount": amount, "due_date": due})
        assert resp.status_code == 201, resp.text
        m = resp.json()
        assert m["status"] == "planned"
        assert m["invoiced_at"] is None and m["paid_at"] is None
        ids.append(m["milestone_id"])
    first, second = ids

    resp = client.post(f"/api/milestones/{first}/advance")
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "invoiced"
    assert resp.json()["invoiced_at"] is not None
    assert resp.json()["paid_at"] is None

    resp = client.post(f"/api/milestones/{first}/advance")
    assert resp.status_code == 200, resp.text
    paid = resp.json()
    assert paid["status"] == "paid"
    assert paid["paid_at"] is not None
    assert _dt(paid["paid_at"]) >= _dt(paid["invoiced_at"])

    resp = client.post(f"/api/milestones/{second}/advance", json={"status": "invoiced", "at": "2026-12-10T10:00:00"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "invoiced"
    assert _dt(resp.json()["invoiced_at"]) == datetime(2026, 12, 10, 10, 0, 0)

    listed = client.get(f"/api/projects/{pid}/milestones").json()
    assert {m["milestone_id"]: m["status"] for m in listed} == {first: "paid", second: "invoiced"}
    rows = sql("SELECT status, invoiced_at FROM contract_milestones WHERE milestone_id = %s", (second,))
    assert rows[0]["status"] == "invoiced"
    assert rows[0]["invoiced_at"] == datetime(2026, 12, 10, 10, 0, 0)


def test_stats_snapshot_needs_manual_refresh(client, make_project, make_task):
    """Сводка mv_project_stats - снимок: новая задача появляется в ней только после явного обновления."""
    project = make_project()
    pid = project["project_id"]

    resp = client.post("/api/reports/project-stats/refresh")
    assert resp.status_code == 200, resp.text
    assert resp.json()["refreshed_at"] is not None

    before = _stats_row(client, pid, project["code"])
    assert before is not None
    assert before["tasks_total"] == 0

    make_task(pid)
    stale = _stats_row(client, pid, project["code"])
    assert stale is not None
    if stale["refreshed_at"] == before["refreshed_at"]:
        # снимок не обновлялся — новая задача в нём ещё не видна
        assert stale["tasks_total"] == before["tasks_total"]
    # иначе между чтениями сводку обновил кто-то другой (например, сервис refresher) — это не ошибка

    resp = client.post("/api/reports/project-stats/refresh")
    assert resp.status_code == 200, resp.text
    refreshed = _stats_row(client, pid, project["code"])
    assert refreshed is not None
    assert refreshed["tasks_total"] == before["tasks_total"] + 1
    assert _dt(refreshed["refreshed_at"]) >= _dt(before["refreshed_at"])


def test_stats_filter_and_sort(client, make_project):
    """Сводка фильтруется по коду, сортируется только по белому списку и показывает свежесть снимка."""
    project = make_project()
    resp = client.post("/api/reports/project-stats/refresh")
    assert resp.status_code == 200, resp.text

    resp = client.get("/api/reports/project-stats", params={"q": project["code"], "sort_by": "tasks_total", "sort_dir": "desc"})
    assert resp.status_code == 200, resp.text
    page = resp.json()
    assert project["project_id"] in {r["project_id"] for r in page["items"]}
    assert page["refreshed_at"] is not None
    assert page["staleness_seconds"] is not None and page["staleness_seconds"] >= 0

    assert_error(client.get("/api/reports/project-stats", params={"sort_by": "password"}), 422, "INVALID_SORT")
