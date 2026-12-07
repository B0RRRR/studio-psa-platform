#!/bin/sh
# Развёртывание базы с нуля (в пустую БД):
#   1) миграции 001–004 — схема лабораторных работ;
#   2) контрольный набор данных (seed/control.sql);
#   3) миграции 005 и далее — они переносят уже загруженные данные;
#   4) контрольные трудозатраты и PSA-данные (seed/control_worklogs.sql, seed/control_psa.sql);
#   5) демонстрационный набор (seed/demo.sql), если SEED_DEMO не равен 0;
#   6) обновление материализованной сводки и пароль роли приложения из APP_DB_PASSWORD.
# Подключение — переменными PGHOST, PGUSER, PGPASSWORD, PGDATABASE.
set -eu
DIR=$(cd "$(dirname "$0")" && pwd)

"$DIR/migrate.sh" 004
psql -q -X -v ON_ERROR_STOP=1 -f "$DIR/seed/control.sql" >/dev/null
"$DIR/migrate.sh"
psql -q -X -v ON_ERROR_STOP=1 -f "$DIR/seed/control_worklogs.sql" >/dev/null
psql -q -X -v ON_ERROR_STOP=1 -f "$DIR/seed/control_psa.sql" >/dev/null
if [ "${SEED_DEMO:-1}" != "0" ]; then
    echo "демонстрационные данные"
    psql -q -X -v ON_ERROR_STOP=1 -f "$DIR/seed/demo.sql" >/dev/null
else
    psql -q -X -v ON_ERROR_STOP=1 -c "REFRESH MATERIALIZED VIEW mv_project_stats" >/dev/null
fi
if [ -n "${APP_DB_PASSWORD:-}" ]; then
    echo "ALTER ROLE pm_app PASSWORD :'pw'" | psql -q -X -v ON_ERROR_STOP=1 -v pw="$APP_DB_PASSWORD"
fi
echo "база готова"
