"""Эндпоинты 10 операционных и аналитических запросов (db/queries/queries.sql)."""

from __future__ import annotations

from datetime import date
from typing import Any

import psycopg
from fastapi import APIRouter, Depends, Query

from app.db import get_tx
from app.listing import COMMON_ERROR_RESPONSES
from app.schemas.analytics import (
    Contributor30dRow,
    CycleTimeRow,
    EmployeeWithOverdueRow,
    EscalationRow,
    IdleMemberRow,
    MemberWorkloadRow,
    OverloadedEmployeeRow,
    ProjectWithoutTesterRow,
    SprintBoardRow,
    SprintVelocityRow,
)

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get(
    "/sprint-board",
    response_model=list[SprintBoardRow],
    summary="Запрос 1: доска текущего активного спринта проекта",
    responses=COMMON_ERROR_RESPONSES,
)
def sprint_board(
    project: str = Query("MOB", min_length=2, max_length=5, description="Код проекта"),
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> list[dict[str, Any]]:
    return conn.execute(
        """
        SELECT p.code || '-' || t.task_id                   AS task_key,
               t.title,
               t.status,
               t.priority,
               t.estimate_hours,
               COALESCE(u.full_name, '— не назначена —')    AS assignee,
               m.role                                       AS assignee_role,
               count(c.comment_id)                          AS comments,
               max(c.created_at)::date                      AS last_comment
        FROM sprints s
        JOIN projects p             ON p.project_id = s.project_id
        JOIN tasks t                ON t.sprint_id = s.sprint_id
        LEFT JOIN users u           ON u.user_id = t.assignee_id
        LEFT JOIN project_members m ON m.project_id = t.project_id AND m.user_id = t.assignee_id
        LEFT JOIN comments c        ON c.task_id = t.task_id
        WHERE p.code = upper(%(project)s) AND s.status = 'active'
        GROUP BY p.code, t.task_id, u.full_name, m.role
        ORDER BY array_position(ARRAY['todo', 'in_progress', 'review', 'done'], t.status::text), t.priority
        """,
        {"project": project},
    ).fetchall()


@router.get(
    "/escalations",
    response_model=list[EscalationRow],
    summary="Запрос 2: задачи высокого приоритета для эскалации руководителю",
    responses=COMMON_ERROR_RESPONSES,
)
def escalations(
    today: date | None = Query(None, description="Опорная дата (по умолчанию CURRENT_DATE в БД)"),
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> list[dict[str, Any]]:
    return conn.execute(
        """
        WITH pr AS (SELECT COALESCE(%(today)s::date, CURRENT_DATE) AS d)
        SELECT p.code || '-' || t.task_id                AS task_key,
               t.title,
               t.priority,
               t.status,
               t.due_date,
               t.due_date - pr.d                         AS days_left,
               mgr.full_name                             AS manager,
               COALESCE(a.full_name, '— не назначена —') AS assignee
        FROM tasks t
        CROSS JOIN pr
        JOIN projects p         ON p.project_id = t.project_id
        JOIN project_members pm ON pm.project_id = p.project_id AND pm.role = 'manager'
        JOIN users mgr          ON mgr.user_id = pm.user_id
        LEFT JOIN users a       ON a.user_id = t.assignee_id
        WHERE p.status = 'active'
          AND t.status <> 'done'
          AND t.priority <= 2
          AND t.due_date <= pr.d + 7
        ORDER BY days_left, t.priority
        """,
        {"today": today},
    ).fetchall()


@router.get(
    "/overloaded-employees",
    response_model=list[OverloadedEmployeeRow],
    summary="Запрос 3: перегруженные сотрудники (> 40 ч открытых задач)",
    responses=COMMON_ERROR_RESPONSES,
)
def overloaded_employees(conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx)) -> list[dict[str, Any]]:
    return conn.execute(
        """
        SELECT u.full_name                        AS employee,
               count(*)                           AS open_tasks,
               count(DISTINCT t.project_id)       AS projects,
               sum(t.estimate_hours)              AS open_hours,
               count(*) - count(t.estimate_hours) AS not_estimated,
               min(t.due_date)                    AS nearest_due
        FROM tasks t
        JOIN users u    ON u.user_id = t.assignee_id
        JOIN projects p ON p.project_id = t.project_id
        WHERE t.status <> 'done'
          AND p.status IN ('planned', 'active')
        GROUP BY u.user_id
        HAVING sum(t.estimate_hours) > 40
        ORDER BY open_hours DESC
        """
    ).fetchall()


@router.get(
    "/employees-with-overdue",
    response_model=list[EmployeeWithOverdueRow],
    summary="Запрос 4: сотрудники с просроченными задачами (EXISTS)",
    responses=COMMON_ERROR_RESPONSES,
)
def employees_with_overdue(
    today: date | None = Query(None, description="Опорная дата (по умолчанию CURRENT_DATE в БД)"),
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> list[dict[str, Any]]:
    return conn.execute(
        """
        SELECT u.full_name, u.email
        FROM users u
        WHERE EXISTS (
            SELECT 1
            FROM tasks t
            JOIN projects p ON p.project_id = t.project_id
            WHERE t.assignee_id = u.user_id
              AND p.status = 'active'
              AND t.status <> 'done'
              AND t.due_date < COALESCE(%(today)s::date, CURRENT_DATE)
        )
        ORDER BY u.full_name
        """,
        {"today": today},
    ).fetchall()


@router.get(
    "/projects-without-tester",
    response_model=list[ProjectWithoutTesterRow],
    summary="Запрос 5: действующие проекты без тестировщика (NOT EXISTS)",
    responses=COMMON_ERROR_RESPONSES,
)
def projects_without_tester(conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx)) -> list[dict[str, Any]]:
    return conn.execute(
        """
        SELECT p.code,
               p.name,
               p.status,
               (SELECT count(*) FROM tasks t WHERE t.project_id = p.project_id AND t.status = 'review') AS waiting_review
        FROM projects p
        WHERE p.status IN ('planned', 'active')
          AND NOT EXISTS (
              SELECT 1 FROM project_members pm WHERE pm.project_id = p.project_id AND pm.role = 'tester'
          )
        ORDER BY p.start_date
        """
    ).fetchall()


@router.get(
    "/idle-members",
    response_model=list[IdleMemberRow],
    summary="Запрос 6: участники действующих проектов без назначенных задач",
    responses=COMMON_ERROR_RESPONSES,
)
def idle_members(conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx)) -> list[dict[str, Any]]:
    return conn.execute(
        """
        SELECT p.code, u.full_name AS member, pm.role, pm.joined_at
        FROM project_members pm
        JOIN projects p   ON p.project_id = pm.project_id
        JOIN users u      ON u.user_id = pm.user_id
        LEFT JOIN tasks t ON t.project_id = pm.project_id AND t.assignee_id = pm.user_id
        WHERE p.status IN ('planned', 'active')
          AND pm.role <> 'manager'
          AND t.task_id IS NULL
        ORDER BY p.code, pm.role, u.full_name
        """
    ).fetchall()


