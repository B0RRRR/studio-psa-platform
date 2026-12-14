# Studio PSA Platform

PSA-платформа IT-студии: проекты и состав команды, задачи, спринты, трудозатраты, договоры с этапами оплаты и расчёт рентабельности проектов. Система разработана как курсовой проект по дисциплине «Базы данных»: основная логика вынесена в СУБД (ограничения, триггеры, хранимые функции, представления), а REST API на FastAPI лишь вызывает эти операции под ограниченной ролью `pm_app`.

## Стек

- PostgreSQL 16 (образ `postgres:16-alpine`)
- FastAPI и драйвер psycopg 3 без ORM (SQL пишется явно)
- Docker Compose (БД, API, фоновое обновление сводки, автотесты)
- pytest для автотестов

## Структура репозитория

| Путь | Назначение |
|---|---|
| `api/` | REST API на FastAPI: `app/main.py` (точка входа), `app/routers/` (эндпоинты), `app/schemas/` (модели запросов и ответов), `Dockerfile` |
| `db/migrations/` | Миграции схемы `001`–`017`, применяются по порядку номеров |
| `db/seed/` | Наборы данных: контрольный (`control*.sql`) и демонстрационный (`demo.sql`, генерируется `gen_demo.py`) |
| `db/demo/` | Демонстрационные SQL-скрипты для защиты и скрипт конкурентного доступа `concurrency.sh` |
| `db/queries/` | Операционные запросы (`queries.sql`) и аналитические отчёты (`reports.sql`) |
| `db/import/` | Пакетная загрузка задач из CSV средствами psql и контрольные примеры CSV (`tasks_control_sample.csv`, `tasks_sample.csv`) |
| `db/perf/` | Исследование производительности: скрипты замеров, планы выполнения и `results.md` |
| `db/init.sh`, `db/migrate.sh`, `db/docker-init.sh` | Развёртывание базы с нуля, применение новых миграций, обёртка для первичной инициализации контейнера |
| `docs/` | Документация: контракт БД, ER-диаграмма, производные данные, автотесты, демонстрация, участники |
| `tests/` | Автотесты pytest: каркас, ограничения, CRUD, сценарии, транзакции, аналитика, конкурентный доступ, импорт CSV |

## Быстрый старт

### Требования

- Docker Desktop (Windows, macOS) или Docker Engine на Linux с Docker Compose v2 (команда `docker compose`).

### Шаги

1. Создайте файл настроек из шаблона.

   bash:
   ```bash
   cp .env.example .env
   ```

   PowerShell:
   ```powershell
   Copy-Item .env.example .env
   ```

2. Откройте `.env` и задайте пароли: `PGPASSWORD` (суперпользователь БД) и `APP_DB_PASSWORD` (роль приложения `pm_app`). Если какой-то из них пуст, Compose не запустит сервисы и выведет сообщение вида `required variable PGPASSWORD is missing a value: Set PGPASSWORD in .env`. Это означает, что переменная не заполнена в `.env`.

3. Соберите образы и запустите систему:

   ```bash
   docker compose up -d --build
   ```

   При первом запуске база создаётся, миграции и наборы данных применяются автоматически (это занимает около минуты).

4. Дождитесь готовности сервисов. Статус `healthy` у `db` и `api` означает, что система работает:

   ```bash
   docker compose ps
   ```

5. Откройте в браузере:
   - http://localhost:8000/docs — интерактивная документация API (Swagger);
   - http://localhost:8000/health — проверка готовности API и подключения к БД.

Порты настраиваются в `.env`: `API_PORT` (по умолчанию 8000) для API и `PGPORT` (по умолчанию 5432) для PostgreSQL. Если порт занят, укажите другое значение.

## Наборы данных: `SEED_DEMO`

- `SEED_DEMO=1` (по умолчанию) — контрольный набор и демонстрационный набор.
- `SEED_DEMO=0` — только контрольный набор. Эталонные значения для него приведены в `docs/db_contract.md`, раздел 6.

Переменная действует только при первом создании тома БД. Чтобы переключить набор, сначала удалите том данными (`docker compose down -v`), затем поднимите систему заново.

bash:
```bash
SEED_DEMO=0 docker compose up -d --build
```

