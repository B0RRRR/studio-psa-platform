# Контракт базы данных (для Backend, Analytics/UI и автотестов)

Документ описывает интерфейс слоя БД (`PostgreSQL 16`, миграции `001`–`017`) для серверного приложения FastAPI и автотестов.

## 1. Подключение, роль приложения и аудит

- Приложение **обязано** подключаться под ролью **`pm_app`** (пароль задаётся при развёртывании переменной `APP_DB_PASSWORD`, в репозитории не хранится).
- Внутри каждой транзакции, изменяющей данные, приложение передаёт идентификатор текущего пользователя:
  ```sql
  SELECT set_config('app.user_id', %s, true);
  ```
  Триггеры `audit_row()` (`SECURITY DEFINER`) и `task_status_log()` (`SECURITY DEFINER`) автоматически считывают `app_user_id()` и записывают действия в `audit_log` и `task_status_history`.

### Матрица прав `pm_app`
| Объекты | Права `pm_app` |
|---|---|
| `users`, `customers`, `projects`, `project_members`, `tasks`, `comments`, `marks`, `marks_tasks`, `sprints`, `contracts`, `employee_rates` | `SELECT, INSERT, UPDATE, DELETE` + `USAGE` на соответствующие последовательности |
| `worklogs` | `SELECT, INSERT, UPDATE` (без `DELETE` — финансовый факт списанных часов защищён от удаления в миграции `017`, корректировка фиксируется в `audit_log`) |
| `contract_milestones` | `SELECT, INSERT, UPDATE (status, invoiced_at, paid_at)` (без `DELETE` и без изменения `amount`/`due_date`/`title` после создания — миграция `017`) |
| `task_status_history`, `audit_log` | Только `SELECT` (пишут только триггеры `SECURITY DEFINER`) |
| `import_batches` | `SELECT, INSERT, UPDATE (status, loaded, rejected, error)` |
| `import_task_rows` | `SELECT, INSERT, UPDATE (error, task_id)` |
| `v_task_cards`, `v_sprint_load`, `v_contract_pnl`, `mv_project_stats` | `SELECT` |
| Все функции `public.*` (включая `refresh_project_stats()`) | `EXECUTE` |

---

## 2. Представления (VIEW и MATERIALIZED VIEW)

| Объект | Назначение | Ключевые поля |
|---|---|---|
| `v_task_cards` | Карточки задач для списков с фильтрацией, сортировкой и пагинацией | `task_id`, `task_key`, `project_id`, `project_code`, `title`, `status`, `priority`, `estimate_hours`, `due_date`, `overdue`, `assignee_id`, `assignee_name`, `sprint_id`, `sprint_number`, `created_at`, `completed_at`, `marks` |
| `v_sprint_load` | Загрузка спринтов относительно ёмкости | `sprint_id`, `project_id`, `project_code`, `number`, `status`, `start_date`, `end_date`, `capacity_hours`, `planned_hours`, `done_hours`, `tasks`, `tasks_done`, `load_pct` |
| `v_contract_pnl` | Финансовая витрина рентабельности и маржинальности договоров (P&L) | `project_id`, `code`, `project_name`, `project_status`, `customer`, `contract_number`, `contract_amount`, `budget_hours`, `milestones_total`, `invoiced_amount`, `paid_amount`, `receivable_amount`, `fact_hours`, `forecast_hours`, `fact_cost`, `forecast_cost`, `gross_profit`, `cashflow_profit`, `margin_pct`, `effective_rate`, `verdict` |
| `mv_project_stats` | Материализованная сводка по проектам (обновлять через `refresh_project_stats()`) | `project_id`, `code`, `name`, `status`, `tasks_total`, `tasks_done`, `tasks_overdue`, `hours_planned`, `hours_done`, `budget_hours`, `budget_planned_pct`, `avg_cycle_days`, `refreshed_at` |

> Примечание по `v_contract_pnl`: `invoiced_amount` — сумма всех выставленных актов (`status IN ('invoiced', 'paid')`), `paid_amount` — сумма оплаченных актов (`status = 'paid'`), `receivable_amount = invoiced_amount - paid_amount` (дебиторская задолженность).

---

## 3. Хранимые функции (бизнес-операции и утилиты)

