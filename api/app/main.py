"""Точка входа FastAPI-приложения PSA-платформы IT-студии."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import Settings, get_settings
from app.db import close_pool, init_pool
from app.errors import register_error_handlers
from app.routers.health import router as health_router

API_DESCRIPTION = """
REST API платформы контроля рентабельности и ресурсной ёмкости IT-студии (PSA).

### Ключевые особенности интеграции с PostgreSQL 16
- Подключение к БД выполняется строго под ролью **`pm_app`** (минимальные привилегии).
- Для фиксации автора изменений в `audit_log` и `task_status_history` передавайте заголовок **`X-User-Id`** — приложение пробрасывает его в транзакцию через `set_config('app.user_id', ..., true)`.
- Бизнес-ошибки СУБД (`PM001`–`PM010`) и ограничения целостности (`23505`, `23503`, `23514`, `23P01`, `40001`) преобразуются в единый JSON-формат `{code, detail, hint, constraint}`.
"""

TAGS_METADATA = [
    {"name": "system", "description": "Служебные проверки готовности API и подключения к БД."},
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
    return app


app = create_app()
