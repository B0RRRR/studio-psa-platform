# Паспорт производных данных: `mv_project_stats`

Документ — паспорт материализованного представления `mv_project_stats` (Т3.9 / М3.4 методички): состав, источник данных, механизм и допустимая задержка обновления, контроль устаревания и расхождений, поведение при сбоях.

Объекты, на которые ссылается документ: миграция `db/migrations/008_views.sql` (определение `mv_project_stats`, индекс `uq_mv_project_stats`, функция `refresh_project_stats()`), роутер `api/app/routers/project_stats.py`, закрытие спринта в `api/app/routers/sprints.py`, сервис `refresher` в `docker-compose.yml`, переменная `STATS_REFRESH_SEC` в `.env.example`.

---

## 1. Назначение и состав

`mv_project_stats` — сводка по **всем** проектам (одна строка на проект) для управленческого дашборда планирования. Строка создаётся из `projects` с `LEFT JOIN` к агрегатам задач, договорам и истории статусов, поэтому проект без задач присутствует с нулевыми показателями.

| Колонка | Тип и смысл |
|---|---|
| `project_id` | Идентификатор проекта (ключ строки, уникальный индекс `uq_mv_project_stats`). |
| `code` | Код проекта (`projects.code`). |
| `name` | Название проекта (`projects.name`). |
| `status` | Статус проекта (`projects.status`): `planned`, `active`, `completed`, `cancelled`. |
| `tasks_total` | Количество задач проекта, всех статусов. `0`, если задач нет. |
| `tasks_done` | Количество задач в статусе `done`. |
| `tasks_overdue` | Количество незавершённых задач (статус `<> 'done'`) с `due_date < CURRENT_DATE`. Зависит от текущей даты. |
| `hours_planned` | Сумма `tasks.estimate_hours` по всем задачам проекта. |
| `hours_done` | Сумма `tasks.estimate_hours` по задачам в статусе `done`. |
| `budget_hours` | Бюджет часов договора проекта (`contracts.budget_hours`). `NULL`, если договора нет. |
| `budget_planned_pct` | Процент освоения бюджета планом: `100 * hours_planned / budget_hours`, округление до 0.1. `NULL`, если договора нет. |
| `avg_cycle_days` | Средний цикл выполнения завершённых задач, дней: от первого перехода в `in_progress` (`task_status_history`) до `tasks.completed_at`, округление до 0.1. `NULL`, если завершённых задач нет. |
| `refreshed_at` | Момент формирования снимка: `now()::timestamp(0)`, то есть время **начала транзакции**, в которой выполнялось обновление, в часовом поясе сеанса БД, с точностью до секунды. При обновлении после закрытия спринта это время начала запроса на закрытие. |

---

## 2. Источник истины

| Уровень | Объекты | Роль |
|---|---|---|
| Базовые таблицы (источник истины) | `projects`, `tasks`, `task_status_history`, `contracts` | Хранят факты. Все бизнес-правила (PM001–PM010) и числа, влияющие на решения, считаются из них. |
| Производное представление | `mv_project_stats` | Снимок агрегатов. **Никто не пишет в него напрямую**: владелец — служебная роль миграций, `pm_app` имеет только `SELECT` (`db/migrations/010_app_role.sql`). |
| Потребитель | API: `GET /api/reports/project-stats` | Приложение читает снимок **только** через этот эндпоинт. Фильтрация, сортировка и пагинация выполняются над `mv_project_stats`. |

Снимок не используется в ограничениях, триггерах и расчётах денег или сроков (см. раздел 4).

---

## 3. Механизм обновления

| Кто | Когда | Почему |
|---|---|---|
| API: `POST /api/sprints/{sprint_id}/close` | Сразу после `close_sprint` **в той же транзакции**. Возвращает поле `stats_refreshed_at`. | Закрытие спринта меняет агрегаты задач и статусы спринта. Если закрытие не удалось (`PM003`, `PM004`, `P0002`), откатывается и обновление сводки: снимок остаётся согласованным с базой. |
| API: `POST /api/reports/project-stats/refresh` | Вручную, по запросу. | После массовых изменений (например, будущий импорт задач) и для демонстраций. Возвращает `refreshed_at`. |
| Сервис Docker `refresher` | Каждые `STATS_REFRESH_SEC` секунд (по умолчанию `300`). | Подхватывает все прочие изменения (CRUD задач, переходы статусов) и **зависимость от даты**: `tasks_overdue` использует `CURRENT_DATE`, поэтому значения устаревают в полночь даже без изменения данных. |

### Как обновляется снимок

- Обновление выполняет функция `refresh_project_stats()` (`SECURITY DEFINER`, `SET search_path = public, pg_temp`). Внутри: `REFRESH MATERIALIZED VIEW CONCURRENTLY mv_project_stats`.
- `CONCURRENTLY` не блокирует читателей: пока идёт пересчёт, `GET /api/reports/project-stats` отдаёт прежний снимок.
- Требование `CONCURRENTLY`: уникальный индекс `uq_mv_project_stats` по `project_id`. Без него обновление завершится ошибкой.
- Обновление пересчитывает сводку по **всем** проектам и до конца своей транзакции держит на матview блокировку `EXCLUSIVE`: читатели не ждут, но параллельные обновления (другое закрытие спринта, ручной вызов, сервис `refresher`) выполняются по очереди. При закрытии спринта это значит, что ошибка или долгий пересчёт сводки откатывает или задерживает и само закрытие; на объёме учебной базы пересчёт занимает доли секунды.
- Роли `pm_app` нужно только право `EXECUTE` на функцию. Явного `GRANT EXECUTE` для неё в миграциях нет: действует право по умолчанию (`EXECUTE` для `PUBLIC`), а матрица прав в `docs/db_contract.md` (раздел 1) задаёт `EXECUTE` для всех функций `public.*`. Право `SECURITY DEFINER` даёт функции доступ к самой матview, на запись в которую у `pm_app` прав нет.