| Функция | Сигнатура и возврат | Назначение |
|---|---|---|
| `create_project` | `(p_name, p_code, p_owner, p_start, p_end=NULL, p_customer=NULL, p_description=NULL, p_members='[]', p_contract=NULL) RETURNS integer` | Атомарно создаёт проект, владельца (`manager`, 30%), команду (`p_members`: `[{"user_id": 3, "role": "developer", "allocation_pct": 50}]`, `allocation_pct` опционален) и договор (`p_contract`). |
| `close_sprint` | `(p_sprint integer) RETURNS integer` | Атомарно закрывает активный спринт, активирует следующий запланированный и переносит незавершённые задачи (при переполнении `PM004` откатывается целиком). Возвращает число перенесённых задач. |
| `sprint_burndown` | `(p_sprint integer) RETURNS TABLE (day date, remaining_hours numeric, ideal_hours numeric)` | Данные для диаграммы сгорания спринта по дням. |
| `employee_rate_on` | `(p_user_id integer, p_date date) RETURNS numeric` | Действующая ставка себестоимости сотрудника на указанную дату (`NULL`, если ставка не задана). |
| `advance_milestone_status` | `(p_milestone_id integer, p_new_status text DEFAULT NULL, p_at timestamp DEFAULT NULL) RETURNS contract_milestones` | Атомарный перевод этапа оплаты (`planned → invoiced → paid`) с блокировкой строки и простановкой дат. Если `p_new_status` не задан — переводит на следующий шаг. |
| `import_tasks` | `(p_batch integer) RETURNS TABLE (loaded integer, rejected integer)` | Валидирует строки в `import_task_rows`, загружает корректные в `tasks`, фиксирует ошибки по каждой отклонённой строке и обновляет `import_batches`. |
| `refresh_project_stats` | `() RETURNS timestamp` | `SECURITY DEFINER`: выполняет `REFRESH MATERIALIZED VIEW CONCURRENTLY mv_project_stats` и возвращает время обновления. |
| `app_user_id` | `() RETURNS integer` | Возвращает текущий `app.user_id` из настроек транзакции или `NULL`. |

---

## 4. Коды ошибок PostgreSQL и рекомендуемый маппинг API

| SQLSTATE | Условие / источник | Рекомендуемый HTTP |
|---|---|---|
| `PM001` | Недопустимый переход статуса задачи (`todo → in_progress → review → done` и разрешённые возвраты) | `409` / `422` |
| `PM002` | Нельзя взять в работу задачу без исполнителя | `422` |
| `PM003` | Операция недопустима в текущем состоянии спринта (планирование в закрытый / закрытие неактивного) | `409` |
| `PM004` | Превышена ёмкость спринта или попытка уменьшить `capacity_hours` ниже запланированного | `409` |
| `PM005` | Договор возможен только у проекта с заказчиком | `422` |
| `PM006` | Превышен суточный лимит 24 ч списания на сотрудника | `409` |
| `PM007` | Недопустимое списание часов (статус задачи не `in_progress`/`review`, не участник проекта, дата вне `[created_at::date, CURRENT_DATE]`) | `422` |
| `PM008` | Сумма этапов оплаты превышает `contracts.amount` (или попытка уменьшить `contracts.amount` ниже суммы этапов) | `409` |
| `PM009` | Недопустимый переход статуса этапа оплаты (разрешено только `planned → invoiced → paid`, вставка только в `planned`) | `409` / `422` |
| `PM010` | Суммарная аллокация сотрудника по активным проектам превышает 100 % (при изменении `project_members` или активации `projects`) | `409` |
| `23505` | Нарушение уникальности (`UNIQUE`: email, code, contract number, task title в проекте, второй активный спринт) | `409` |
| `23P01` | Пересечение периодов (`EXCLUDE`: спринты проекта, ставки сотрудника `employee_rates`) | `409` |
| `23503` | Нарушение внешнего ключа / `ON DELETE RESTRICT` | `409` / `422` |
| `23514` | Нарушение `CHECK` (приоритет, даты, пустой текст, `allocation_pct 5..100`, согласованность дат этапа) | `422` |
| `P0002` | `no_data_found` (спринт / этап / пакет импорта не найден в хранимой функции) | `404` |
| `40001` | `serialization_failure` (конфликт при уровне `SERIALIZABLE`) | Повтор транзакции (retry до 3 раз), иначе `409` |

---

## 5. Аналитические запросы и отчёты

