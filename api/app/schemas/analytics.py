"""Схемы 10 операционных и аналитических запросов из db/queries/queries.sql."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel


class SprintBoardRow(BaseModel):
    task_key: str
    title: str
    status: str
    priority: int
    estimate_hours: Decimal | None = None
    assignee: str
    assignee_role: str | None = None
    comments: int
    last_comment: date | None = None


class EscalationRow(BaseModel):
    task_key: str
    title: str
    priority: int
    status: str
    due_date: date
    days_left: int
    manager: str
    assignee: str


class OverloadedEmployeeRow(BaseModel):
    employee: str
    open_tasks: int
    projects: int
    open_hours: Decimal
    not_estimated: int
    nearest_due: date | None = None


class EmployeeWithOverdueRow(BaseModel):
    full_name: str
    email: str


class ProjectWithoutTesterRow(BaseModel):
    code: str
    name: str
    status: str
    waiting_review: int


class IdleMemberRow(BaseModel):
    code: str
    member: str
    role: str
    joined_at: date


class SprintVelocityRow(BaseModel):
    number: int
    end_date: date
    capacity_hours: Decimal
    done_hours: Decimal
    focus_pct: Decimal
    delta: Decimal | None = None
    avg_3: Decimal
    rank_in_project: int


class CycleTimeRow(BaseModel):
    code: str
    done_tasks: int
    median_days: Decimal
    p85_days: Decimal
    returned_pct: Decimal


class Contributor30dRow(BaseModel):
    code: str
    assignee: str
    tasks: int
    hours: Decimal | None = None
    rank: int
    share_pct: Decimal | None = None


class MemberWorkloadRow(BaseModel):
    code: str
    member: str
    role: str
    open_tasks: int
    open_hours: Decimal
    last_comment: date | None = None
