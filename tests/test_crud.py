"""Автотесты CRUD, фильтров, сортировки и пагинации коллекций (Т8.2 курсового проекта).

Каждый тест создаёт собственные данные; для проверок фильтров, сортировки и пагинации
используется отдельный проект, поэтому итоговые значения total известны точно.
"""

from __future__ import annotations

from datetime import timedelta

from helpers import assert_error, db_today, project_code, unique


def _ids(body: dict) -> list[int]:
    """Возвращает task_id элементов ответа коллекции задач в порядке выдачи."""
    return [item["task_id"] for item in body["items"]]


def _filter_project(make_project, add_member, make_task) -> dict:
    """Создаёт проект с шестью задачами для проверки фильтров, сортировки и пагинации.

    Задачи создаются в порядке task_id возрастания. Возвращает словарь:
    project (ProjectOut), member (MemberOut), tasks (список TaskCard в порядке создания),
    titles (названия задач в том же порядке), today (дата для сроков).
    """
    project = make_project()
    pid = project["project_id"]
    member = add_member(pid)
    uid = member["user_id"]
    today = db_today()
    tok = unique("ft")
    # (буква для названия, приоритет, срок, назначена ли исполнителю)
    specs = [
        ("f", 1, today - timedelta(days=10), True),  # просрочена, назначена
        ("b", 2, today + timedelta(days=10), True),  # в будущем, назначена
        ("d", 3, None, False),  # без срока, без исполнителя
        ("a", 4, today - timedelta(days=1), False),  # просрочена, без исполнителя
        ("e", 5, today + timedelta(days=5), False),  # в будущем, без исполнителя
        ("c", 2, None, True),  # без срока, назначена
    ]
    tasks: list[dict] = []
    titles: list[str] = []
    for letter, priority, due, assigned in specs:
        title = f"Ord{letter}{tok}"
        payload: dict = {"title": title, "priority": priority}
        if due is not None:
            payload["due_date"] = due.isoformat()
        if assigned:
            payload["assignee_id"] = uid
        tasks.append(make_task(pid, **payload))
        titles.append(title)
    return {"project": project, "member": member, "tasks": tasks, "titles": titles, "today": today}


# ---------------------------------------------------------------------------
# 1. Жизненный цикл сущностей: создание, чтение, изменение, поиск, удаление
# ---------------------------------------------------------------------------


def test_user_lifecycle(client):
    """Пользователь: создание (201), чтение, PATCH, поиск по q (total == 1), удаление и 404 после удаления."""
    tok = unique("usr")
    resp = client.post("/api/users", json={"full_name": f"Lifecycle {tok}", "email": f"{tok}@test.local"})
    assert resp.status_code == 201, resp.text
    created = resp.json()
    uid = created["user_id"]
    assert created["full_name"] == f"Lifecycle {tok}"
    assert created["email"] == f"{tok}@test.local"

    got = client.get(f"/api/users/{uid}")
    assert got.status_code == 200, got.text
    assert got.json()["user_id"] == uid

    new_name = f"Lifecycle {tok} renamed"
    patched = client.patch(f"/api/users/{uid}", json={"full_name": new_name})
    assert patched.status_code == 200, patched.text
    assert patched.json()["full_name"] == new_name

    listed = client.get("/api/users", params={"q": tok})
    assert listed.status_code == 200, listed.text
    assert listed.json()["total"] == 1
    assert [item["user_id"] for item in listed.json()["items"]] == [uid]

    deleted = client.delete(f"/api/users/{uid}")
    assert deleted.status_code == 204, deleted.text
    assert_error(client.get(f"/api/users/{uid}"), 404, "NOT_FOUND")