- `db/queries/queries.sql` — 10 операционных запросов (параметры `:today`, `:project`).
- `db/queries/reports.sql` — 4 комплексных многоэтапных отчёта (параметр `:today`):
  1. **Отчёт 1** — Риски срыва сроков действующих проектов.
  2. **Отчёт 2** — Исполнение договоров: план/факт по бюджету часов, скорость и прогноз завершения.
  3. **Отчёт 3** — P&L и маржинальность договоров (`contract_amount`, `invoiced_amount`, `paid_amount`, `fact_hours`, `fact_cost`, `forecast_hours`, `forecast_cost`, `gross_profit`, `margin_pct`, `effective_rate`, `verdict`).
  4. **Отчёт 4** — Утилизация и ресурсная ёмкость студии (`Billable Utilization`: `billable_hours`, `internal_hours`, `billable_pct`, `active_allocation_pct`, `free_capacity_pct`, `billable_share_pct`, `role_billable_rank`, `studio_rank`).

---

## 6. Эталонные значения на контрольном наборе (`SEED_DEMO=0`, `today = 2026-11-14`)

Используются для автотестов `tests/test_analytics.py` и `tests/test_imports.py` (Т8.4 — сверка ≥ 3 аналитических запросов на контрольных данных).

### 6.1. Исторические ставки `employee_rate_on(user_id, date)`
- `employee_rate_on(3, '2026-03-10')` = **`1800.00`**, `employee_rate_on(3, '2026-09-15')` = **`2200.00`**
- `employee_rate_on(10, '2026-07-27')` = **`2400.00`**, `employee_rate_on(10, '2026-09-01')` = **`2800.00`**

### 6.2. Отчёт 2 — Исполнение договоров (план/факт)
| `code` | `budget_hours` | `fact_hours` | `accuracy` | `forecast_hours` | `budget_pct` | `verdict` |
|---|---:|---:|---:|---:|---:|---|
| `SHOP` | 700.0 | 201.0 | 1.16 | 263.0 | 37.6 | нет данных о скорости |
| `MOB` | 600.0 | 54.0 | 1.05 | 110.2 | 18.4 | нет данных о скорости |
| `COR` | 160.0 | 52.5 | 1.14 | 52.5 | 32.8 | закрыт |
| `CRM` | 800.0 | 0 | `NULL` | 0.0 | 0.0 | нет данных о скорости |
| `BOT` | 240.0 | 0 | `NULL` | 0.0 | 0.0 | нет данных о скорости |

### 6.3. Отчёт 3 и `v_contract_pnl` — P&L и маржинальность договоров
| `code` | `contract_amount` | `invoiced_amount` | `paid_amount` | `fact_hours` | `fact_cost` | `forecast_hours` | `forecast_cost` | `gross_profit` | `margin_pct` | `effective_rate` | `verdict` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `SHOP` | 2100000.00 | 1400000.00 | 700000.00 | 201.0 | 462800.00 | 263.0 | 605593.93 | 1494406.07 | 71.2 | 7984 | прибыльный |
| `COR` | 450000.00 | 450000.00 | 450000.00 | 52.5 | 93300.00 | 52.5 | 93300.00 | 356700.00 | 79.3 | 8571 | прибыльный |
| `MOB` | 1800000.00 | 600000.00 | 600000.00 | 54.0 | 107300.00 | 110.2 | 218935.35 | 1581064.65 | 87.8 | 16337 | прибыльный |
| `BOT` | 600000.00 | 0 | 0 | 0.0 | 0.00 | 0.0 | 0.00 | 600000.00 | 100.0 | `NULL` | нет списаний |
| `CRM` | 2400000.00 | 0 | 0 | 0.0 | 0.00 | 0.0 | 0.00 | 2400000.00 | 100.0 | `NULL` | нет списаний |

### 6.4. Отчёт 4 — Утилизация и ресурсная ёмкость студии (выборка ключевых строк)
Всего 12 строк (суммарно `billable_hours = 307.5`, `internal_hours = 60.0`):

| `user_id` | `full_name` | `main_role` | `active_allocation_pct` | `free_capacity_pct` | `billable_hours` | `internal_hours` | `billable_pct` | `total_cost` | `billable_share_pct` | `studio_rank` |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 10 | Николаев Дмитрий | manager | 80 | 20 | 104.0 | 0 | 100.0 | 268800.00 | 33.8 | 1 |
| 12 | Фёдоров Максим | developer | 100 | 0 | 67.0 | 0 | 100.0 | 134000.00 | 21.8 | 2 |
| 3 | Сидоров Пётр | developer | 100 | 0 | 62.5 | 0 | 100.0 | 126100.00 | 20.3 | 3 |
| 4 | Кузнецова Мария | tester | 80 | 20 | 25.0 | 0 | 100.0 | 37500.00 | 8.1 | 4 |
| 14 | Лебедев Артём | developer | 100 | 0 | 12.0 | 20.0 | 37.5 | 64000.00 | 3.9 | 6 |
| 11 | Орлова Екатерина | manager | 80 | 20 | 0 | 16.0 | 0.0 | 32000.00 | 0.0 | 9 |
| 16 | Павлов Игорь | developer | 80 | 20 | 0 | 16.0 | 0.0 | 35200.00 | 0.0 | 9 |
| 17 | Захарова Юлия | tester | 80 | 20 | 0 | 8.0 | 0.0 | 12000.00 | 0.0 | 11 |

