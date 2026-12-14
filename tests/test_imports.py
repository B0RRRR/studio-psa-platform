"""Автотесты пакетного импорта задач из CSV (POST /api/imports/tasks, GET /api/imports/{batch_id})."""

from __future__ import annotations

from decimal import Decimal

from helpers import assert_error, unique

CSV_HEADER = "project_code,title,description,priority,estimate_hours,due_date,assignee_email\n"


def test_csv_import_valid_and_rejected_rows(client, make_project, add_member, make_user, make_task):
    """Пакетный импорт загружает корректные строки и фиксирует точные причины отказа по остальным."""
    active_proj = make_project()
    code = active_proj["code"]
    pid = active_proj["project_id"]

    closed_proj = make_project()
    closed_code = closed_proj["code"]
    assert client.patch(f"/api/projects/{closed_proj['project_id']}", json={"status": "completed"}).status_code == 200

    dev_user = make_user()
    add_member(pid, dev_user["user_id"], role="developer", allocation_pct=30)
    outsider = make_user()

    existing_title = f"Уже есть {unique()}"
    make_task(pid, title=existing_title)

    csv_text = (
        CSV_HEADER
        # 2: корректная со всеми полями
        + f"{code},Импорт задача 1,описание,2,12,2026-12-20,{dev_user['email']}\n"
        # 3: корректная с десятичной запятой и кодом в нижнем регистре
        + f'{code.lower()},Импорт задача 2,,"3","6,5",,\n'
        # 4: неизвестный код проекта
        + "ZZZ99,Чужая задача,,3,4,,\n"
        # 5: завершённый проект
        + f"{closed_code},Задача в закрытый проект,,3,4,,\n"
        # 6: пустое название
        + f"{code},,без названия,3,4,,\n"
        # 7: приоритет вне 1..5
        + f"{code},Неверный приоритет,,9,4,,\n"
        # 8: невозможная календарная дата
        + f"{code},Неверная дата,,3,4,2026-02-30,\n"
        # 9: исполнитель не в команде проекта
        + f"{code},Чужой исполнитель,,2,8,,{outsider['email']}\n"
        # 10: дубликат уже существующей задачи в БД
        + f"{code},{existing_title},,3,4,,\n"
        # 11: повтор названия внутри самого CSV (строка 2)
        + f"{code},Импорт задача 1,дубль внутри файла,3,5,,\n"
    )

    resp = client.post(
        "/api/imports/tasks",
        files={"file": ("backlog.csv", csv_text.encode("utf-8-sig"), "text/csv")},
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["status"] == "done"
    assert (body["loaded"], body["rejected"]) == (2, 8)
    assert len(body["rows"]) == 10

    by_line = {r["line_no"]: r for r in body["rows"]}
    assert by_line[2]["error"] is None and by_line[2]["task_id"] is not None
    assert by_line[3]["error"] is None and by_line[3]["task_id"] is not None
    assert "неизвестный код проекта" in by_line[4]["error"]
    assert "завершён или отменён" in by_line[5]["error"]
    assert "пустое" in by_line[6]["error"]
    assert "приоритет" in by_line[7]["error"]
    assert "не является датой" in by_line[8]["error"]
    assert "не участвует в проекте" in by_line[9]["error"]
    assert "уже есть в проекте" in by_line[10]["error"]
    assert "повторяется в файле (строка 2)" in by_line[11]["error"]

    # Проверим созданную задачу с запятой "6,5" через GET /api/tasks/{id}
    t2 = client.get(f"/api/tasks/{by_line[3]['task_id']}").json()
    assert Decimal(t2["estimate_hours"]) == Decimal("6.5")

    # Чтение пакета с фильтром only_errors=true возвращает только 8 отклонённых строк
    err_only = client.get(f"/api/imports/{body['batch_id']}", params={"only_errors": True})
    assert err_only.status_code == 200
    assert len(err_only.json()["rows"]) == 8


def test_csv_import_rejects_bad_header_or_column_count(client):
    """Некорректный заголовок или сломанное число колонок -> 422 INVALID_CSV."""
    bad_header = client.post(
        "/api/imports/tasks",
        files={"file": ("bad.csv", b"wrong,header\n1,2\n", "text/csv")},
    )
    assert_error(bad_header, 422, "INVALID_CSV")

    bad_cols = client.post(
        "/api/imports/tasks",
        files={"file": ("cols.csv", (CSV_HEADER + "MOB,OnlyTwoCols\n").encode("utf-8"), "text/csv")},
    )
    assert_error(bad_cols, 422, "INVALID_CSV")