@router.get(
    "/sprint-velocity",
    response_model=list[SprintVelocityRow],
    summary="Запрос 7: скорость команды по закрытым спринтам проекта (LAG, AVG OVER, RANK)",
    responses=COMMON_ERROR_RESPONSES,
)
def sprint_velocity(
    project: str = Query("TRACK", min_length=2, max_length=5, description="Код проекта"),
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> list[dict[str, Any]]:
    return conn.execute(
        """
        WITH v AS (
            SELECT s.project_id, s.number, s.end_date, s.capacity_hours,
                   COALESCE(sum(t.estimate_hours) FILTER (WHERE t.status = 'done'), 0) AS done_hours
            FROM sprints s
            JOIN projects p   ON p.project_id = s.project_id
            LEFT JOIN tasks t ON t.sprint_id = s.sprint_id
            WHERE s.status = 'closed' AND p.code = upper(%(project)s)
            GROUP BY s.sprint_id
        )
        SELECT number,
               end_date,
               capacity_hours,
               done_hours,
               round(100 * done_hours / capacity_hours)                                    AS focus_pct,
               done_hours - LAG(done_hours) OVER w                                         AS delta,
               round(avg(done_hours) OVER (w ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 1) AS avg_3,
               RANK() OVER (PARTITION BY project_id ORDER BY done_hours DESC)              AS rank_in_project
        FROM v
        WINDOW w AS (PARTITION BY project_id ORDER BY number)
        ORDER BY number
        """,
        {"project": project},
    ).fetchall()


@router.get(
    "/cycle-time",
    response_model=list[CycleTimeRow],
    summary="Запрос 8: время цикла и возвраты на доработку по проектам (медиана и p85)",
    responses=COMMON_ERROR_RESPONSES,
)
def cycle_time(conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx)) -> list[dict[str, Any]]:
    return conn.execute(
        """
        WITH starts AS (
            SELECT task_id, min(changed_at) AS started
            FROM task_status_history
            WHERE new_status = 'in_progress'
            GROUP BY task_id
        ), returns AS (
            SELECT task_id, count(*) AS returns
            FROM task_status_history
            WHERE old_status = 'review' AND new_status = 'in_progress'
            GROUP BY task_id
        ), cycle AS (
            SELECT t.project_id,
                   EXTRACT(epoch FROM t.completed_at - s.started) / 86400 AS days,
                   COALESCE(r.returns, 0)                                 AS returns
            FROM tasks t
            JOIN starts s       ON s.task_id = t.task_id
            LEFT JOIN returns r ON r.task_id = t.task_id
            WHERE t.status = 'done'
        )
        SELECT p.code,
               count(*)                                                                AS done_tasks,
               round(percentile_cont(0.5)  WITHIN GROUP (ORDER BY c.days)::numeric, 1) AS median_days,
               round(percentile_cont(0.85) WITHIN GROUP (ORDER BY c.days)::numeric, 1) AS p85_days,
               round(100.0 * count(*) FILTER (WHERE c.returns > 0) / count(*), 1)      AS returned_pct
        FROM cycle c
        JOIN projects p ON p.project_id = c.project_id
        GROUP BY p.code
        HAVING count(*) >= 10
        ORDER BY p85_days DESC
        """
    ).fetchall()