def test_customer_lifecycle(client):
    """Заказчик: создание (201), чтение, PATCH, поиск по q (total == 1), удаление и 404 после удаления."""
    tok = unique("cust")
    payload = {"name": f"Customer {tok}", "contact_name": f"Contact {tok}", "email": f"{tok}@test.local"}
    resp = client.post("/api/customers", json=payload)
    assert resp.status_code == 201, resp.text
    created = resp.json()
    cid = created["customer_id"]
    assert created["name"] == payload["name"]
    assert created["contact_name"] == payload["contact_name"]
    assert created["email"] == payload["email"]

    got = client.get(f"/api/customers/{cid}")
    assert got.status_code == 200, got.text
    assert got.json()["customer_id"] == cid

    new_contact = f"Contact {tok} updated"
    patched = client.patch(f"/api/customers/{cid}", json={"contact_name": new_contact})
    assert patched.status_code == 200, patched.text
    assert patched.json()["contact_name"] == new_contact

    listed = client.get("/api/customers", params={"q": tok})
    assert listed.status_code == 200, listed.text
    assert listed.json()["total"] == 1
    assert [item["customer_id"] for item in listed.json()["items"]] == [cid]

    deleted = client.delete(f"/api/customers/{cid}")
    assert deleted.status_code == 204, deleted.text
    assert_error(client.get(f"/api/customers/{cid}"), 404, "NOT_FOUND")


def test_project_lifecycle(client, make_user):
    """Проект: создание (201), владелец в участниках с ролью manager, PATCH, поиск по q, удаление."""
    tok = unique("prj")
    owner_id = make_user()["user_id"]
    payload = {
        "name": f"Project {tok}",
        "code": project_code(),
        "owner_id": owner_id,
        "start_date": db_today().isoformat(),
    }
    resp = client.post("/api/projects", json=payload)
    assert resp.status_code == 201, resp.text
    created = resp.json()
    pid = created["project_id"]
    assert created["name"] == payload["name"]
    assert created["code"] == payload["code"]
    assert created["owner_id"] == owner_id

    members = client.get(f"/api/projects/{pid}/members")
    assert members.status_code == 200, members.text
    owner_rows = [m for m in members.json() if m["user_id"] == owner_id]
    assert len(owner_rows) == 1, members.text
    assert owner_rows[0]["role"] == "manager"

    got = client.get(f"/api/projects/{pid}")
    assert got.status_code == 200, got.text
    assert got.json()["project_id"] == pid

    patched = client.patch(f"/api/projects/{pid}", json={"description": f"Описание {tok}"})
    assert patched.status_code == 200, patched.text
    assert patched.json()["description"] == f"Описание {tok}"

    listed = client.get("/api/projects", params={"q": tok})
    assert listed.status_code == 200, listed.text
    assert listed.json()["total"] == 1
    assert [item["project_id"] for item in listed.json()["items"]] == [pid]

    deleted = client.delete(f"/api/projects/{pid}")
    assert deleted.status_code == 204, deleted.text
    assert_error(client.get(f"/api/projects/{pid}"), 404, "NOT_FOUND")


def test_project_member_lifecycle(client, make_project, make_user, add_member):
    """Участник проекта: добавление (201), PATCH аллокации, удаление (204) и повторное удаление (404)."""
    project = make_project()
    pid = project["project_id"]
    uid = make_user()["user_id"]

    added = add_member(pid, user_id=uid, role="tester", allocation_pct=20)
    assert added["user_id"] == uid
    assert added["role"] == "tester"
    assert added["allocation_pct"] == 20

    patched = client.patch(f"/api/projects/{pid}/members/{uid}", json={"allocation_pct": 60})
    assert patched.status_code == 200, patched.text
    assert patched.json()["allocation_pct"] == 60

    deleted = client.delete(f"/api/projects/{pid}/members/{uid}")
    assert deleted.status_code == 204, deleted.text
    members = client.get(f"/api/projects/{pid}/members").json()
    assert uid not in [m["user_id"] for m in members]
    assert_error(client.delete(f"/api/projects/{pid}/members/{uid}"), 404, "NOT_FOUND")