PowerShell:
```powershell
$env:SEED_DEMO=0; docker compose up -d --build
```

Также можно задать `SEED_DEMO=0` в файле `.env`. Перед этим выполните `docker compose down -v`, иначе изменение не применится.

## Демонстрационные SQL-скрипты

Скрипты запускаются внутри контейнера `db`. Каталог `db/` смонтирован в контейнер как `/db`, пользователь и база берутся из значений по умолчанию (`postgres`, `project_mgmt`). Если вы изменили `PGUSER` или `PGDATABASE` в `.env`, подставьте свои значения. В Git Bash добавьте перед командами `MSYS_NO_PATHCONV=1` (см. «Частые проблемы»).

Скрипты рассчитаны на свежую базу с контрольным набором (`SEED_DEMO=0`). `budget.sql`, `members.sql` и `worklogs.sql` откатывают свои изменения. `scenario.sql` и `transactions.sql` сохраняют данные, поэтому на одной базе каждый из них запускается один раз.

```bash
docker compose exec db psql -U postgres -d project_mgmt -f /db/demo/transactions.sql
docker compose exec db psql -U postgres -d project_mgmt -f /db/demo/constraints.sql
docker compose exec db psql -U postgres -d project_mgmt -f /db/demo/worklogs.sql
docker compose exec db psql -U postgres -d project_mgmt -f /db/demo/budget.sql
docker compose exec db psql -U postgres -d project_mgmt -f /db/demo/members.sql
docker compose exec db psql -U postgres -d project_mgmt -f /db/demo/scenario.sql
```

Отчёты и запросы из `db/queries/`:

```bash
docker compose exec db psql -U postgres -d project_mgmt -f /db/queries/reports.sql
docker compose exec db psql -U postgres -d project_mgmt -f /db/queries/queries.sql
```

Скрипт конкурентного доступа `db/demo/concurrency.sh` (два руководителя одновременно планируют задачи в один спринт) написан для bash и использует клиентские утилиты `psql`, `createdb`, `dropdb`. Скрипт работает на временной копии базы `pm_conc_demo` и удаляет её в конце. Копия создаётся через `createdb -T project_mgmt`, а PostgreSQL копирует базу, только когда к ней никто не подключён. Поэтому на время запуска остановите `api` и `refresher`.

Запуск внутри контейнера `db` (в образе `postgres:16-alpine` нет bash, команда сначала доставит `bash` и `coreutils`, для этого контейнеру нужен доступ в интернет):

```bash
docker compose stop api refresher
docker compose exec db sh -c "apk add --no-cache bash coreutils >/dev/null && PGUSER=postgres PGDATABASE=project_mgmt bash /db/demo/concurrency.sh"
docker compose start api refresher
```

Последнюю команду выполните, даже если скрипт завершился с ошибкой: иначе API останется остановленным.

Другой вариант: запуск с хоста, где установлены bash и клиент PostgreSQL 16 (например, Git Bash). Из корня репозитория, тоже после `docker compose stop api refresher` и с `docker compose start api refresher` в конце:

```bash
PGHOST=localhost PGPORT=<значение PGPORT из .env, по умолчанию 5432> PGUSER=postgres PGPASSWORD=<значение PGPASSWORD из .env> PGDATABASE=project_mgmt bash db/demo/concurrency.sh
```

Скрипт показывает три варианта: аномалию без блокировки, решение через `FOR UPDATE` в триггере и проверку через `SERIALIZABLE` с повтором при ошибке `40001`.

## Автотесты

```bash
docker compose run --rm tests
```

Команда сама поднимет `db`, если он не запущен. Сервис `tests` находится в профиле `test`, поэтому `docker compose up` его не запускает.

Во время прогона базой должны пользоваться только тесты: не выполняйте в это время запросы к API и демонстрации. Тесты оставляют свои данные в базе, поэтому перед показом по `docs/demo.md` пересоздайте том.

Чистый прогон с нуля (удаляет данные БД):

```bash
docker compose down -v
docker compose run --rm tests
```

Запуск без Docker описан в [docs/testing.md](docs/testing.md).

