#!/bin/sh
# Обёртка для /docker-entrypoint-initdb.d/ в официальном образе postgres:16-alpine.
# Выполняется в подоболочке (без exec), чтобы безопасно работать даже если файл
# подключён через source (без флага +x после клонирования в Windows).
(
    set -eu
    if [ -n "${PGHOST_SOCKET:-}" ]; then
        export PGHOST="$PGHOST_SOCKET"
    else
        unset PGHOST
    fi
    unset PGPORT PGPASSWORD
    export PGUSER="${POSTGRES_USER:-postgres}"
    export PGDATABASE="${POSTGRES_DB:-project_mgmt}"
    export SEED_DEMO="${SEED_DEMO:-1}"
    export APP_DB_PASSWORD="${APP_DB_PASSWORD:?APP_DB_PASSWORD must be set}"

    INIT_SCRIPT="${DB_DIR:-/db}/init.sh"
    sh "$INIT_SCRIPT"
)
