"""Автотесты ограничений целостности и некорректных операций (Т8.1).

Разделы:
  A - 25 проб из db/demo/constraints.sql, воспроизведённые на собственных данных;
  B - остальные коды PM (PM003, PM005, PM006, PM007);
  C - права роли pm_app (ожидается 42501);
  D - проверка входных данных API (ошибок БД нет).

Каждый тест создаёт собственные записи и не зависит от порядка и от seed-данных.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from helpers import assert_error, db_today, project_code, unique

# Несуществующий идентификатор в пределах INTEGER (иначе БД вернёт 22003 вместо 404).
MISSING_ID = 2_000_000_000


# --------------------------------------------------------------------------- локальные помощники


def _full_project(client, make_user, make_customer, *, amount: int = 1000, **overrides) -> dict:
    """POST /api/projects/full: проект с заказчиком и договором; возвращает тело ответа."""
    payload = {
        "name": f"Project {unique()}",
        "code": project_code(),
        "owner_id": make_user()["user_id"],
        "start_date": db_today().isoformat(),
        "customer_id": make_customer()["customer_id"],
        "contract": {
            "number": f"C-{unique()}",
            "signed_on": db_today().isoformat(),
            "amount": amount,
            "budget_hours": 100,
        },
    }
    payload.update(overrides)
    resp = client.post("/api/projects/full", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


def _transition(client, task_id: int, status: str):
    return client.post(f"/api/tasks/{task_id}/transition", json={"status": status})


def _activate(client, project_id: int) -> None:
    resp = client.patch(f"/api/projects/{project_id}", json={"status": "active"})
    assert resp.status_code == 200, resp.text


def _task_in_progress(client, make_task, project_id: int, user_id: int) -> dict:
    """Задача с исполнителем, переведённая в in_progress (исполнитель - участник проекта)."""
    task = make_task(project_id, assignee_id=user_id)
    resp = _transition(client, task["task_id"], "in_progress")
    assert resp.status_code == 200, resp.text
    return task


# --------------------------------------------------------------------------- A. пробы constraints.sql


def test_probe01_bad_email(client):
    """Проба 1: некорректный адрес почты -> CHECK 23514 (422)."""
    resp = client.post("/api/users", json={"full_name": "Тест", "email": "test-at-mail"})
    assert_error(resp, 422, "23514")


def test_probe02_duplicate_project_code(client, make_project, make_user):
    """Проба 2: повтор кода проекта -> UNIQUE 23505 (409)."""
    project = make_project()
    resp = client.post(
        "/api/projects",
        json={
            "name": f"Повтор {unique()}",
            "code": project["code"],
            "owner_id": make_user()["user_id"],
            "start_date": db_today().isoformat(),
        },
    )
    assert_error(resp, 409, "23505")


def test_probe03_project_end_before_start(client, make_project):
    """Проба 3: окончание проекта раньше начала -> CHECK 23514 (422)."""
    project = make_project()
    earlier = (db_today() - timedelta(days=30)).isoformat()
    resp = client.patch(f"/api/projects/{project['project_id']}", json={"end_date": earlier})
    assert_error(resp, 422, "23514")


def test_probe03_project_create_end_before_start(client, make_user):
    """Проба 3 (вариант создания): end_date < start_date в POST /api/projects -> 23514 (422)."""
    resp = client.post(
        "/api/projects",
        json={
            "name": f"Project {unique()}",
            "code": project_code(),
            "owner_id": make_user()["user_id"],
            "start_date": db_today().isoformat(),
            "end_date": (db_today() - timedelta(days=1)).isoformat(),
        },
    )
    assert_error(resp, 422, "23514")


def test_probe04_priority_out_of_range_api(client, make_project, make_task):
    """Проба 4 (API): приоритет 7 отсекается валидацией Pydantic -> 422 без code."""
    task = make_task(make_project()["project_id"])
    resp = client.patch(f"/api/tasks/{task['task_id']}", json={"priority": 7})
    assert_error(resp, 422, None)


def test_probe04_priority_out_of_range_db(sql_error, make_project, make_task):
    """Проба 4 (БД): приоритет 7 напрямую в SQL -> CHECK 23514."""
    task = make_task(make_project()["project_id"])
    assert sql_error("UPDATE tasks SET priority = 7 WHERE task_id = %s", (task["task_id"],)) == "23514"


def test_probe05_assignee_not_member(client, make_project, make_task, make_user):
    """Проба 5: исполнитель не участник проекта -> составной FK 23503 (409)."""
    task = make_task(make_project()["project_id"])
    stranger = make_user()["user_id"]
    resp = client.patch(f"/api/tasks/{task['task_id']}", json={"assignee_id": stranger})
    assert_error(resp, 409, "23503")


def test_probe06_todo_to_done(client, make_project, make_task):
    """Проба 6: переход todo -> done -> триггер PM001 (409)."""
    task = make_task(make_project()["project_id"])
    assert_error(_transition(client, task["task_id"], "done"), 409, "PM001")


def test_probe07_in_progress_without_assignee(client, make_project, make_task):
    """Проба 7: взять в работу неназначенную задачу -> триггер PM002 (422)."""
    task = make_task(make_project()["project_id"])
    assert_error(_transition(client, task["task_id"], "in_progress"), 422, "PM002")


def test_probe08_sprint_without_estimate(client, make_project, make_task, make_sprint):
    """Проба 8: неоценённая задача в спринте -> CHECK 23514 (422)."""
    pid = make_project()["project_id"]
    sprint = make_sprint(pid)
    task = make_task(pid)  # estimate_hours = NULL
    resp = client.patch(f"/api/tasks/{task['task_id']}", json={"sprint_id": sprint["sprint_id"]})
    assert_error(resp, 422, "23514")


def test_probe09_sprint_of_other_project(client, make_project, make_task, make_sprint):
    """Проба 9: задача в спринте чужого проекта -> составной FK 23503 (409)."""
    pid = make_project()["project_id"]
    foreign_sprint = make_sprint(make_project()["project_id"])
    task = make_task(pid, estimate_hours=5)
    resp = client.patch(f"/api/tasks/{task['task_id']}", json={"sprint_id": foreign_sprint["sprint_id"]})
    assert_error(resp, 409, "23503")


def test_probe10_sprint_over_capacity(client, make_project, make_task, make_sprint):
    """Проба 10: превышение ёмкости спринта -> триггер PM004 (409)."""
    pid = make_project()["project_id"]
    sprint = make_sprint(pid, capacity_hours=80)
    make_task(pid, estimate_hours=60, sprint_id=sprint["sprint_id"])
    other = make_task(pid, estimate_hours=10)
    resp = client.patch(
        f"/api/tasks/{other['task_id']}", json={"estimate_hours": 30, "sprint_id": sprint["sprint_id"]}
    )
    assert_error(resp, 409, "PM004")


def test_probe11_overlapping_sprints(client, make_project, make_sprint):
    """Проба 11: пересечение спринтов проекта -> EXCLUDE 23P01 (409)."""
    pid = make_project()["project_id"]
    first = make_sprint(pid, number=1)
    resp = client.post(
        f"/api/projects/{pid}/sprints",
        json={
            "number": 2,
            "start_date": first["end_date"],  # последний день первого спринта пересекается
            "end_date": (date.fromisoformat(first["end_date"]) + timedelta(days=13)).isoformat(),
            "capacity_hours": 80,
        },
    )
    assert_error(resp, 409, "23P01")


def test_probe12_second_active_sprint(client, make_project, make_sprint):
    """Проба 12: второй активный спринт проекта -> частичный UNIQUE 23505 (409)."""
    pid = make_project()["project_id"]
    first = make_sprint(pid, number=1, status="active")
    start = date.fromisoformat(first["end_date"]) + timedelta(days=1)
    resp = client.post(
        f"/api/projects/{pid}/sprints",
        json={
            "number": 2,
            "start_date": start.isoformat(),
            "end_date": (start + timedelta(days=13)).isoformat(),
            "capacity_hours": 80,
            "status": "active",
        },
    )
    assert_error(resp, 409, "23505")


def test_probe13_contract_project_to_internal(client, make_user, make_customer):
    """Проба 13: customer_id=NULL у проекта с договором -> каскад обнуляет NOT NULL столбец договора, 23502 (422)."""
    created = _full_project(client, make_user, make_customer)
    resp = client.patch(f"/api/projects/{created['project']['project_id']}", json={"customer_id": None})
    assert_error(resp, 422, "23502")


def test_probe14_second_contract(client, sql_error, make_user, make_customer):
    """Проба 14: второй договор у проекта -> PRIMARY KEY 23505 (SQL, API-эндпоинта нет)."""
    created = _full_project(client, make_user, make_customer)
    project = created["project"]
    code = sql_error(
        "INSERT INTO contracts (project_id, customer_id, number, signed_on, amount, budget_hours) "
        "VALUES (%s, %s, %s, CURRENT_DATE, 1, 1)",
        (project["project_id"], project["customer_id"], f"D-{unique()}"),
    )
    assert code == "23505"


def test_probe15_delete_customer_with_projects(client, make_customer, make_project):
    """Проба 15: удаление заказчика, у которого есть проекты -> FK RESTRICT 23503 (409)."""
    customer = make_customer()
    make_project(customer_id=customer["customer_id"])
    resp = client.delete(f"/api/customers/{customer['customer_id']}")
    assert_error(resp, 409, "23503")


def test_probe16_blank_comment(client, make_project, make_task, actor_id):
    """Проба 16: пустой (из пробелов) комментарий -> CHECK 23514 (422)."""
    task = make_task(make_project()["project_id"])
    resp = client.post(f"/api/tasks/{task['task_id']}/comments", json={"author_id": actor_id, "body": "   "})
    assert_error(resp, 422, "23514")


def test_probe17_delete_assigned_mark(sql, sql_error, make_project, make_task):
    """Проба 17: удаление метки, назначенной задаче -> FK RESTRICT 23503 (SQL, API-эндпоинта нет)."""
    task = make_task(make_project()["project_id"])
    mark_id = sql("INSERT INTO marks (name) VALUES (%s) RETURNING mark_id", (f"mark-{unique()}",))[0]["mark_id"]
    sql("INSERT INTO marks_tasks (mark_id, task_id) VALUES (%s, %s)", (mark_id, task["task_id"]))
    assert sql_error("DELETE FROM marks WHERE mark_id = %s", (mark_id,)) == "23503"


def test_probe18_rate_not_positive(sql_error, make_user):
    """Проба 18: часовая ставка <= 0 -> CHECK 23514 (SQL)."""
    user_id = make_user()["user_id"]
    code = sql_error(
        "INSERT INTO employee_rates (user_id, hourly_cost, valid_from) VALUES (%s, 0, '2026-12-01')", (user_id,)
    )
    assert code == "23514"


def test_probe19_overlapping_rates(sql, sql_error, make_user):
    """Проба 19: пересечение периодов ставок сотрудника -> EXCLUDE 23P01 (SQL)."""
    user_id = make_user()["user_id"]
    sql(
        "INSERT INTO employee_rates (user_id, hourly_cost, valid_from, valid_to) "
        "VALUES (%s, 2000, '2026-06-01', '2026-06-30')",
        (user_id,),
    )
    code = sql_error(
        "INSERT INTO employee_rates (user_id, hourly_cost, valid_from, valid_to) "
        "VALUES (%s, 2100, '2026-06-15', '2026-07-15')",
        (user_id,),
    )
    assert code == "23P01"


def test_probe20_milestones_over_contract(client, make_user, make_customer):
    """Проба 20: сумма этапов превышает сумму договора -> триггер PM008 (409)."""
    pid = _full_project(client, make_user, make_customer, amount=1000)["project"]["project_id"]
    due = db_today().isoformat()
    ok = client.post(f"/api/projects/{pid}/milestones", json={"title": "Этап 1", "amount": 600, "due_date": due})
    assert ok.status_code == 201, ok.text
    resp = client.post(f"/api/projects/{pid}/milestones", json={"title": "Сверх договора", "amount": 500, "due_date": due})
    assert_error(resp, 409, "PM008")


def test_probe21_contract_amount_below_milestones(client, sql_error, make_user, make_customer):
    """Проба 21: уменьшение суммы договора ниже суммы этапов -> триггер PM008 (SQL, API-эндпоинта нет)."""
    pid = _full_project(client, make_user, make_customer, amount=1000)["project"]["project_id"]
    resp = client.post(
        f"/api/projects/{pid}/milestones",
        json={"title": "Этап", "amount": 800, "due_date": db_today().isoformat()},
    )
    assert resp.status_code == 201, resp.text
    assert sql_error("UPDATE contracts SET amount = 500 WHERE project_id = %s", (pid,)) == "PM008"


def _milestone(client, make_user, make_customer) -> int:
    pid = _full_project(client, make_user, make_customer, amount=1000)["project"]["project_id"]
    resp = client.post(
        f"/api/projects/{pid}/milestones",
        json={"title": "Этап", "amount": 100, "due_date": db_today().isoformat()},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["milestone_id"]


def test_probe22_milestone_planned_to_paid(client, make_user, make_customer):
    """Проба 22: перескок planned -> paid -> триггер PM009 (409)."""
    mid = _milestone(client, make_user, make_customer)
    resp = client.post(f"/api/milestones/{mid}/advance", json={"status": "paid"})
    assert_error(resp, 409, "PM009")


def test_probe23_milestone_paid_to_invoiced(client, make_user, make_customer):
    """Проба 23: откат paid -> invoiced -> триггер PM009 (409)."""
    mid = _milestone(client, make_user, make_customer)
    for step in ("invoiced", "paid"):
        ok = client.post(f"/api/milestones/{mid}/advance", json={"status": step})
        assert ok.status_code == 200, ok.text
    resp = client.post(f"/api/milestones/{mid}/advance", json={"status": "invoiced"})
    assert_error(resp, 409, "PM009")


def test_probe24_allocation_over_100_active(client, make_project, add_member, make_user):
    """Проба 24: суммарная аллокация по активным проектам > 100 % -> триггер PM010 (409)."""
    user_id = make_user()["user_id"]
    p1 = make_project()["project_id"]
    p2 = make_project()["project_id"]
    add_member(p1, user_id, allocation_pct=60)
    add_member(p2, user_id, allocation_pct=30)
    _activate(client, p1)
    _activate(client, p2)
    resp = client.patch(f"/api/projects/{p1}/members/{user_id}", json={"allocation_pct": 80})
    assert_error(resp, 409, "PM010")


def test_probe25_activation_over_100(client, make_project, add_member, make_user):
    """Проба 25: активация проекта, при которой аллокация участника > 100 % -> триггер PM010 (409)."""
    user_id = make_user()["user_id"]
    p1 = make_project()["project_id"]
    p2 = make_project()["project_id"]
    add_member(p1, user_id, allocation_pct=60)
    add_member(p2, user_id, allocation_pct=60)
    _activate(client, p1)
    resp = client.patch(f"/api/projects/{p2}", json={"status": "active"})
    assert_error(resp, 409, "PM010")


# --------------------------------------------------------------------------- B. остальные коды PM


def test_pm003_close_non_active_sprint(client, make_project, make_sprint):
    """PM003: закрыть можно только активный спринт; planned -> 409."""
    sprint = make_sprint(make_project()["project_id"], status="planned")
    resp = client.post(f"/api/sprints/{sprint['sprint_id']}/close")
    assert_error(resp, 409, "PM003")


def test_pm005_contract_without_customer(client, make_user):
    """PM005: договор у проекта без заказчика -> 422."""
    resp = client.post(
        "/api/projects/full",
        json={
            "name": f"Project {unique()}",
            "code": project_code(),
            "owner_id": make_user()["user_id"],
            "start_date": db_today().isoformat(),
            "contract": {
                "number": f"C-{unique()}",
                "signed_on": db_today().isoformat(),
                "amount": 1000,
                "budget_hours": 10,
            },
        },
    )
    assert_error(resp, 422, "PM005")


def test_pm006_worklog_over_24h_per_day(client, sql, make_project, add_member, make_task, make_user):
    """PM006: списания одного сотрудника за день по разным задачам в сумме > 24 ч -> 409."""
    pid = make_project()["project_id"]
    user_id = make_user()["user_id"]
    add_member(pid, user_id)
    t1 = _task_in_progress(client, make_task, pid, user_id)
    t2 = _task_in_progress(client, make_task, pid, user_id)
    today = sql("SELECT CURRENT_DATE AS d")[0]["d"].isoformat()
    first = client.post(
        "/api/worklogs", json={"task_id": t1["task_id"], "user_id": user_id, "work_date": today, "hours": 20}
    )
    assert first.status_code == 201, first.text
    resp = client.post(
        "/api/worklogs", json={"task_id": t2["task_id"], "user_id": user_id, "work_date": today, "hours": 5}
    )
    assert_error(resp, 409, "PM006")


def test_pm007_worklog_on_todo_task(client, sql, make_project, add_member, make_task, make_user):
    """PM007: списание часов на задачу в статусе todo -> 422."""
    pid = make_project()["project_id"]
    user_id = make_user()["user_id"]
    add_member(pid, user_id)
    task = make_task(pid, assignee_id=user_id)
    today = sql("SELECT CURRENT_DATE AS d")[0]["d"].isoformat()
    resp = client.post(
        "/api/worklogs", json={"task_id": task["task_id"], "user_id": user_id, "work_date": today, "hours": 2}
    )
    assert_error(resp, 422, "PM007")


# --------------------------------------------------------------------------- C. права роли pm_app


@pytest.mark.parametrize(
    "query",
    [
        pytest.param("INSERT INTO audit_log DEFAULT VALUES", id="insert-audit_log"),
        pytest.param("DELETE FROM audit_log", id="delete-audit_log"),
        pytest.param("UPDATE task_status_history SET new_status = 'done'", id="update-task_status_history"),
        pytest.param("DELETE FROM task_status_history", id="delete-task_status_history"),
        pytest.param("TRUNCATE tasks", id="truncate-tasks"),
        pytest.param("CREATE TABLE public.t_forbidden (id int)", id="create-table-public"),
        pytest.param("DROP TABLE tasks", id="drop-table-tasks"),
    ],
)
def test_pm_app_privileges(sql_error, query):
    """Роль pm_app не имеет прав на изменение аудита/истории и на DDL -> SQLSTATE 42501."""
    assert sql_error(query) == "42501"


# --------------------------------------------------------------------------- D. валидация входных данных


def test_extra_field_rejected(client):
    """Неизвестное поле в теле запроса -> 422 (Pydantic, extra=forbid)."""
    resp = client.post(
        "/api/users", json={"full_name": "X", "email": f"{unique('x-')}@test.local", "unknown": 1}
    )
    assert_error(resp, 422, None)


def test_empty_patch_task(client, make_project, make_task):
    """Пустое тело PATCH задачи -> 422 EMPTY_UPDATE."""
    task = make_task(make_project()["project_id"])
    assert_error(client.patch(f"/api/tasks/{task['task_id']}", json={}), 422, "EMPTY_UPDATE")


def test_empty_patch_project(client, make_project):
    """Пустое тело PATCH проекта -> 422 EMPTY_UPDATE."""
    pid = make_project()["project_id"]
    assert_error(client.patch(f"/api/projects/{pid}", json={}), 422, "EMPTY_UPDATE")


def test_invalid_sort(client):
    """Неизвестное sort_by -> 422 INVALID_SORT."""
    assert_error(client.get("/api/tasks", params={"sort_by": "bogus"}), 422, "INVALID_SORT")


@pytest.mark.parametrize("limit", [0, 101], ids=["limit-0", "limit-101"])
def test_limit_out_of_range(client, limit):
    """limit вне диапазона 1..100 -> 422 (валидация параметров запроса)."""
    assert_error(client.get("/api/tasks", params={"limit": limit}), 422, None)


def test_due_range_inverted(client):
    """due_from > due_to -> 422 INVALID_RANGE."""
    resp = client.get("/api/tasks", params={"due_from": "2026-12-31", "due_to": "2026-01-01"})
    assert_error(resp, 422, "INVALID_RANGE")


def test_transition_comment_without_author(client, make_project, make_task):
    """Комментарий при переходе без author_id -> 422 (валидация схемы)."""
    task = make_task(make_project()["project_id"])
    resp = client.post(f"/api/tasks/{task['task_id']}/transition", json={"status": "in_progress", "comment": "ок"})
    assert_error(resp, 422, None)


@pytest.mark.parametrize(
    "url",
    [
        pytest.param(f"/api/tasks/{MISSING_ID}", id="task"),
        pytest.param(f"/api/projects/{MISSING_ID}", id="project"),
        pytest.param(f"/api/users/{MISSING_ID}", id="user"),
        pytest.param(f"/api/customers/{MISSING_ID}", id="customer"),
        pytest.param(f"/api/sprints/{MISSING_ID}", id="sprint"),
    ],
)
def test_get_missing_id(client, url):
    """GET несуществующей записи -> 404 NOT_FOUND."""
    assert_error(client.get(url), 404, "NOT_FOUND")


@pytest.mark.parametrize("value", ["abc", "0"], ids=["abc", "zero"])
def test_invalid_user_id_header(client, value):
    """Некорректный X-User-Id в запросе на запись -> ошибка клиента 4xx, но не 500."""
    resp = client.post(
        "/api/users",
        json={"full_name": "Header", "email": f"{unique('h-')}@test.local"},
        headers={"X-User-Id": value},
    )
    assert 400 <= resp.status_code < 500, f"ожидался 4xx, получен {resp.status_code}: {resp.text}"
