"""Схемы комплексных аналитических отчётов (db/queries/reports.sql) и витрины v_contract_pnl."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field


class RiskReportRow(BaseModel):
    """Отчёт 1: риски срыва сроков действующих проектов."""

    project: str
    status: str
    owner: str
    deadline: date | None = None
    days_left: int | None = None
    tasks: int
    done: int
    progress_pct: Decimal | None = None
    hours_left: Decimal
    executors: int | None = None
    h_week_person: Decimal | None = None
    overdue: int
    done_late: int
    unassigned: int
    not_estimated: int
    bottleneck: str | None = None
    risk: str


class ContractPlanFactRow(BaseModel):
    """Отчёт 2: исполнение договоров (план/факт по бюджету часов, скорость и прогноз завершения)."""

    customer: str
    code: str
    number: str
    status: str
    budget_hours: Decimal
    fact_hours: Decimal
    accuracy: Decimal | None = None
    forecast_hours: Decimal
    budget_pct: Decimal
    rub_per_hour: Decimal
    done_hours: Decimal
    left_hours: Decimal
    not_estimated: int
    velocity: Decimal | None = None
    sprints_left: Decimal | None = None
    forecast_end: date | None = None
    end_date: date | None = None
    verdict: str


class ContractPnlReportRow(BaseModel):
    """Отчёт 3: P&L и маржинальность договоров на дату отчёта."""

    customer: str
    code: str
    contract_number: str
    status: str
    contract_amount: Decimal
    invoiced_amount: Decimal
    paid_amount: Decimal
    fact_hours: Decimal
    fact_cost: Decimal
    forecast_hours: Decimal
    forecast_cost: Decimal
    gross_profit: Decimal
    margin_pct: Decimal | None = None
    effective_rate: Decimal | None = None
    verdict: str


class ContractPnlViewRow(BaseModel):
    """Строка живой финансовой витрины v_contract_pnl."""

    project_id: int
    code: str
    project_name: str
    project_status: str
    customer: str
    contract_number: str
    contract_amount: Decimal
    budget_hours: Decimal
    milestones_total: Decimal
    invoiced_amount: Decimal
    paid_amount: Decimal
    receivable_amount: Decimal
    fact_hours: Decimal
    forecast_hours: Decimal
    fact_cost: Decimal
    forecast_cost: Decimal
    gross_profit: Decimal
    cashflow_profit: Decimal
    margin_pct: Decimal | None = None
    effective_rate: Decimal | None = None
    verdict: str = Field(..., description="нет списаний | убыточный | на грани | прибыльный")


class UtilizationReportRow(BaseModel):
    """Отчёт 4: утилизация и ресурсная ёмкость студии (Billable Utilization)."""

    user_id: int
    full_name: str
    main_role: str
    active_allocation_pct: int
    free_capacity_pct: int
    billable_hours: Decimal
    internal_hours: Decimal
    total_hours: Decimal
    billable_pct: Decimal | None = None
    total_cost: Decimal
    billable_share_pct: Decimal | None = None
    role_billable_rank: int
    studio_rank: int
