"""Конфигурация приложения из переменных окружения (без секретов в коде)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache


@dataclass(frozen=True)
class Settings:
    app_title: str = "Studio PSA Platform API"
    app_version: str = "1.0.0"

    db_host: str = "localhost"
    db_port: int = 5432
    db_name: str = "project_mgmt"
    db_user: str = "pm_app"
    db_password: str = ""

    db_pool_min_size: int = 2
    db_pool_max_size: int = 10
    db_pool_timeout: float = 10.0

    serialization_max_retries: int = 3
    serialization_retry_base_delay: float = 0.05

    def conninfo_kwargs(self) -> dict[str, object]:
        """Параметры подключения для psycopg.conninfo.make_conninfo."""
        params: dict[str, object] = {
            "host": self.db_host,
            "port": self.db_port,
            "dbname": self.db_name,
            "user": self.db_user,
        }
        if self.db_password:
            params["password"] = self.db_password
        return params


def load_settings() -> Settings:
    """Читает конфигурацию из env. Приложение всегда подключается под ролью pm_app."""
    return Settings(
        app_title=os.getenv("APP_TITLE", "Studio PSA Platform API"),
        app_version=os.getenv("APP_VERSION", "1.0.0"),
        db_host=os.getenv("DB_HOST", os.getenv("PGHOST", "localhost")),
        db_port=int(os.getenv("DB_PORT", os.getenv("PGPORT", "5432"))),
        db_name=os.getenv("DB_NAME", os.getenv("PGDATABASE", "project_mgmt")),
        db_user=os.getenv("DB_USER", os.getenv("APP_DB_USER", "pm_app")),
        db_password=os.getenv("DB_PASSWORD", os.getenv("APP_DB_PASSWORD", "")),
        db_pool_min_size=int(os.getenv("DB_POOL_MIN_SIZE", "2")),
        db_pool_max_size=int(os.getenv("DB_POOL_MAX_SIZE", "10")),
        db_pool_timeout=float(os.getenv("DB_POOL_TIMEOUT", "10.0")),
        serialization_max_retries=int(os.getenv("SERIALIZATION_MAX_RETRIES", "3")),
        serialization_retry_base_delay=float(os.getenv("SERIALIZATION_RETRY_BASE_DELAY", "0.05")),
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return load_settings()
