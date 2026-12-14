"""Дымовые тесты каркаса: доступность API, схема OpenAPI, фабрики и SQL-хелперы."""

from __future__ import annotations


def test_health(client):
    resp = client.get("/health")
    assert resp.status_code == 200, resp.text
    assert resp.json()["db_user"] == "pm_app"


def test_openapi_has_api_paths(client):
    paths = client.get("/openapi.json").json()["paths"]
    api_paths = [p for p in paths if p.startswith("/api/")]
    assert len(api_paths) >= 21, api_paths


def test_factories(make_project, add_member, make_task, make_sprint):
    project = make_project()
    member = add_member(project["project_id"])
    assert member["project_id"] == project["project_id"]
    task = make_task(project["project_id"])
    assert task["project_code"] == project["code"]
    sprint = make_sprint(project["project_id"])
    assert sprint["project_id"] == project["project_id"]


def test_sql_helper(sql):
    assert sql("SELECT 1 AS x") == [{"x": 1}]


def test_sql_error_helper(sql_error):
    assert sql_error("INSERT INTO audit_log DEFAULT VALUES") == "42501"