def test_task_lifecycle(client, make_project, make_task):
    """Задача: создание, карточка (task_key и статус todo), PATCH приоритета и срока, поиск, удаление."""
    project = make_project()
    pid = project["project_id"]
    tok = unique("tl")
    created = make_task(pid, title=f"Task {tok}")
    tid = created["task_id"]

    got = client.get(f"/api/tasks/{tid}")
    assert got.status_code == 200, got.text
    card = got.json()
    assert card["task_key"] == f"{project['code']}-{tid}"
    assert card["status"] == "todo"
    assert card["title"] == f"Task {tok}"

    due = (db_today() + timedelta(days=7)).isoformat()
    patched = client.patch(f"/api/tasks/{tid}", json={"priority": 1, "due_date": due})
    assert patched.status_code == 200, patched.text
    assert patched.json()["priority"] == 1
    assert patched.json()["due_date"] == due

    listed = client.get("/api/tasks", params={"project_id": pid, "q": tok})
    assert listed.status_code == 200, listed.text
    assert listed.json()["total"] == 1
    assert _ids(listed.json()) == [tid]

    deleted = client.delete(f"/api/tasks/{tid}")
    assert deleted.status_code == 204, deleted.text
    assert_error(client.get(f"/api/tasks/{tid}"), 404, "NOT_FOUND")


def test_comment_lifecycle(client, make_project, make_task, actor_id):
    """Комментарий: создание (201), PATCH текста, список задачи (total == 1), удаление и пустой список."""
    project = make_project()
    tid = make_task(project["project_id"])["task_id"]
    tok = unique("cm")

    resp = client.post(f"/api/tasks/{tid}/comments", json={"author_id": actor_id, "body": f"Комментарий {tok}"})
    assert resp.status_code == 201, resp.text
    created = resp.json()
    cid = created["comment_id"]
    assert created["task_id"] == tid
    assert created["author_id"] == actor_id
    assert created["body"] == f"Комментарий {tok}"

    new_body = f"Комментарий {tok} изменён"
    patched = client.patch(f"/api/comments/{cid}", json={"body": new_body})
    assert patched.status_code == 200, patched.text
    assert patched.json()["body"] == new_body

    listed = client.get(f"/api/tasks/{tid}/comments")
    assert listed.status_code == 200, listed.text
    assert listed.json()["total"] == 1
    assert [item["comment_id"] for item in listed.json()["items"]] == [cid]
    assert listed.json()["items"][0]["body"] == new_body

    deleted = client.delete(f"/api/comments/{cid}")
    assert deleted.status_code == 204, deleted.text
    after = client.get(f"/api/tasks/{tid}/comments").json()
    assert after["total"] == 0
    assert after["items"] == []


# ---------------------------------------------------------------------------
# 2. Фильтры GET /api/tasks на одном свежем проекте
# ---------------------------------------------------------------------------


def test_task_filter_priority_max(client, make_project, add_member, make_task):
    """Фильтр priority_max=2 возвращает только задачи с приоритетом не выше 2."""
    data = _filter_project(make_project, add_member, make_task)
    pid = data["project"]["project_id"]
    resp = client.get("/api/tasks", params={"project_id": pid, "priority_max": 2})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["total"] == 3
    assert all(item["priority"] <= 2 for item in body["items"])
    assert sorted(_ids(body)) == sorted(t["task_id"] for t in data["tasks"][:2] + [data["tasks"][5]])


def test_task_filter_assignee(client, make_project, add_member, make_task):
    """Фильтр assignee_id возвращает только задачи указанного исполнителя."""
    data = _filter_project(make_project, add_member, make_task)
    pid = data["project"]["project_id"]
    uid = data["member"]["user_id"]
    resp = client.get("/api/tasks", params={"project_id": pid, "assignee_id": uid})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["total"] == 3
    assert all(item["assignee_id"] == uid for item in body["items"])


def test_task_filter_unassigned(client, make_project, add_member, make_task):
    """Фильтр unassigned=true и unassigned=false разбивают задачи на два непересекающихся набора по 3."""
    data = _filter_project(make_project, add_member, make_task)
    pid = data["project"]["project_id"]
    no_one = client.get("/api/tasks", params={"project_id": pid, "unassigned": "true"})
    assert no_one.status_code == 200, no_one.text
    assert no_one.json()["total"] == 3
    assert all(item["assignee_id"] is None for item in no_one.json()["items"])

    assigned = client.get("/api/tasks", params={"project_id": pid, "unassigned": "false"})
    assert assigned.status_code == 200, assigned.text
    assert assigned.json()["total"] == 3
    assert all(item["assignee_id"] is not None for item in assigned.json()["items"])
    assert set(_ids(no_one.json())).isdisjoint(_ids(assigned.json()))