---

## 4. Допустимая задержка

- **Допустимая задержка: не более `STATS_REFRESH_SEC` секунд (по умолчанию 300 с = 5 минут)**, без учёта ручного обновления и закрытия спринта, которые дают более свежий снимок.
- Обоснование: сводка — **управленческий дашборд для планирования**. Она не участвует в денежных операциях, в начислениях и не проверяет ограничения. Числа, которые используются в бизнес-правилах (лимиты часов, ёмкость спринта, статусы, бюджет договора), всегда считаются из базовых таблиц триггерами, а не из `mv_project_stats`. Задержка до 5 минут на планирование допустима; для точного значения здесь и сейчас можно вызвать `POST /api/reports/project-stats/refresh` или читать базовые таблицы.

---

## 5. Обнаружение устаревания и расхождения

### 5.1. Устаревание через API

`GET /api/reports/project-stats` возвращает два поля, относящихся к снимку:

| Поле | Смысл |
|---|---|
| `refreshed_at` | Момент последнего обновления снимка (максимум по строкам). |
| `staleness_seconds` | Возраст снимка в секундах (`localtimestamp - refreshed_at`, не меньше 0). |

Если `staleness_seconds` превышает `STATS_REFRESH_SEC` (с запасом на интервал опроса), сервис обновления не работает — см. раздел 6.

### 5.2. Сверка снимка с живыми агрегатами

Запрос сравнивает колонки снимка с агрегатами, посчитанными напрямую по `tasks`, и возвращает проекты, где значения расходятся. Запускается под `pm_app` или под владельцем БД:

```sql
WITH live AS (
    SELECT project_id,
           count(*)                                                       AS tasks_total,
           count(*) FILTER (WHERE status = 'done')                        AS tasks_done,
           count(*) FILTER (WHERE status <> 'done' AND due_date < CURRENT_DATE) AS tasks_overdue,
           COALESCE(sum(estimate_hours), 0)                               AS hours_planned,
           COALESCE(sum(estimate_hours) FILTER (WHERE status = 'done'), 0) AS hours_done
    FROM tasks
    GROUP BY project_id
)
SELECT COALESCE(m.project_id, live.project_id) AS project_id,
       m.tasks_total,      COALESCE(live.tasks_total, 0)    AS live_tasks_total,
       m.tasks_done,       COALESCE(live.tasks_done, 0)     AS live_tasks_done,
       m.tasks_overdue,    COALESCE(live.tasks_overdue, 0)  AS live_tasks_overdue,
       m.hours_planned,    COALESCE(live.hours_planned, 0)  AS live_hours_planned,
       m.hours_done,       COALESCE(live.hours_done, 0)     AS live_hours_done
FROM mv_project_stats m
FULL JOIN live ON live.project_id = m.project_id
WHERE m.tasks_total    IS DISTINCT FROM COALESCE(live.tasks_total, 0)
   OR m.tasks_done     IS DISTINCT FROM COALESCE(live.tasks_done, 0)
   OR m.tasks_overdue  IS DISTINCT FROM COALESCE(live.tasks_overdue, 0)
   OR m.hours_planned  IS DISTINCT FROM COALESCE(live.hours_planned, 0)
   OR m.hours_done     IS DISTINCT FROM COALESCE(live.hours_done, 0);
```

- Пустой результат: снимок согласован с задачами.
- Непустой результат без ошибок: снимок устарел. Сначала вызовите `POST /api/reports/project-stats/refresh`, затем повторите сверку. Расхождение, сохраняющееся после обновления, — дефект, его нужно разбирать.
- Колонки `budget_hours`, `budget_planned_pct`, `avg_cycle_days` сверкой не покрываются: они зависят от договоров и истории статусов, а не только от `tasks`.

### 5.3. Автотест сверки

Тест `test_close_sprint_moves_unfinished_and_refreshes_stats` в `tests/test_scenarios.py` после закрытия спринта выполняет запрос сверки из п. 5.2, ограниченный своим проектом, и проверяет, что расхождений нет, а `refreshed_at` в `GET /api/reports/project-stats` не раньше `stats_refreshed_at` из ответа на закрытие.

---

## 6. Что происходит при сбое

- Сервис `refresher` при ошибке пишет в лог строку `refresh failed` и повторяет попытку в следующем цикле через `STATS_REFRESH_SEC` секунд. Цикл не останавливается.
- Ошибка закрытия спринта откатывает и закрытие, и обновление сводки (одна транзакция), поэтому расхождения от этого не возникают.
- API продолжает отдавать последний успешный снимок. Поле `staleness_seconds` растёт, а `refreshed_at` остаётся прежним. Это штатный деградированный режим, ошибки для клиента не возникает.
- Для проверки работы сервиса смотрите логи: `docker compose logs --tail=20 refresher`. Для восстановления после устранения причины достаточно дождаться следующего цикла или вызвать ручное обновление.
