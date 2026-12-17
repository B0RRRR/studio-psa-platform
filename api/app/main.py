"""Точка входа FastAPI-приложения PSA-платформы IT-студии."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import Settings, get_settings
from app.db import close_pool, init_pool
from app.errors import register_error_handlers
from app.routers.analytics import router as analytics_router
from app.routers.audit import router as audit_router
from app.routers.comments import router as comments_router
from app.routers.customers import router as customers_router
from app.routers.finance import router as finance_router
from app.routers.health import router as health_router
from app.routers.imports import router as imports_router
from app.routers.project_setup import router as project_setup_router
from app.routers.project_stats import router as project_stats_router
from app.routers.projects import router as projects_router
from app.routers.reports import router as reports_router
from app.routers.sprints import router as sprints_router
from app.routers.task_workflow import router as task_workflow_router
from app.routers.tasks import router as tasks_router
from app.routers.users import router as users_router

API_DESCRIPTION = """
REST API платформы контроля рентабельности и ресурсной ёмкости IT-студии (PSA).

### Ключевые особенности интеграции с PostgreSQL 16
- Подключение к БД выполняется строго под ролью **`pm_app`** (минимальные привилегии).
- Для фиксации автора изменений в `audit_log` и `task_status_history` передавайте заголовок **`X-User-Id`** — приложение пробрасывает его в транзакцию через `set_config('app.user_id', ..., true)`.
- Бизнес-ошибки СУБД (`PM001`–`PM010`) и ограничения целостности (`23505`, `23503`, `23514`, `23P01`, `40001`) преобразуются в единый JSON-формат `{code, detail, hint, constraint}`.

### Бизнес-сценарии
- `POST /api/projects/full` — создание проекта вместе с командой и договором (функция `create_project`).
- `POST /api/sprints/{sprint_id}/close` — закрытие спринта (`close_sprint`): перенос незавершённых задач и активация следующего спринта.
- `POST /api/tasks/{task_id}/transition` — смена статуса задачи и комментарий в одной транзакции; история пишется триггером.
- `POST /api/worklogs` — списание часов; правила `PM006`/`PM007` реализованы в триггере.
- `POST /api/milestones/{milestone_id}/advance` — переход этапа оплаты: `planned` → `invoiced` → `paid`.

### Сводка mv_project_stats
`GET /api/reports/project-stats` отдаёт снимок материализованного представления. Он обновляется после закрытия спринта (в той же транзакции), вручную через `POST /api/reports/project-stats/refresh` и периодическим сервисом (каждые `STATS_REFRESH_SEC` секунд, по умолчанию 300). Допустимая устарелость — до 5 минут; смотрите `refreshed_at` и `staleness_seconds`.

### Коллекции
Эндпоинты-списки принимают `limit`/`offset`, `sort_by` (whitelist) и `sort_dir`, и возвращают `{items, total, limit, offset}`. `GET /api/tasks` поддерживает фильтры `project_id`, `project_code`, `status` (несколько значений), `assignee_id`, `unassigned`, `sprint_id`, `priority_max`, `overdue`, `due_from`, `due_to`, `q`.
"""

TAGS_METADATA = [
    {"name": "system", "description": "Служебные проверки готовности API и подключения к БД."},
    {"name": "users", "description": "Сотрудники студии"},
    {"name": "customers", "description": "Заказчики"},
    {"name": "projects", "description": "Проекты и состав команды"},
    {"name": "tasks", "description": "Задачи: CRUD, фильтры, сортировка, пагинация"},
    {"name": "comments", "description": "Комментарии к задачам"},
    {"name": "sprints", "description": "Спринты, загрузка и burndown"},
    {"name": "finance", "description": "Трудозатраты и этапы оплаты договора"},
    {"name": "scenarios", "description": "Бизнес-сценарии: несколько таблиц в одной транзакции"},
    {"name": "reports", "description": "Комплексные аналитические отчёты (1–4) и сводные витрины"},
    {"name": "analytics", "description": "Операционные и аналитические SQL-запросы (1–10)"},
    {"name": "imports", "description": "Пакетная загрузка бэклога задач из CSV с валидацией (import_tasks)"},
]


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        init_pool(cfg)
        try:
            yield
        finally:
            close_pool()

    app = FastAPI(
        title=cfg.app_title,
        version=cfg.app_version,
        description=API_DESCRIPTION.strip(),
        openapi_tags=TAGS_METADATA,
        lifespan=lifespan,
    )

    register_error_handlers(app)
    app.include_router(health_router)
    app.include_router(users_router)
    app.include_router(customers_router)
    app.include_router(project_setup_router)
    app.include_router(projects_router)
    app.include_router(tasks_router)
    app.include_router(task_workflow_router)
    app.include_router(comments_router)
    app.include_router(sprints_router)
    app.include_router(finance_router)
    app.include_router(project_stats_router)
    app.include_router(reports_router)
    app.include_router(analytics_router)
    app.include_router(imports_router)
    app.include_router(audit_router)

    static_dir = Path(__file__).resolve().parent / "static"
    if static_dir.is_dir():
        app.mount("/static", StaticFiles(directory=static_dir), name="static")

        @app.get("/", include_in_schema=False)
        @app.get("/ui", include_in_schema=False)
        def serve_ui() -> FileResponse:
            return FileResponse(static_dir / "index.html")

    return app


app = create_app()
