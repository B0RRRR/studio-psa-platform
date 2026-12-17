"""Автотесты аналитических запросов, отчётов на контрольных данных, ставок, аудита и прав 017.

Сверяются ≥ 4 аналитических отчётов и расчётов на контрольном наборе данных (today = 2026-11-14)
с заранее известными эталонными значениями.
Тесты изолированы от создаваемых в других модулях тестовых проектов и проходят при SEED_DEMO=0 и SEED_DEMO=1.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from helpers import assert_error, db_today, unique

CONTROL_REPORT_DATE = "2026-11-14"


def test_golden_report1_project_risks(client):
    """Т8.4 (1): Отчёт 1 — риски срыва сроков на контрольных данных (2026-11-14)."""
    resp = client.get("/api/reports/risks", params={"today": CONTROL_REPORT_DATE})
    assert resp.status_code == 200, resp.text
    by_name = {row["project"]: row for row in resp.json()}

    mob = by_name["Мобильное приложение"]
    assert mob["status"] == "active"
    assert (mob["tasks"], mob["done"], mob["overdue"]) == (9, 2, 5)
    assert Decimal(mob["progress_pct"]) == Decimal("21")
    assert Decimal(mob["hours_left"]) == Decimal("82.0")
    assert mob["bottleneck"] == "Сидоров Пётр (36.0 ч)"
    assert mob["risk"] == "высокий"

    data = by_name["Аналитическая платформа"]
    assert (data["tasks"], data["done"], data["overdue"]) == (9, 4, 3)
    assert Decimal(data["progress_pct"]) == Decimal("43")
    assert Decimal(data["hours_left"]) == Decimal("94.0")
    assert data["bottleneck"] == "Павлов Игорь (66.0 ч)"
    assert data["risk"] == "высокий"

    shop = by_name["Интернет-магазин"]
    assert (shop["tasks"], shop["done"], shop["overdue"], shop["done_late"]) == (13, 8, 1, 3)
    assert Decimal(shop["progress_pct"]) == Decimal("51")
    assert Decimal(shop["hours_left"]) == Decimal("110.0")
    assert shop["bottleneck"] == "Николаев Дмитрий (40.0 ч)"
    assert shop["risk"] == "средний"

    bot = by_name["Чат-бот поддержки"]
    assert bot["tasks"] == 0
    assert bot["risk"] == "нет задач"


def test_golden_report2_contracts_plan_fact(client):
    """Т8.4 (2): Отчёт 2 — исполнение договоров (план/факт часов и прогноз) на контрольных данных."""
    resp = client.get("/api/reports/contracts-plan-fact", params={"today": CONTROL_REPORT_DATE})
    assert resp.status_code == 200, resp.text
    by_code = {row["code"]: row for row in resp.json()}

    shop = by_code["SHOP"]
    assert Decimal(shop["budget_hours"]) == Decimal("700.0")
    assert Decimal(shop["fact_hours"]) == Decimal("201.0")
    assert Decimal(shop["accuracy"]) == Decimal("1.16")
    assert Decimal(shop["forecast_hours"]) == Decimal("263.0")
    assert Decimal(shop["budget_pct"]) == Decimal("37.6")

    mob = by_code["MOB"]
    assert Decimal(mob["budget_hours"]) == Decimal("600.0")
    assert Decimal(mob["fact_hours"]) == Decimal("54.0")
    assert Decimal(mob["accuracy"]) == Decimal("1.05")
    assert Decimal(mob["forecast_hours"]) == Decimal("110.2")
    assert Decimal(mob["budget_pct"]) == Decimal("18.4")

    cor = by_code["COR"]
    assert Decimal(cor["budget_hours"]) == Decimal("160.0")
    assert Decimal(cor["fact_hours"]) == Decimal("52.5")
    assert Decimal(cor["accuracy"]) == Decimal("1.14")
    assert Decimal(cor["forecast_hours"]) == Decimal("52.5")
    assert Decimal(cor["budget_pct"]) == Decimal("32.8")
    assert cor["verdict"] == "закрыт"

    assert Decimal(by_code["CRM"]["fact_hours"]) == Decimal("0")
    assert Decimal(by_code["BOT"]["fact_hours"]) == Decimal("0")


def test_golden_report3_and_view_contract_pnl(client):
    """Т8.4 (3): Отчёт 3 и витрина v_contract_pnl — P&L, себестоимость и маржа договоров."""
    rep = client.get("/api/reports/contracts-pnl", params={"today": CONTROL_REPORT_DATE})
    assert rep.status_code == 200, rep.text
    by_code = {row["code"]: row for row in rep.json()}

    cor = by_code["COR"]
    assert Decimal(cor["contract_amount"]) == Decimal("450000.00")
    assert Decimal(cor["invoiced_amount"]) == Decimal("450000.00")
    assert Decimal(cor["paid_amount"]) == Decimal("450000.00")
    assert Decimal(cor["fact_hours"]) == Decimal("52.5")
    assert Decimal(cor["fact_cost"]) == Decimal("93300.00")
    assert Decimal(cor["forecast_cost"]) == Decimal("93300.00")
    assert Decimal(cor["gross_profit"]) == Decimal("356700.00")
    assert Decimal(cor["margin_pct"]) == Decimal("79.3")
    assert Decimal(cor["effective_rate"]) == Decimal("8571")
    assert cor["verdict"] == "прибыльный"

    shop = by_code["SHOP"]
    assert Decimal(shop["contract_amount"]) == Decimal("2100000.00")
    assert Decimal(shop["invoiced_amount"]) == Decimal("1400000.00")
    assert Decimal(shop["paid_amount"]) == Decimal("700000.00")
    assert Decimal(shop["fact_hours"]) == Decimal("201.0")
    assert Decimal(shop["fact_cost"]) == Decimal("462800.00")
    assert Decimal(shop["forecast_hours"]) == Decimal("263.0")
    assert Decimal(shop["forecast_cost"]) == Decimal("605593.93")
    assert Decimal(shop["gross_profit"]) == Decimal("1494406.07")
    assert Decimal(shop["margin_pct"]) == Decimal("71.2")
    assert Decimal(shop["effective_rate"]) == Decimal("7984")
    assert shop["verdict"] == "прибыльный"

    mob = by_code["MOB"]
    assert Decimal(mob["contract_amount"]) == Decimal("1800000.00")
    assert Decimal(mob["invoiced_amount"]) == Decimal("600000.00")
    assert Decimal(mob["paid_amount"]) == Decimal("600000.00")
    assert Decimal(mob["fact_hours"]) == Decimal("54.0")
    assert Decimal(mob["fact_cost"]) == Decimal("107300.00")
    assert Decimal(mob["forecast_hours"]) == Decimal("110.2")
    assert Decimal(mob["forecast_cost"]) == Decimal("218935.35")
    assert Decimal(mob["gross_profit"]) == Decimal("1581064.65")
    assert Decimal(mob["margin_pct"]) == Decimal("87.8")
    assert Decimal(mob["effective_rate"]) == Decimal("16337")
    assert mob["verdict"] == "прибыльный"

    assert by_code["CRM"]["verdict"] == "нет списаний"
    assert by_code["BOT"]["verdict"] == "нет списаний"

    # Сверка фильтрации живой витрины v_contract_pnl
    view_resp = client.get("/api/reports/contract-pnl-view", params={"code": "shop"})
    assert view_resp.status_code == 200, view_resp.text
    rows = view_resp.json()
    assert len(rows) == 1
    assert Decimal(rows[0]["receivable_amount"]) == Decimal("700000.00")
    assert Decimal(rows[0]["cashflow_profit"]) == Decimal("237200.00")


def test_golden_report4_billable_utilization(client, sql):
    """Т8.4 (4): Отчёт 4 — Billable Utilization (коммерческие vs R&D часы, аллокация, стоимость)."""
    resp = client.get("/api/reports/utilization", params={"today": CONTROL_REPORT_DATE})
    assert resp.status_code == 200, resp.text
    by_uid = {row["user_id"]: row for row in resp.json()}

    # Николаев (10): июль SHOP 56 ч * 2400 + сентябрь SHOP 48 ч * 2800 = 104 ч, 268 800 ₽
    u10 = by_uid[10]
    assert (u10["active_allocation_pct"], u10["free_capacity_pct"]) == (80, 20)
    assert (Decimal(u10["billable_hours"]), Decimal(u10["internal_hours"])) == (Decimal("104.0"), Decimal("0"))
    assert Decimal(u10["billable_pct"]) == Decimal("100.0")
    assert Decimal(u10["total_cost"]) == Decimal("268800.00")

    # Сидоров (3): COR 28.5 ч * 1800 + MOB/SHOP 34 ч * 2200 = 62.5 ч, 126 100 ₽
    u3 = by_uid[3]
    assert (u3["active_allocation_pct"], u3["free_capacity_pct"]) == (100, 0)
    assert Decimal(u3["billable_hours"]) == Decimal("62.5")
    assert Decimal(u3["total_cost"]) == Decimal("126100.00")

    # Лебедев (14): SHOP 12 ч (billable) + DATA 20 ч (internal R&D) = 32 ч, 37.5 % billable
    u14 = by_uid[14]
    assert (Decimal(u14["billable_hours"]), Decimal(u14["internal_hours"])) == (Decimal("12.0"), Decimal("20.0"))
    assert Decimal(u14["billable_pct"]) == Decimal("37.5")
    assert Decimal(u14["total_cost"]) == Decimal("64000.00")

    # Орлова (11): только внутренний R&D проект DATA — 16 ч, 0 % billable
    u11 = by_uid[11]
    assert (Decimal(u11["billable_hours"]), Decimal(u11["internal_hours"])) == (Decimal("0"), Decimal("16.0"))
    assert Decimal(u11["billable_pct"]) == Decimal("0.0")
    assert Decimal(u11["total_cost"]) == Decimal("32000.00")

    # На чистом контрольном наборе без демо-пользователей дополнительно сверяем оконную долю и ранг 1-го места
    has_demo = bool(sql("SELECT 1 FROM users WHERE user_id = 101"))
    if not has_demo:
        assert u10["studio_rank"] == 1


def test_historical_employee_rates_and_audit(client, actor_id, make_user):
    """Исторический расчёт employee_rate_on, создание ставок через API, EXCLUDE 23P01 и запись в audit-log."""
    r_spring = client.get("/api/users/3/rate", params={"on_date": "2026-03-10"})
    r_autumn = client.get("/api/users/3/rate", params={"on_date": "2026-09-15"})
    assert r_spring.status_code == 200 and Decimal(r_spring.json()["hourly_cost"]) == Decimal("1800.00")
    assert r_autumn.status_code == 200 and Decimal(r_autumn.json()["hourly_cost"]) == Decimal("2200.00")

    user = make_user()
    uid = user["user_id"]
    c1 = client.post(
        f"/api/users/{uid}/rates",
        json={"hourly_cost": "1900.00", "valid_from": "2026-01-01", "valid_to": "2026-06-30"},
    )
    assert c1.status_code == 201, c1.text
    rate_id = c1.json()["rate_id"]

    # Пересечение периода ставки -> 409 (23P01)
    overlap = client.post(
        f"/api/users/{uid}/rates",
        json={"hourly_cost": "2100.00", "valid_from": "2026-06-15", "valid_to": "2026-12-31"},
    )
    assert_error(overlap, 409, "23P01")

    # Последовательный период без пересечения -> 201
    c2 = client.post(f"/api/users/{uid}/rates", json={"hourly_cost": "2300.00", "valid_from": "2026-07-01"})
    assert c2.status_code == 201, c2.text
    assert len(client.get(f"/api/users/{uid}/rates").json()) == 2

    # Смена бессрочной ставки с автоматическим закрытием предыдущего периода (close_previous=True)
    c3 = client.post(
        f"/api/users/{uid}/rates",
        json={"hourly_cost": "2600.00", "valid_from": "2026-10-01", "close_previous": True},
    )
    assert c3.status_code == 201, c3.text
    all_rates = client.get(f"/api/users/{uid}/rates").json()
    assert len(all_rates) == 3
    assert all_rates[1]["valid_to"] == "2026-09-30"
    assert Decimal(client.get(f"/api/users/{uid}/rate", params={"on_date": "2026-09-30"}).json()["hourly_cost"]) == Decimal("2300.00")
    assert Decimal(client.get(f"/api/users/{uid}/rate", params={"on_date": "2026-10-01"}).json()["hourly_cost"]) == Decimal("2600.00")

    # Журнал аудита через API зафиксировал новую ставку с текущим X-User-Id
    audit_resp = client.get(
        "/api/audit-log", params={"table_name": "employee_rates", "row_key": str(rate_id), "operation": "INSERT"}
    )
    assert audit_resp.status_code == 200, audit_resp.text
    items = audit_resp.json()["items"]
    assert len(items) == 1
    assert items[0]["app_user_id"] == actor_id


def test_operational_analytics_endpoints(client):
    """Все 10 операционных запросов из db/queries/queries.sql доступны через /api/analytics/*."""
    endpoints = [
        ("/api/analytics/sprint-board", {"project": "MOB"}),
        ("/api/analytics/escalations", {"today": CONTROL_REPORT_DATE}),
        ("/api/analytics/overloaded-employees", {}),
        ("/api/analytics/employees-with-overdue", {"today": CONTROL_REPORT_DATE}),
        ("/api/analytics/projects-without-tester", {}),
        ("/api/analytics/idle-members", {}),
        ("/api/analytics/sprint-velocity", {"project": "MOB"}),
        ("/api/analytics/cycle-time", {}),
        ("/api/analytics/contributors-30d", {"today": CONTROL_REPORT_DATE}),
        ("/api/analytics/member-workload", {}),
    ]
    for path, params in endpoints:
        resp = client.get(path, params=params)
        assert resp.status_code == 200, f"{path} failed: {resp.text}"
        assert isinstance(resp.json(), list)

    # На контрольном проекте MOB в активном спринте лежат задачи MOB-2 (in_progress) и MOB-4 (review)
    board_keys = {row["task_key"] for row in client.get("/api/analytics/sprint-board", params={"project": "MOB"}).json()}
    assert {"MOB-2", "MOB-4"}.issubset(board_keys)


def test_financial_facts_privileges_and_worklog_correction(
    client, actor_id, sql_error, make_user, make_customer, make_project, add_member, make_task
):
    """Миграция 017: запрет удаления/подмены финансовых фактов (42501) и корректировка часов на активной задаче."""
    assert sql_error("DELETE FROM worklogs WHERE worklog_id = -1") == "42501"
    assert sql_error("DELETE FROM contract_milestones WHERE milestone_id = -1") == "42501"
    assert sql_error("UPDATE contract_milestones SET amount = 1 WHERE milestone_id = -1") == "42501"

    pid = make_project()["project_id"]
    dev = add_member(pid)
    task = make_task(pid, assignee_id=dev["user_id"])
    tid = task["task_id"]
    assert client.post(f"/api/tasks/{tid}/transition", json={"status": "in_progress"}).status_code == 200

    today_str = db_today().isoformat()
    created = client.post(
        "/api/worklogs",
        json={"task_id": tid, "user_id": dev["user_id"], "work_date": today_str, "hours": "3.0", "note": "черновик"},
    )
    assert created.status_code == 201, created.text
    wid = created.json()["worklog_id"]

    # Корректировка записи пока задача в работе — разрешена и фиксируется в audit_log
    patched = client.patch(f"/api/worklogs/{wid}", json={"hours": "4.5", "note": f"уточнено {unique()}"})
    assert patched.status_code == 200, patched.text
    assert Decimal(patched.json()["hours"]) == Decimal("4.5")

    wl_audit = client.get(
        "/api/audit-log", params={"table_name": "worklogs", "row_key": str(wid), "operation": "UPDATE"}
    )
    assert wl_audit.status_code == 200 and wl_audit.json()["total"] == 1
    entry = wl_audit.json()["items"][0]
    assert entry["app_user_id"] == actor_id
    assert Decimal(str(entry["old_data"]["hours"])) == Decimal("3.0")
    assert Decimal(str(entry["new_data"]["hours"])) == Decimal("4.5")

    # После завершения задачи корректировка часов задним числом отклоняется триггером (PM007)
    for st in ("review", "done"):
        assert client.post(f"/api/tasks/{tid}/transition", json={"status": st}).status_code == 200
    assert_error(client.patch(f"/api/worklogs/{wid}", json={"hours": "5.0"}), 422, "PM007")
