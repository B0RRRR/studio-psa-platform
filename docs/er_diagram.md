# ER-диаграмма и проектирование модели данных (PSA IT-студии)

Схема БД спроектирована для платформы контроля рентабельности и ресурсной ёмкости IT-студии (PostgreSQL 16, миграции `001`–`017`).
Содержит **14 содержательных предметных таблиц** (при минимальном требовании ТЗ ≥ 8) и **3 служебные таблицы** (`audit_log`, `import_batches`, `import_task_rows`, плюс `schema_migrations`).

## 1. ER-диаграмма

```mermaid
erDiagram
    users {
        serial user_id PK
        varchar full_name
        varchar email UK
        timestamp created_at
    }

    customers {
        serial customer_id PK
        varchar name UK
        varchar contact_name
        varchar email
    }

    projects {
        serial project_id PK
        varchar name UK
        varchar code UK
        text description
        int owner_id FK
        int customer_id FK "NULL = R&D"
        varchar status "planned|active|completed|cancelled"
        date start_date
        date end_date
    }

    project_members {
        int project_id PK,FK
        int user_id PK,FK
        varchar role "manager|developer|tester|analyst"
        date joined_at
        smallint allocation_pct "5..100, active sum <= 100"
    }

    contracts {
        int project_id PK,FK "1:1 to projects"
        int customer_id FK "composite FK (project_id, customer_id)"
        varchar number UK
        date signed_on
        numeric amount
        numeric budget_hours
    }

    contract_milestones {
        serial milestone_id PK
        int project_id FK
        varchar title
        numeric amount
        date due_date
        varchar status "planned|invoiced|paid"
        timestamp invoiced_at
        timestamp paid_at
    }

    employee_rates {
        serial rate_id PK
        int user_id FK
        numeric hourly_cost
        date valid_from
        date valid_to "NULL = current"
    }

    sprints {
        serial sprint_id PK
        int project_id FK
        smallint number
        varchar goal
        date start_date
        date end_date
        numeric capacity_hours
        varchar status "planned|active|closed"
    }

    tasks {
        serial task_id PK
        int project_id FK
        int assignee_id FK "composite FK to project_members"
        int sprint_id FK "composite FK to sprints"
        varchar title
        text description
        varchar status "todo|in_progress|review|done"
        smallint priority "1..5"
        numeric estimate_hours
        timestamp created_at
        date due_date
        timestamp completed_at
    }

    task_status_history {
        bigserial history_id PK
        int task_id FK
        varchar old_status
        varchar new_status
        timestamp changed_at
        int changed_by FK
    }

    worklogs {
        serial worklog_id PK
        int task_id FK
        int user_id FK
        date work_date
        numeric hours "0..24, daily sum <= 24"
        varchar note
        timestamp created_at
    }

    comments {
        serial comment_id PK
        int task_id FK
        int author_id FK
        text body
        timestamp created_at
    }

    marks {
        serial mark_id PK
        text name UK
        varchar color
    }

    marks_tasks {
        int mark_id PK,FK
        int task_id PK,FK
        timestamp date
    }

    audit_log {
        bigserial audit_id PK
        text table_name
        varchar operation
        text row_key
        timestamp changed_at
        text db_user
        int app_user_id
        jsonb old_data
        jsonb new_data
    }

    import_batches {
        serial batch_id PK
        text file_name
        timestamp created_at
        varchar status "new|done|failed"
        int loaded
        int rejected
        text error
    }

    import_task_rows {
        int batch_id PK,FK
        int line_no PK
        text project_code
        text title
        text error
        int task_id
    }

    customers ||--o{ projects : "заказывает (1:M)"
    users ||--o{ projects : "владеет (1:M)"
    projects ||--o| contracts : "оформлен договором (1:1)"
    contracts ||--o{ contract_milestones : "этапы оплаты (1:M)"
    users ||--o{ employee_rates : "история ставок (1:M)"
    projects ||--o{ project_members : "команда (M:N)"
    users ||--o{ project_members : "участвует (M:N)"
    projects ||--o{ sprints : "итерации (1:M)"
    projects ||--o{ tasks : "включает (1:M)"
    sprints ||--o{ tasks : "план спринта (1:M)"
    project_members ||--o{ tasks : "исполняет (1:M)"
    tasks ||--o{ task_status_history : "переходы статусов (1:M)"
    users ||--o{ task_status_history : "изменил (1:M)"
    tasks ||--o{ worklogs : "списания часов (1:M)"
    users ||--o{ worklogs : "списал (1:M)"
    tasks ||--o{ comments : "обсуждение (1:M)"
    users ||--o{ comments : "автор (1:M)"
    marks ||--o{ marks_tasks : "метки (M:N)"
    tasks ||--o{ marks_tasks : "помечена (M:N)"
    import_batches ||--o{ import_task_rows : "строки CSV (1:M)"
```