| Файл | Что проверяет | Требование ТЗ |
|---|---|---|
| `tests/test_smoke.py` | Готовность API, подключение под `pm_app`, OpenAPI, вспомогательные фабрики | — (каркас) |
| `tests/test_constraints.py` | Ограничения целостности, коды `PM001`–`PM010`, права роли, валидация ввода | Т8.1 |
| `tests/test_crud.py` | CRUD, фильтры, сортировка и пагинация коллекций | Т8.2 |
| `tests/test_scenarios.py` | Бизнес-сценарии и их побочные эффекты в связанных таблицах | Т8.2 |
| `tests/test_transactions.py` | Атомарность составных бизнес-операций и откаты транзакций | Т8.3 |
| `tests/test_analytics.py` | Сверка аналитических отчётов (Отчёты 1–4, `v_contract_pnl`), `employee_rate_on`, `/api/analytics/*` и защиты фактов (`017`) с эталонами | Т8.4 |
| `tests/test_concurrency.py` | Параллельные гонки (`PM004`, `PM008`, `PM010`, кросс-табличная гонка аллокации) и `SERIALIZABLE` retry (`40001`) | Т5, Т8.1 |
| `tests/test_imports.py` | Пакетный импорт задач из CSV (`POST /api/imports/tasks`) с построчной валидацией | Т7.2, Т8.2 |

## Сводка mv_project_stats

Материализованное представление `mv_project_stats` хранит агрегаты по проектам для отчётов. Обновляется после закрытия спринта, вручную через `POST /api/reports/project-stats/refresh` и фоновым сервисом `refresher` каждые `STATS_REFRESH_SEC` секунд (по умолчанию 300). Подробности и проверка актуальности: [docs/derived_data.md](docs/derived_data.md).

## Как добавить миграцию

1. Создайте файл `db/migrations/NNN_name.sql`, где `NNN` — следующий номер после последнего (сейчас последняя миграция `017_allocation_race_and_facts.sql`, значит новая будет `018_...`).
2. Если миграция создаёт таблицы или представления, выдайте права роли приложения `pm_app` в самой миграции (как в `db/migrations/010_app_role.sql`).
3. На уже существующей базе примените миграцию командой:

   ```bash
   docker compose exec -e PGUSER=postgres -e PGDATABASE=project_mgmt db sh /db/migrate.sh
   ```

   Скрипт применяет только ещё не применённые миграции и записывает их в таблицу `schema_migrations`. Переменные `-e` нужны, потому что внутри контейнера `db` скрипт читает подключение из `PG*`-переменных.
4. На новом томе миграция применится автоматически при первом запуске через `db/init.sh`.

## Документация

- [docs/db_contract.md](docs/db_contract.md) — контракт БД: подключение и роли, представления, функции, коды ошибок, эталонные значения.
- [docs/er_diagram.md](docs/er_diagram.md) — ER-диаграмма и обоснование модели данных.
- [docs/derived_data.md](docs/derived_data.md) — паспорт производных данных `mv_project_stats`.
- [docs/testing.md](docs/testing.md) — запуск и состав автотестов.
- [docs/demo.md](docs/demo.md) — сценарий демонстрации системы.
- [docs/contribution.md](docs/contribution.md) — вклад участников проекта.
- [db/perf/results.md](db/perf/results.md) — результаты исследования производительности.

## Известные упрощения

- Вместо аутентификации используется заголовок `X-User-Id`. Он указывает автора изменений для журнала аудита (`audit_log`) и истории статусов (`task_status_history`). Это учебное допущение, а не механизм безопасности.
- Удаление трудозатрат и этапов оплаты, а также изменение суммы или плановой даты уже созданного этапа запрещены правами роли `pm_app` в СУБД (миграция `017`): это финансовые факты. Корректировка ошибочно списанных часов выполняется через `PATCH /api/worklogs/{worklog_id}` с повторной проверкой суточного лимита 24 ч и фиксацией старого/нового значения в `audit_log`.
- Данные `mv_project_stats` могут отставать не более чем на `STATS_REFRESH_SEC` секунд.
- Используется одна роль приложения `pm_app` с минимальными правами; разделения ролей по пользователям студии нет.


## Вклад участников

Распределение ролей и задач в команде описано в [docs/contribution.md](docs/contribution.md).
