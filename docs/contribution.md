# Индивидуальный вклад участников

Документ описывает распределение работ между двумя участниками команды по данным репозитория (`git log` и состав модулей проекта). Оценка вклада каждого участника индивидуальная; документация описывает весь проект целиком.

Реальные ФИО участников в репозитории заменены заглушками (вписываются в титульный лист пояснительной записки). Git-ники соответствуют авторам коммитов.

## 1. Состав команды (2 участника)

| № | ФИО (заглушка) | git-ник | Роль | Зона ответственности |
|---|---|---|---|---|
| 1 | `Устинов Александр` | `B0RRRR` | Архитектор БД и аналитического контура | Слой PostgreSQL 16 (миграции `001`–`017`, ограничения, триггеры `PM001`–`PM010`, хранимые функции, представления, аудит, права `pm_app`), сиды и демо-сценарии, аналитические запросы и отчёты, исследование производительности (`100 000+` задач), базовый каркас FastAPI + пул `psycopg 3`, эндпоинты отчётов/аналитики/импорта CSV/ставок/аудита, автотесты аналитики, конкурентности и импорта |
| 2 | `Вадим Колобов` | `SolidniyGoose` | Разработчик Backend API, инфраструктуры и тестов | Основное приложение FastAPI (универсальный слой коллекций `listing.py`, CRUD с фильтрацией/сортировкой/пагинацией, сквозные транзакционные сценарии), контур обновления `mv_project_stats` и фоновый сервис `refresher`, сервис автотестов в Docker Compose, автотесты ограничений, CRUD, бизнес-сценариев и атомарности транзакций, сценарий демонстрации и эксплуатационная документация |

## 2. Работы по участникам

### 2.1. Участник 1 (`B0RRRR`) — слой СУБД, аналитика, импорт и тесты конкурентности/отчётов

Коммиты в истории: `902cd1f`, `c6c9b22`, `0a00ba4`, `429dbcd`, `f732985` + финальное завершение аналитического контура и миграции `017`.

| Работа | Файлы |
|---|---|
| Проектирование схемы БД и миграции `001`–`017` (14 предметных и 3 служебные таблицы, составные FK, `EXCLUDE USING gist`, аудит `SECURITY DEFINER`, бизнес-триггеры `PM001`–`PM010`, права `pm_app`, устранение кросс-табличной гонки аллокации и защита финансовых фактов) | `db/migrations/001_base_schema.sql` … `db/migrations/017_allocation_race_and_facts.sql` |
| Представления и материализованная витрина (`v_task_cards`, `v_sprint_load`, `v_contract_pnl`, `mv_project_stats` + `refresh_project_stats()`) | `db/migrations/008_views.sql`, `db/migrations/016_psa_views.sql` |
| Пакетный импорт задач из CSV в БД и контрольные примеры | `db/migrations/009_import.sql`, `db/import/import_tasks.sql`, `db/import/tasks_control_sample.csv`, `db/import/tasks_sample.csv` |
| Контрольные и демонстрационные сиды, генератор данных | `db/seed/control.sql`, `db/seed/control_worklogs.sql`, `db/seed/control_psa.sql`, `db/seed/demo.sql`, `db/seed/gen_demo.py` |
| Демонстрационные SQL-скрипты и стенд конкурентного доступа (5 сценариев гонок + `SERIALIZABLE`) | `db/demo/constraints.sql`, `db/demo/transactions.sql`, `db/demo/scenario.sql`, `db/demo/worklogs.sql`, `db/demo/budget.sql`, `db/demo/members.sql`, `db/demo/concurrency.sh` |
| Операционные запросы (10 шт.) и комплексные многоэтапные отчёты (4 шт.: риски, план/факт договоров, P&L, Billable Utilization) | `db/queries/queries.sql`, `db/queries/reports.sql` |
| Исследование производительности на `100 000+` задач (`EXPLAIN (ANALYZE, BUFFERS)` до и после `011_indexes.sql`) и аналитический разбор планов | `db/perf/load_data.sql`, `db/perf/bench.py`, `db/perf/bench_modules.py`, `db/perf/plans/*`, `db/perf/results.md` |
| Скрипты инициализации и миграций БД, базовый каркас Docker Compose и FastAPI (`psycopg 3` пул, `get_tx`, `run_in_tx` с retry на `40001`, маппинг `SQLSTATE → HTTP`) | `db/init.sh`, `db/migrate.sh`, `db/docker-init.sh`, `api/app/config.py`, `api/app/db.py`, `api/app/errors.py`, `api/app/schemas/common.py`, `api/app/routers/health.py`, `api/Dockerfile`, `api/requirements.txt` |
| Эндпоинты комплексных отчётов, операционной аналитики, пакетного импорта CSV, ставок сотрудников, корректировки трудозатрат и чтения `audit_log` | `api/app/routers/reports.py`, `api/app/routers/analytics.py`, `api/app/routers/imports.py`, `api/app/routers/audit.py`, `api/app/schemas/reports.py`, `api/app/schemas/analytics.py`, `api/app/schemas/imports.py`, `api/app/schemas/audit.py`, дополнения в `api/app/routers/finance.py`, `api/app/schemas/finance.py`, `api/app/main.py` |
| Автотесты эталонной аналитики (Т8.4), конкурентного доступа и пакетного импорта CSV | `tests/test_analytics.py`, `tests/test_concurrency.py`, `tests/test_imports.py` | Т5, Т8.1, Т8.2, Т8.4 |
| Архитектурная документация модели данных и контракта БД (ER-диаграмма, 3НФ, методика моделирования, матрица прав, границы СУБД и приложения Т4.5) | `docs/er_diagram.md`, `docs/db_contract.md` |