def test_task_filter_overdue(client, make_project, add_member, make_task):
    """Фильтр overdue=true возвращает только незавершённые задачи со сроком в прошлом."""
    data = _filter_project(make_project, add_member, make_task)
    pid = data["project"]["project_id"]
    resp = client.get("/api/tasks", params={"project_id": pid, "overdue": "true"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["total"] == 2
    assert sorted(_ids(body)) == sorted([data["tasks"][0]["task_id"], data["tasks"][3]["task_id"]])
    assert all(item["overdue"] is True and item["status"] != "done" for item in body["items"])


def test_task_filter_due_range_inclusive(client, make_project, add_member, make_task):
    """Фильтры due_from и due_to включают границы диапазона."""
    data = _filter_project(make_project, add_member, make_task)
    pid = data["project"]["project_id"]
    today = data["today"]
    future10 = (today + timedelta(days=10)).isoformat()
    past10 = (today - timedelta(days=10)).isoformat()
    past1 = (today - timedelta(days=1)).isoformat()

    exact = client.get("/api/tasks", params={"project_id": pid, "due_from": future10, "due_to": future10})
    assert exact.status_code == 200, exact.text
    assert exact.json()["total"] == 1
    assert _ids(exact.json()) == [data["tasks"][1]["task_id"]]

    past_range = client.get("/api/tasks", params={"project_id": pid, "due_from": past10, "due_to": past1})
    assert past_range.status_code == 200, past_range.text
    assert past_range.json()["total"] == 2
    assert sorted(_ids(past_range.json())) == sorted([data["tasks"][0]["task_id"], data["tasks"][3]["task_id"]])


def test_task_filter_title_query(client, make_project, add_member, make_task):
    """Фильтр q находит задачу по подстроке названия (total == 1)."""
    data = _filter_project(make_project, add_member, make_task)
    pid = data["project"]["project_id"]
    title = data["titles"][2]
    resp = client.get("/api/tasks", params={"project_id": pid, "q": title})
    assert resp.status_code == 200, resp.text
    assert resp.json()["total"] == 1
    assert _ids(resp.json()) == [data["tasks"][2]["task_id"]]


def test_task_filter_status(client, make_project, add_member, make_task):
    """Фильтр status: все шесть задач в статусе todo, в статусе done нет ни одной."""
    data = _filter_project(make_project, add_member, make_task)
    pid = data["project"]["project_id"]
    todo = client.get("/api/tasks", params={"project_id": pid, "status": "todo"})
    assert todo.status_code == 200, todo.text
    assert todo.json()["total"] == 6

    done = client.get("/api/tasks", params={"project_id": pid, "status": "done"})
    assert done.status_code == 200, done.text
    assert done.json()["total"] == 0
    assert done.json()["items"] == []


def test_task_filters_combined(client, make_project, add_member, make_task):
    """Комбинация фильтров priority_max=2 и overdue=true объединяется через AND (одна задача)."""
    data = _filter_project(make_project, add_member, make_task)
    pid = data["project"]["project_id"]
    resp = client.get("/api/tasks", params={"project_id": pid, "priority_max": 2, "overdue": "true"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["total"] == 1
    assert _ids(resp.json()) == [data["tasks"][0]["task_id"]]


# ---------------------------------------------------------------------------
# 3. Сортировка
# ---------------------------------------------------------------------------


def test_task_sort_priority_asc(client, make_project, add_member, make_task):
    """sort_by=priority&sort_dir=asc: приоритеты не убывают."""
    data = _filter_project(make_project, add_member, make_task)
    pid = data["project"]["project_id"]
    resp = client.get("/api/tasks", params={"project_id": pid, "sort_by": "priority", "sort_dir": "asc"})
    assert resp.status_code == 200, resp.text
    priorities = [item["priority"] for item in resp.json()["items"]]
    assert len(priorities) == 6
    assert priorities == sorted(priorities)


def test_task_sort_priority_desc(client, make_project, add_member, make_task):
    """sort_by=priority&sort_dir=desc: приоритеты не возрастают."""
    data = _filter_project(make_project, add_member, make_task)
    pid = data["project"]["project_id"]
    resp = client.get("/api/tasks", params={"project_id": pid, "sort_by": "priority", "sort_dir": "desc"})
    assert resp.status_code == 200, resp.text
    priorities = [item["priority"] for item in resp.json()["items"]]
    assert len(priorities) == 6
    assert priorities == sorted(priorities, reverse=True)


def test_task_sort_title(client, make_project, add_member, make_task):
    """sort_by=title: названия выдаются в алфавитном порядке (буквы a..f в названиях)."""
    data = _filter_project(make_project, add_member, make_task)
    pid = data["project"]["project_id"]
    resp = client.get("/api/tasks", params={"project_id": pid, "sort_by": "title"})
    assert resp.status_code == 200, resp.text
    titles = [item["title"] for item in resp.json()["items"]]
    assert titles == sorted(data["titles"])


def test_task_default_order_is_task_id(client, make_project, add_member, make_task):
    """Без sort_by задачи выдаются по возрастанию task_id, в порядке создания."""
    data = _filter_project(make_project, add_member, make_task)
    pid = data["project"]["project_id"]
    resp = client.get("/api/tasks", params={"project_id": pid})
    assert resp.status_code == 200, resp.text
    assert _ids(resp.json()) == [t["task_id"] for t in data["tasks"]]


# ---------------------------------------------------------------------------
# 4. Пагинация
# ---------------------------------------------------------------------------


def test_task_pagination(client, make_project, add_member, make_task):
    """Страницы limit=4 по 4 и 2 элемента: total == 6, без дублей, объединение покрывает все задачи."""
    data = _filter_project(make_project, add_member, make_task)
    pid = data["project"]["project_id"]
    all_ids = [t["task_id"] for t in data["tasks"]]

    first = client.get("/api/tasks", params={"project_id": pid, "limit": 4, "offset": 0})
    assert first.status_code == 200, first.text
    second = client.get("/api/tasks", params={"project_id": pid, "limit": 4, "offset": 4})
    assert second.status_code == 200, second.text

    first_body, second_body = first.json(), second.json()
    assert len(first_body["items"]) == 4
    assert len(second_body["items"]) == 2
    assert first_body["total"] == 6
    assert second_body["total"] == 6

    combined = _ids(first_body) + _ids(second_body)
    assert len(combined) == len(set(combined)) == 6
    assert sorted(combined) == sorted(all_ids)


def test_task_pagination_offset_beyond_total(client, make_project, add_member, make_task):
    """Смещение за пределами выборки: items пуст, total сохраняется."""
    data = _filter_project(make_project, add_member, make_task)
    pid = data["project"]["project_id"]
    resp = client.get("/api/tasks", params={"project_id": pid, "limit": 4, "offset": 10})
    assert resp.status_code == 200, resp.text
    assert resp.json()["items"] == []
    assert resp.json()["total"] == 6


def test_user_pagination(client, make_user):
    """Пагинация /api/users по q с общим префиксом трёх пользователей: страницы limit=2 дают 2 и 1 запись."""
    tok = unique("pgu")
    created_ids = [
        make_user(full_name=f"Pager {tok} {i}", email=f"{tok}-{i}@test.local")["user_id"] for i in range(3)
    ]

    first = client.get("/api/users", params={"q": tok, "limit": 2, "offset": 0})
    assert first.status_code == 200, first.text
    second = client.get("/api/users", params={"q": tok, "limit": 2, "offset": 2})
    assert second.status_code == 200, second.text

    first_body, second_body = first.json(), second.json()
    assert len(first_body["items"]) == 2
    assert len(second_body["items"]) == 1
    assert first_body["total"] == 3
    assert second_body["total"] == 3

    combined = [item["user_id"] for item in first_body["items"] + second_body["items"]]
    assert len(combined) == len(set(combined)) == 3
    assert sorted(combined) == sorted(created_ids)

    beyond = client.get("/api/users", params={"q": tok, "limit": 2, "offset": 10})
    assert beyond.status_code == 200, beyond.text
    assert beyond.json()["items"] == []
    assert beyond.json()["total"] == 3