@router.get(
    "/contributors-30d",
    response_model=list[Contributor30dRow],
    summary="Запрос 9: вклад исполнителей за последние 30 дней (RANK, SUM OVER)",
    responses=COMMON_ERROR_RESPONSES,
)
def contributors_30d(
    today: date | None = Query(None, description="Опорная дата (по умолчанию CURRENT_DATE в БД)"),
    conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx),
) -> list[dict[str, Any]]:
    return conn.execute(
        """
        WITH pr AS (SELECT COALESCE(%(today)s::date, CURRENT_DATE) AS d),
        done AS (
            SELECT project_id, assignee_id, count(*) AS tasks, sum(estimate_hours) AS hours
            FROM tasks, pr
            WHERE status = 'done'
              AND completed_at >= pr.d - 30
              AND completed_at <  pr.d + 1
            GROUP BY project_id, assignee_id
        )
        SELECT p.code,
               u.full_name                                                             AS assignee,
               d.tasks,
               d.hours,
               RANK() OVER (PARTITION BY d.project_id ORDER BY d.hours DESC)           AS rank,
               round(100 * d.hours / NULLIF(sum(d.hours) OVER (PARTITION BY d.project_id), 0), 1) AS share_pct
        FROM done d
        JOIN projects p ON p.project_id = d.project_id
        JOIN users u    ON u.user_id = d.assignee_id
        ORDER BY p.code, rank
        """,
        {"today": today},
    ).fetchall()


@router.get(
    "/member-workload",
    response_model=list[MemberWorkloadRow],
    summary="Запрос 10: нагрузка и активность участников действующих проектов",
    responses=COMMON_ERROR_RESPONSES,
)
def member_workload(conn: psycopg.Connection[dict[str, Any]] = Depends(get_tx)) -> list[dict[str, Any]]:
    return conn.execute(
        """
        SELECT p.code,
               u.full_name AS member,
               pm.role,
               (SELECT count(*) FROM tasks t
                 WHERE t.project_id = pm.project_id AND t.assignee_id = pm.user_id
                   AND t.status <> 'done') AS open_tasks,
               (SELECT COALESCE(sum(t.estimate_hours), 0) FROM tasks t
                 WHERE t.project_id = pm.project_id AND t.assignee_id = pm.user_id
                   AND t.status <> 'done') AS open_hours,
               (SELECT max(c.created_at)::date FROM comments c JOIN tasks t ON t.task_id = c.task_id
                 WHERE t.project_id = pm.project_id AND c.author_id = pm.user_id) AS last_comment
        FROM project_members pm
        JOIN projects p ON p.project_id = pm.project_id
        JOIN users u    ON u.user_id = pm.user_id
        WHERE p.status = 'active'
        ORDER BY p.code, open_hours DESC
        """
    ).fetchall()