### 2.2. Участник 2 (`SolidniyGoose`) — Backend API, контур производных данных, автотесты и документация запуска

Коммиты в истории: `ff3c1af`, `020e6ea`.

| Работа | Файлы | 
|---|---|
| Универсальный слой коллекций (пагинация `limit`/`offset`, безопасная сортировка по белому списку с `tiebreak`, фильтрация через `psycopg.sql`) | `api/app/listing.py` |
| CRUD-эндпоинты и модели данных основных сущностей (пользователи, заказчики, проекты, участники, задачи, комментарии, спринты, договоры, этапы, трудозатраты) | `api/app/routers/users.py`, `customers.py`, `projects.py`, `tasks.py`, `comments.py`, `sprints.py`, `finance.py` и соответствующие схемы в `api/app/schemas/` |
| Сквозные транзакционные бизнес-сценарии API (`/api/projects/full`, `/api/tasks/{id}/transition`, `/api/sprints/{id}/close`, `/api/milestones/{id}/advance`) и сборка роутеров в `main.py` | `api/app/routers/project_setup.py`, `task_workflow.py`, `sprints.py`, `finance.py`, `api/app/main.py` |
| Контур обновления материализованной сводки `mv_project_stats` (эндпоинты со `staleness_seconds`, фоновый сервис `refresher`, паспорт производных данных) | `api/app/routers/project_stats.py`, `api/app/schemas/project_stats.py`, `docs/derived_data.md` |
| Доработка инфраструктуры Docker Compose и кроссплатформенной совместимости LF/CRLF | `docker-compose.yml` (сервисы `refresher` и `tests`), `tests/Dockerfile`, `.dockerignore`, `.gitattributes`, `.env.example` |
| Каркас автотестов и наборы тестов ограничений БД, CRUD, бизнес-сценариев и атомарности составных транзакций | `tests/conftest.py`, `tests/helpers.py`, `tests/pytest.ini`, `tests/requirements.txt`, `tests/test_smoke.py`, `tests/test_constraints.py`, `tests/test_crud.py`, `tests/test_scenarios.py`, `tests/test_transactions.py` |
| Эксплуатационная документация, инструкция развёртывания и пошаговый сценарий защиты | `README.md`, `docs/demo.md`, `docs/testing.md`, `docs/contribution.md`