## 2. Типы связей в модели

| Тип | Примеры в схеме | Реализация |
|---|---|---|
| **1 : 1** | `projects` ↔ `contracts` | `contracts.project_id` одновременно PK и FK на `projects(project_id)` (через составной FK `(project_id, customer_id)`) |
| **1 : M** | `customers → projects`, `contracts → contract_milestones`, `users → employee_rates`, `projects → sprints`, `tasks → worklogs`, `tasks → comments`, `tasks → task_status_history` | Внешние ключи на дочерних таблицах |
| **M : N** | `projects ↔ users` (`project_members` с атрибутами `role`, `joined_at`, `allocation_pct`), `tasks ↔ marks` (`marks_tasks` с `date`) | Таблицы-связки с составным PK |

## 3. Нормализация, функциональные зависимости и обоснованная денормализация

Все основные отношения приведены к **3НФ** (отсутствуют повторяющиеся группы, частичные и транзитивные зависимости неключевых атрибутов):

- `users`: `user_id → full_name, email, created_at` (`email` — альтернативный ключ).
- `customers`: `customer_id → name, contact_name, email` (`name` — альтернативный ключ).
- `projects`: `project_id → name, code, description, owner_id, customer_id, status, start_date, end_date` (`name`, `code` — альтернативные ключи).
- `project_members`: `(project_id, user_id) → role, joined_at, allocation_pct`.
- `employee_rates`: `rate_id → user_id, hourly_cost, valid_from, valid_to`; инвариант непересечения периодов одного сотрудника обеспечивается ограничением `EXCLUDE USING gist`.
- `contracts`: `project_id → customer_id, number, signed_on, amount, budget_hours`.
- `contract_milestones`: `milestone_id → project_id, title, amount, due_date, status, invoiced_at, paid_at`.
- `sprints`: `sprint_id → project_id, number, goal, start_date, end_date, capacity_hours, status` (`(project_id, number)` — альтернативный ключ).
- `tasks`: `task_id → project_id, assignee_id, sprint_id, title, description, status, priority, estimate_hours, created_at, due_date, completed_at` (`(project_id, title)` — альтернативный ключ).
- `worklogs`: `worklog_id → task_id, user_id, work_date, hours, note, created_at` (`(task_id, user_id, work_date)` — альтернативный ключ).

**Обоснованная денормализация:**
1. **`contracts.customer_id`** намеренно дублирует `projects.customer_id`: составной внешний ключ `FOREIGN KEY (project_id, customer_id) REFERENCES projects (project_id, customer_id) ON DELETE RESTRICT ON UPDATE CASCADE` гарантирует на уровне СУБД (без триггеров), что договор всегда заключён именно с заказчиком проекта, а проект с договором нельзя превратить во внутренний (`customer_id NOT NULL`).
2. **`mv_project_stats`** — материализованное представление агрегатов по проектам и времени цикла (обновляется конкурентно функцией `refresh_project_stats()` без блокировки читателей).

## 4. Обоснование действий `ON DELETE` и `ON UPDATE`