### 6.5. Пакетный импорт CSV (`import_tasks`)
- **`db/import/tasks_control_sample.csv`** (на контрольном наборе `SEED_DEMO=0` и `SEED_DEMO=1`): `import_tasks(batch_id)` возвращает **`loaded = 4`**, **`rejected = 8`** (проверяются все ветки валидации: неизвестный проект, пустое название, некорректная оценка/приоритет/дата, неизвестный исполнитель, исполнитель не из команды проекта, дубликат названия).
- **`db/import/tasks_sample.csv`** (на полном наборе `SEED_DEMO=1` с проектом `BILL`): `import_tasks(batch_id)` возвращает **`loaded = 5`**, **`rejected = 7`** (причины в `import_task_rows.error` для строк 7–13).

---

## 7. Распределение бизнес-логики между СУБД и приложением (Т4.5)

Система спроектирована по принципу **Database-Centric Architecture**: инварианты предметной области обеспечиваются самой СУБД PostgreSQL и не дублируются предварительными `SELECT`-проверками в Python-коде. Это исключает расхождение правил при доступе из разных клиентов (API, фоновые воркеры, `psql`-импорт) и устраняет состояния гонки (`TOCTOU`) между проверкой и записью.

| Зона ответственности | Уровень СУБД (`PostgreSQL 16`) | Уровень приложения (`FastAPI + psycopg 3`) |
|---|---|---|
| **Структурная и ссылочная целостность** | Типы данных, `NOT NULL`, `UNIQUE`, `CHECK`, составные `FOREIGN KEY` (`tasks → project_members`, `tasks → sprints`, `contracts → projects`), запрет пересечения интервалов `EXCLUDE USING gist` (`sprints`, `employee_rates`). | Не дублирует проверки уникальности и FK в Python; перехватывает `23505`, `23503`, `23514`, `23P01` и преобразует в структурированный HTTP-ответ (`409` / `422`). |
| **Бизнес-инварианты и конечные автоматы** | Триггеры и хранимые функции с кодами `PM001`–`PM010`: граф статусов задач (`PM001`, `PM002`), состояние и ёмкость спринтов (`PM003`, `PM004`), правила договоров и актов (`PM005`, `PM008`, `PM009`), суточный лимит 24 ч и допуск к списанию (`PM006`, `PM007`), лимит 100 % аллокации по активным проектам (`PM010`). | Передаёт команды (`INSERT`/`UPDATE` или вызов `create_project`, `close_sprint`, `advance_milestone_status`, `import_tasks`) и транслирует `PM001`–`PM010` и `P0002` в единый JSON-формат `ErrorResponse`. |
| **Конкурентный доступ и атомарность** | Строчные блокировки в триггерах (`FOR UPDATE` на `sprints` и `contracts`, `FOR SHARE` на `projects` + `FOR NO KEY UPDATE` на `users`) в фиксированном порядке для предотвращения дедлоков; выполнение многошаговых операций внутри одной транзакции. | Управляет границами транзакции «один HTTP-запрос = одна транзакция» (`get_tx` с автоматическим `ROLLBACK` при любом исключении) и выполняет повтор (`run_in_tx`, до 3 попыток) при `40001 serialization_failure`. |
| **Права доступа и аудит** | Роль минимальных привилегий `pm_app`: запрет прямой записи в `audit_log` и `task_status_history` (пишут только триггеры `SECURITY DEFINER`), запрет `DELETE` финансовых фактов (`worklogs`, `contract_milestones`) и защита суммы/дат этапов (`017`). | Подключается исключительно под `pm_app`, пробрасывает `X-User-Id` в локальную настройку транзакции `set_config('app.user_id', ..., true)`. |
| **Валидация транспорта, пагинация и сериализация** | Хранит и вычисляет витрины (`v_task_cards`, `v_sprint_load`, `v_contract_pnl`, `mv_project_stats`) и аналитические запросы. | Валидирует HTTP/JSON-схемы через Pydantic (`extra="forbid"`, типы, границы `limit`/`offset`), разбирает multipart CSV перед пакетной вставкой, защищает динамический `ORDER BY` белым списком колонок (`INVALID_SORT`) и формирует OpenAPI/Swagger. |