| Внешний ключ | Действие | Бизнес-обоснование |
|---|---|---|
| `projects.owner_id → users` | `ON DELETE RESTRICT` | Нельзя удалить сотрудника, пока он является владельцем проекта |
| `projects.customer_id → customers` | `ON DELETE RESTRICT` | Нельзя удалить заказчика, у которого есть проекты |
| `contracts.(project_id, customer_id) → projects` | `ON DELETE RESTRICT ON UPDATE CASCADE` | Нельзя удалить проект с договором; при смене заказчика у проекта он синхронно обновляется в договоре |
| `contract_milestones.project_id → contracts` | `ON DELETE RESTRICT` | Нельзя удалить договор, по которому заведены этапы/акты оплаты |
| `employee_rates.user_id → users` | `ON DELETE CASCADE` | История ставок не имеет смысла без карточки сотрудника |
| `project_members.project_id → projects` | `ON DELETE CASCADE` | Состав команды удаляется вместе с проектом |
| `project_members.user_id → users` | `ON DELETE CASCADE` | Членство удаляется вместе с пользователем (если у него нет списаний/комментариев) |
| `tasks.(project_id, assignee_id) → project_members` | `ON DELETE SET NULL (assignee_id)` | При исключении участника из проекта задачи сохраняются и становятся неназначенными |
| `tasks.(sprint_id, project_id) → sprints` | `ON DELETE SET NULL (sprint_id)` | При удалении спринта задачи возвращаются в бэклог, а не теряются |
| `worklogs.user_id → users` | `ON DELETE RESTRICT` | Факт списанных часов и себестоимости не должен теряться при удалении сотрудника |
| `worklogs.task_id → tasks` | `ON DELETE CASCADE` | Трудозатраты задачи принадлежат задаче |
| `comments.author_id → users` | `ON DELETE RESTRICT` | История обсуждений не теряет авторство |
| `marks_tasks.mark_id → marks` | `ON DELETE RESTRICT` | Нельзя удалить метку, пока она назначена задачам |
| `task_status_history.changed_by → users` | `ON DELETE SET NULL` | История переходов сохраняется даже при удалении инициатора |

## 5. Нетривиальные бизнес-ограничения (в СУБД)

1. Непересечение периодов спринтов проекта (`EXCLUDE USING gist`) + не более одного активного спринта (`uq_sprints_one_active`).
2. Непересечение периодов ставок себестоимости сотрудника (`excl_rates_overlap`, `EXCLUDE USING gist`).
3. Составные FK, гарантирующие, что исполнитель задачи — участник её проекта, спринт задачи принадлежит её проекту, а договор заключён с заказчиком проекта.
4. Серверные триггеры с защитой от гонок (`FOR UPDATE` / `FOR NO KEY UPDATE` / `FOR SHARE`): жизненный цикл задач (`PM001`, `PM002`), ёмкость спринта (`PM003`, `PM004`), суточный лимит 24 ч (`PM006`, `PM007`), лимит суммы и жизненный цикл этапов договора (`PM008`, `PM009`), лимит 100 % аллокации по активным проектам с кросс-табличной сериализацией `projects → users` (`PM010`, миграция `017`).

## 6. Обоснование выбора методики моделирования

Для предметной области PSA-платформы выбрана **классическая реляционная методика (ER-моделирование + нормализация до 3НФ с контролируемой денормализацией производных витрин)** по следующим причинам:

1. **OLTP-нагрузка со строгими инвариантами целостности.** Система одновременно обслуживает операционные транзакции (планирование спринтов, переходы задач, списания часов, выставление и оплату актов, распределение аллокации сотрудников) и управленческую аналитику. В 3НФ каждый факт хранится ровно в одном месте, что позволяет декларативно защитить данные составными внешними ключами (`tasks → project_members`, `tasks → sprints`, `contracts → projects`), ограничениями `EXCLUDE USING gist` и строчными блокировками без аномалий обновления.
2. **Почему не выбраны Data Vault и Anchor Modeling.** Эти методики ориентированы на корпоративные хранилища данных (DWH) со множеством нестабильных внешних источников и полной историзацией каждого атрибута в отдельных таблицах-сателлитах. В операционной PSA-системе разбиение сущностей на хабы, линки и сателлиты резко усложнило бы проверку синхронных транзакционных ограничений (`PM001`–`PM010`), увеличило число соединений (`JOIN`) в карточках задач и спринтов и замедлило короткие OLTP-запросы. Точечная историзация там, где она действительно требуется бизнесом, реализована естественными сущностями в 3НФ: `employee_rates` (интервалы ставок с `EXCLUDE`), `task_status_history` (журнал статусов) и `audit_log` (`jsonb`-аудит).
3. **Почему не выбрана схема «звезда» / «снежинка» (Kimball) как основная модель.** Многомерные схемы оптимальны для пакетного чтения в BI-витринах, но плохо подходят для конкурентной записи и каскадных ограничений внешнего ключа. Вместо денормализации базовых таблиц аналитический слой вынесен в представления (`v_task_cards`, `v_sprint_load`, `v_contract_pnl`) и конкурентно обновляемое материализованное представление `mv_project_stats` (`REFRESH MATERIALIZED VIEW CONCURRENTLY`).
