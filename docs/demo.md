# Сценарий демонстрации системы на защите

Сценарий рассчитан на ~15 минут. Основной инструмент показа — Swagger UI (`http://localhost:8000/docs`, кнопка **Try it out**). Под каждым шагом с записью дана строка для PowerShell (`Invoke-RestMethod`), на случай если нужно повторить запрос из консоли Windows.

Все числа в документе получены на **свежем контрольном наборе** (`SEED_DEMO=0`) на дату `2026-12-14`. Значения, зависящие от даты (просроченные задачи, `staleness_seconds`, `refreshed_at`), на другой день будут другими.

Установка и запуск системы подробно описаны в [README.md](../README.md). Ниже только то, что нужно для показа.

---

## 0. Подготовка

### 0.1. Запуск

1. В файле `.env` (рядом с `docker-compose.yml`) задать `PGPASSWORD`, `APP_DB_PASSWORD` и `SEED_DEMO=0`. Переменная `SEED_DEMO=0` отключает демонстрационный набор (`db/seed/demo.sql`) и оставляет только контрольный набор (`db/seed/control*.sql`), на котором посчитаны все числа ниже.
2. Запустить контейнеры:
   ```powershell
   docker compose up -d --build
   ```
   Скрипты инициализации (`db/init.sh`) выполняются только на **пустом** томе БД. Если БД уже создавалась с другим `SEED_DEMO`, пересоздайте том: `docker compose down -v`, затем `docker compose up -d --build`.
3. Проверить готовность:
   - `http://localhost:8000/health` → `{"status":"ok", ...}`;
   - `http://localhost:8000/docs` → открывается Swagger UI.

### 0.2. Заголовок `X-User-Id`

Заголовок `X-User-Id` передаёт идентификатор пользователя, от имени которого выполняется запрос. Это **не аутентификация**: API не проверяет пароль и не выдаёт токенов. Значение записывается в БД (`set_config('app.user_id', ...)`) и попадает в `audit_log` и `task_status_history` (поле `changed_by`). В Swagger UI поле `X-User-Id` есть у каждого запроса с записью: введите его в блоке **Parameters**.

Полезные идентификаторы контрольного набора: `1` — Иванов Иван (руководитель проекта MOB), `3` — Сидоров Пётр (разработчик MOB и SHOP), `4` — Кузнецова Мария (тестировщик MOB).

### 0.3. Правила для записей (важно перед показом)

- Шаги 2–8 содержат **необратимые записи**. Выполняйте их **по порядку и один раз** на свежей БД. Повторный прогон даст другие результаты (например, `409` на email или номер договора, `409 PM003` на уже закрытом спринте).
- Ошибочные запросы (`409`, `422`) откатываются целиком и БД не меняют. Их можно повторять.
- Для чистого повторного прогона пересоздайте том БД (см. 0.1).
- Не запускайте автотесты (`docker compose run --rm tests`) на этой базе до показа: тесты добавляют свои данные, и числа ниже перестанут совпадать. Если тесты уже запускались, пересоздайте том.
- В шаге 6 дата списания `2026-12-10` должна быть не позже даты защиты и не раньше `2026-09-12` (дата создания задачи MOB-2). Если защита проходит раньше `2026-12-10`, замените дату в запросах 6a–6c на сегодняшнюю.
- В PowerShell-строках используются только латинские значения: Windows PowerShell 5.1 может испортить кириллицу в теле запроса, если кодировка консоли не UTF-8. Кириллица в ответах (`author_name`, тексты ошибок в `detail`) в 5.1 тоже может отображаться искажённо. Для таких шагов используйте Swagger или PowerShell 7. В Swagger кириллица работает.
- PowerShell сворачивает вложенные объекты ответа в строку вида `@{project_id=10; ...}`. Чтобы увидеть ответ целиком (команда, договор, история статусов), добавьте в конец команды `| ConvertTo-Json -Depth 10`.
- Ошибки в PowerShell приходят как исключение. Тело ответа можно увидеть так:
  ```powershell
  try {
    Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/tasks/3/transition -Headers @{'X-User-Id'='3'} -ContentType 'application/json' -Body '{"status":"done"}'
  } catch {
    $_.ErrorDetails.Message | ConvertFrom-Json
  }
  ```
  Код HTTP: `$_.Exception.Response.StatusCode.value__` (Windows PowerShell 5.1) или `$_.Exception.StatusCode.value__` (PowerShell 7). Для показа кодов ошибок надёжнее использовать Swagger. Если вместо тела ошибки PowerShell пишет, что не удаётся подключиться, значит API не запущен: проверьте `docker compose ps`.

---

## 1. Данные и коллекции (Т7.1 / Т7.5), около 2 минут

**Цель:** показать список проектов и задачи с фильтрами, сортировкой и пагинацией.

Все значения ниже получены **до шага 2**. Это состояние свежего контрольного набора.

### 1a. Проекты

- **Запрос:** `GET /api/projects`
- **Ожидаемо:** `200`, `total = 8`. В списке: MOB, COR, CRM, PORT, SHOP, DATA, BOT, ROOM.
- **Показать:** поле `total` и коды проектов `code`.

```powershell
Invoke-RestMethod -Uri http://localhost:8000/api/projects
```

- **Запрос:** `GET /api/projects?status=active`
- **Ожидаемо:** `200`, `total = 3` (MOB, SHOP, DATA).

```powershell
Invoke-RestMethod -Uri 'http://localhost:8000/api/projects?status=active'
```

### 1b. Задачи с фильтрами

Общее число задач: `GET /api/tasks` → `200`, `total = 45`, в ответе 20 элементов (лимит по умолчанию).

| Запрос | Ожидаемо (`total`) | Что показать |
|---|---|---|
| `GET /api/tasks?project_code=SHOP` | `13` | фильтр по коду проекта |
| `GET /api/tasks?project_code=MOB&status=in_progress&status=review` | `3` (MOB-2, MOB-4, MOB-11) | несколько значений `status` (в Swagger добавьте второй элемент массива `status`) |
| `GET /api/tasks?status=todo&status=in_progress&assignee_id=3` | `4` (MOB-2, MOB-3, SHOP-35, SHOP-36) | комбинация фильтров через AND |
| `GET /api/tasks?overdue=true` | `19` | просроченные задачи; значение зависит от даты (на `2026-12-14`) |
| `GET /api/tasks?project_code=SHOP&overdue=true` | `4` (SHOP-24, SHOP-27, SHOP-34, SHOP-35) | сужение фильтра |
| `GET /api/tasks?unassigned=true` | `5` | задачи без исполнителя |
| `GET /api/tasks?q=push` | `1` (MOB-5) | поиск подстроки в названии |

Сортировка и пагинация:

- `GET /api/tasks?sort_by=priority&sort_dir=desc&limit=5` → `200`, `total = 45`. Первые элементы по порядку: COR-17 (приоритет 5), MOB-5 (4), SHOP-36 (4), COR-7 (3), COR-15 (3). При равном приоритете порядок по `task_id` по возрастанию.
- `GET /api/tasks?limit=5&offset=40` → `200`, `total = 45`, в ответе 5 элементов (DATA-44, DATA-45, ROOM-46, ROOM-47, ROOM-48). Показать, что `total` не меняется, а `offset` сдвигает выборку.

PowerShell:

```powershell
Invoke-RestMethod -Uri 'http://localhost:8000/api/tasks?project_code=SHOP&status=todo&status=in_progress'
Invoke-RestMethod -Uri 'http://localhost:8000/api/tasks?sort_by=priority&sort_dir=desc&limit=5'
```

### 1c. Ошибки чтения

- `GET /api/tasks?sort_by=bogus` → `422`, `code = INVALID_SORT`, в `hint` перечислены допустимые поля сортировки.
- `GET /api/tasks?due_from=2026-12-01&due_to=2026-11-01` → `422`, `code = INVALID_RANGE`.
- `GET /api/projects/999999` → `404`, `code = NOT_FOUND`.

---

## 2. CRUD с валидацией, около 2 минут

**Цель:** показать создание пользователя и три вида отказа: дубликат email, некорректный email, лишнее поле.

### 2a. Создание пользователя

- **Запрос:** `POST /api/users`, `X-User-Id: 1`

  ```json
  {"full_name": "Demo Presenter", "email": "demo.presenter@example.com"}
  ```

- **Ожидаемо:** `201`, в ответе `user_id = 18`. Показать `user_id` и `created_at`.

```powershell
Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/users -Headers @{'X-User-Id'='1'} -ContentType 'application/json' -Body '{"full_name":"Demo Presenter","email":"demo.presenter@example.com"}'
```

### 2b. Тот же email повторно

- **Запрос:** `POST /api/users` с тем же телом.
- **Ожидаемо:** `409`, `code = 23505`, `constraint = users_email_key`. Объяснить: уникальность email задана ограничением БД, а не кодом приложения.

```powershell
try { Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/users -Headers @{'X-User-Id'='1'} -ContentType 'application/json' -Body '{"full_name":"Demo Presenter","email":"demo.presenter@example.com"}' } catch { $_.ErrorDetails.Message | ConvertFrom-Json }
```

### 2c. Некорректный email

- **Запрос:** `POST /api/users`

  ```json
  {"full_name": "Demo Bad", "email": "demo.bad.example.com"}
  ```

- **Ожидаемо:** `422`, `code = 23514`, `constraint = chk_users_email`. Проверка формата выполняется CHECK-ограничением в БД.

```powershell
try { Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/users -Headers @{'X-User-Id'='1'} -ContentType 'application/json' -Body '{"full_name":"Demo Bad","email":"demo.bad.example.com"}' } catch { $_.ErrorDetails.Message | ConvertFrom-Json }
```

### 2d. Лишнее поле

- **Запрос:** `POST /api/users`

  ```json
  {"full_name": "Demo Extra", "email": "demo.extra@example.com", "role": "admin"}
  ```

- **Ожидаемо:** `422` от валидации схемы (Pydantic, `extra="forbid"`). В теле `detail[0].type = "extra_forbidden"`, `loc = ["body","role"]`. У этой ошибки нет поля `code`: это ошибка формата запроса, а не БД.

```powershell
try { Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/users -Headers @{'X-User-Id'='1'} -ContentType 'application/json' -Body '{"full_name":"Demo Extra","email":"demo.extra@example.com","role":"admin"}' } catch { $_.ErrorDetails.Message | ConvertFrom-Json }
```

---

## 3. Сценарий «проект с командой и договором», около 2 минут

**Цель:** одним запросом создать проект, команду и договор. Показать, что при ошибке в договоре проект тоже не создаётся.

### 3a. Успешное создание

- **Запрос:** `POST /api/projects/full`, `X-User-Id: 1`

  ```json
  {
    "name": "Defense demo project",
    "code": "DEFN",
    "owner_id": 1,
    "start_date": "2026-12-15",
    "end_date": "2027-03-31",
    "customer_id": 3,
    "description": "Demo for the defense",
    "members": [
      {"user_id": 15, "role": "developer"},
      {"user_id": 6, "role": "tester"}
    ],
    "contract": {
      "number": "DEF-2026-001",
      "signed_on": "2026-12-01",
      "amount": 500000.00,
      "budget_hours": 120.0
    }
  }
  ```

- **Ожидаемо:** `201`, в блоке `project`: `project_id = 10`, `status = planned`. В `members` три участника: Иванов (`manager`, `allocation_pct = 30`, добавлен автоматически как руководитель), Волкова (`tester`, 50), Григорьева (`developer`, 50). В `contract` номер `DEF-2026-001`, сумма `500000.00`.

```powershell
Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/projects/full -Headers @{'X-User-Id'='1'} -ContentType 'application/json' -Body '{"name":"Defense demo project","code":"DEFN","owner_id":1,"start_date":"2026-12-15","end_date":"2027-03-31","customer_id":3,"description":"Demo for the defense","members":[{"user_id":15,"role":"developer"},{"user_id":6,"role":"tester"}],"contract":{"number":"DEF-2026-001","signed_on":"2026-12-01","amount":500000.00,"budget_hours":120.0}}'
```

### 3b. Тот же договор повторно (откат)

- **Запрос:** `POST /api/projects/full`, `X-User-Id: 1`

  ```json
  {
    "name": "Duplicate contract attempt",
    "code": "DEFM",
    "owner_id": 1,
    "start_date": "2026-12-15",
    "customer_id": 3,
    "members": [{"user_id": 15, "role": "developer"}],
    "contract": {
      "number": "DEF-2026-001",
      "signed_on": "2026-12-01",
      "amount": 500000.00,
      "budget_hours": 120.0
    }
  }
  ```

- **Ожидаемо:** `409`, `code = 23505`, `constraint = contracts_number_key`. Проект с кодом `DEFM` сначала вставляется, затем падает вставка договора. Вся транзакция откатывается.
- **Проверка отката:** `GET /api/projects?q=DEFM` → `200`, `total = 0`. Для сравнения `GET /api/projects?q=DEFN` → `total = 1`.

```powershell
try { Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/projects/full -Headers @{'X-User-Id'='1'} -ContentType 'application/json' -Body '{"name":"Duplicate contract attempt","code":"DEFM","owner_id":1,"start_date":"2026-12-15","customer_id":3,"members":[{"user_id":15,"role":"developer"}],"contract":{"number":"DEF-2026-001","signed_on":"2026-12-01","amount":500000.00,"budget_hours":120.0}}' } catch { $_.ErrorDetails.Message | ConvertFrom-Json }
Invoke-RestMethod -Uri 'http://localhost:8000/api/projects?q=DEFM'
```

---

## 4. Сценарий «переход статуса с комментарием», около 2 минут

**Цель:** показать, что смена статуса и комментарий выполняются в одной транзакции. Задача MOB-3 (`task_id = 3`, todo, исполнитель Сидоров, `user_id = 3`).

Исходное состояние: `GET /api/tasks/3` → `status = todo`, `assignee_id = 3`.

### 4a. Пустой комментарий (откат)

- **Запрос:** `POST /api/tasks/3/transition`, `X-User-Id: 3`

  ```json
  {"status": "in_progress", "comment": "   ", "author_id": 3}
  ```

- **Ожидаемо:** `422`, `code = 23514`, `constraint = chk_comments_body`. Комментарий из пробелов нарушает CHECK, поэтому смена статуса откатывается.
- **Проверка:** `GET /api/tasks/3` → `status` по-прежнему `todo`.

```powershell
try { Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/tasks/3/transition -Headers @{'X-User-Id'='3'} -ContentType 'application/json' -Body '{"status":"in_progress","comment":"   ","author_id":3}' } catch { $_.ErrorDetails.Message | ConvertFrom-Json }
```

### 4b. Допустимый переход с комментарием

- **Запрос:** `POST /api/tasks/3/transition`, `X-User-Id: 3`

  ```json
  {"status": "in_progress", "comment": "Started payment integration", "author_id": 3}
  ```

- **Ожидаемо:** `200`. В ответе:
  - `task.status = in_progress`, `task.task_key = MOB-3`;
  - `comment` с текстом и `author_name = Сидоров Пётр`;
  - `history`: запись `old_status = todo`, `new_status = in_progress`, `changed_by = 3`. Показать, что история пишется триггером БД.

```powershell
Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/tasks/3/transition -Headers @{'X-User-Id'='3'} -ContentType 'application/json' -Body '{"status":"in_progress","comment":"Started payment integration","author_id":3}'
```

### 4c. Недопустимый переход

- **Запрос:** `POST /api/tasks/3/transition`, `X-User-Id: 3`

  ```json
  {"status": "done"}
  ```

- **Ожидаемо:** `409`, `code = PM001`, `detail = "Недопустимый переход статуса задачи 3: in_progress → done"`, `hint = "Порядок: todo → in_progress → review → done."`. Задачу нельзя сразу перевести из работы в готово, нужна проверка (`review`).

```powershell
try { Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/tasks/3/transition -Headers @{'X-User-Id'='3'} -ContentType 'application/json' -Body '{"status":"done"}' } catch { $_.ErrorDetails.Message | ConvertFrom-Json }
```

---

## 5. Сценарий «закрытие спринта», около 2 минут

**Цель:** закрыть активный спринт, перенести незавершённые задачи и обновить сводку в той же транзакции.

Спринт: MOB, спринт 1 (`sprint_id = 1`, статус `active`, 3 задачи: MOB-2, MOB-4, MOB-11, ёмкость 80 ч, план 38 ч). Следующий спринт MOB, спринт 2 (`sprint_id = 2`, статус `planned`).

### 5a. Карточка спринта

- **Запрос:** `GET /api/sprints/1`
- **Ожидаемо:** `200`, `status = active`, `tasks = 3`, `planned_hours = 38.0`, `load_pct = 47.5`.

```powershell
Invoke-RestMethod -Uri http://localhost:8000/api/sprints/1
```

### 5b. Диаграмма сгорания

- **Запрос:** `GET /api/sprints/1/burndown`
- **Ожидаемо:** `200`, 14 точек с `2026-11-09` по `2026-11-22`. `remaining_hours` остаётся `38.0` (ни одна задача не завершена), `ideal_hours` линейно уменьшается от `38.0` до `0.0`.

```powershell
Invoke-RestMethod -Uri http://localhost:8000/api/sprints/1/burndown
```

### 5c. Закрытие

- **Запрос:** `POST /api/sprints/1/close`, `X-User-Id: 1` (тела нет)
- **Ожидаемо:** `200`:
  - `closed_sprint_id = 1`, `moved_tasks = 3`;
  - в `sprints` спринт 1 со статусом `closed`, спринт 2 со статусом `active` и `tasks = 3`;
  - `stats_refreshed_at` — время закрытия (сводка обновлена в той же транзакции).

Спринт можно закрыть только один раз: повтор даст `409 PM003`.

```powershell
Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/sprints/1/close -Headers @{'X-User-Id'='1'}
```

### 5d. Сводка по проекту после закрытия

- **Запрос:** `GET /api/reports/project-stats?q=MOB`
- **Ожидаемо:** `200`, `total = 1`. Строка MOB: `tasks_total = 9`, `tasks_done = 2`, `tasks_overdue = 6`, `hours_planned = 104.0`, `hours_done = 22.0`, `budget_hours = 600.0`, `budget_planned_pct = 17.3`. В верхнем уровне ответа: `refreshed_at` (совпадает со `stats_refreshed_at` из 5c), `staleness_seconds` (несколько секунд).

```powershell
Invoke-RestMethod -Uri 'http://localhost:8000/api/reports/project-stats?q=MOB'
```

---

## 6. Сценарий «списание часов», около 2 минут

**Цель:** показать правила списания: задача должна быть в работе, сотрудник — участником проекта, сумма за сутки не больше 24 ч.

Списание на задачу MOB-2 (`task_id = 2`, статус `in_progress`, исполнитель Сидоров, `user_id = 3`, участник MOB).

### 6a. Допустимое списание

- **Запрос:** `POST /api/worklogs`, `X-User-Id: 3`

  ```json
  {"task_id": 2, "user_id": 3, "work_date": "2026-12-10", "hours": 6, "note": "Layout work for the demo"}
  ```

- **Ожидаемо:** `201`, `worklog_id = 63`, `hours = 6.0`.

```powershell
Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/worklogs -Headers @{'X-User-Id'='3'} -ContentType 'application/json' -Body '{"task_id":2,"user_id":3,"work_date":"2026-12-10","hours":6,"note":"Layout work for the demo"}'
```

### 6b. Списание на задачу не в работе

- **Запрос:** `POST /api/worklogs`, `X-User-Id: 4`

  ```json
  {"task_id": 14, "user_id": 4, "work_date": "2026-12-10", "hours": 2}
  ```

- **Ожидаемо:** `422`, `code = PM007`, `detail` содержит «Задача 14 в статусе todo: часы списываются только на задачу в работе или на проверке».

```powershell
try { Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/worklogs -Headers @{'X-User-Id'='4'} -ContentType 'application/json' -Body '{"task_id":14,"user_id":4,"work_date":"2026-12-10","hours":2}' } catch { $_.ErrorDetails.Message | ConvertFrom-Json }
```

### 6c. Превышение 24 ч в сутки

- **Запрос:** `POST /api/worklogs`, `X-User-Id: 3`

  ```json
  {"task_id": 35, "user_id": 3, "work_date": "2026-12-10", "hours": 20}
  ```

- **Ожидаемо:** `409`, `code = PM006`. `detail`: «Сотрудник 3 за 2026-12-10 уже списал 6.0 ч: ещё 20.0 ч превысят 24 ч в сутки». Задача SHOP-35 в работе, поэтому ошибка именно суточного лимита, а не статуса.

```powershell
try { Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/worklogs -Headers @{'X-User-Id'='3'} -ContentType 'application/json' -Body '{"task_id":35,"user_id":3,"work_date":"2026-12-10","hours":20}' } catch { $_.ErrorDetails.Message | ConvertFrom-Json }
```

---

## 7. Сценарий «этапы оплаты», около 2 минут

**Цель:** показать жизненный цикл этапа оплаты `planned → invoiced → paid` и две проверки на сумму и статус.

Проект MOB (`project_id = 1`), договор на 1 800 000. Этапы до шага:

- этап 6 «Этап 1: Аналитика и прототип», 600 000, `paid`;
- этап 7 «Этап 2: Основные экраны и релиз», 1 200 000, `planned`.

### 7a. Список этапов

- **Запрос:** `GET /api/projects/1/milestones`
- **Ожидаемо:** `200`, два этапа, у этапа 7 `status = planned`, `invoiced_at = null`, `paid_at = null`.

```powershell
Invoke-RestMethod -Uri http://localhost:8000/api/projects/1/milestones
```

### 7b. Выставление акта (planned → invoiced)

- **Запрос:** `POST /api/milestones/7/advance`, `X-User-Id: 1`

  ```json
  {}
  ```

  Пустое тело означает «следующий шаг жизненного цикла».

- **Ожидаемо:** `200`, `status = invoiced`, `invoiced_at` заполнен, `paid_at = null`.

```powershell
Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/milestones/7/advance -Headers @{'X-User-Id'='1'} -ContentType 'application/json' -Body '{}'
```

### 7c. Оплата (invoiced → paid)

- **Запрос:** `POST /api/milestones/7/advance`, `X-User-Id: 1`, тело `{}`.
- **Ожидаемо:** `200`, `status = paid`, `paid_at` заполнен.

```powershell
Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/milestones/7/advance -Headers @{'X-User-Id'='1'} -ContentType 'application/json' -Body '{}'
```

### 7d. Повторный перевод оплаченного этапа

- **Запрос:** `POST /api/milestones/6/advance`, `X-User-Id: 1`, тело `{}`. Этап 6 уже `paid`.
- **Ожидаемо:** `409`, `code = PM009`, `detail = "Этап оплаты 6 уже находится в конечном статусе paid"`.

```powershell
try { Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/milestones/6/advance -Headers @{'X-User-Id'='1'} -ContentType 'application/json' -Body '{}' } catch { $_.ErrorDetails.Message | ConvertFrom-Json }
```

### 7e. Этап сверх суммы договора

- **Запрос:** `POST /api/projects/1/milestones`, `X-User-Id: 1`

  ```json
  {"title": "Extra stage", "amount": 100000, "due_date": "2026-12-31"}
  ```

- **Ожидаемо:** `409`, `code = PM008`. `detail`: «Сумма этапов договора Д-2026/014 превышена: уже 1800000.00, этап 100000.00, сумма договора 1800000.00». Этапы уже покрывают весь договор.

```powershell
try { Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/projects/1/milestones -Headers @{'X-User-Id'='1'} -ContentType 'application/json' -Body '{"title":"Extra stage","amount":100000,"due_date":"2026-12-31"}' } catch { $_.ErrorDetails.Message | ConvertFrom-Json }
```

---

## 8. Сводка и её обновление, около 1 минуты

**Цель:** показать, что сводка `mv_project_stats` — снимок с известной давностью, и как её обновить.

### 8a. Снимок и его возраст

- **Запрос:** `GET /api/reports/project-stats?sort_by=code`
- **Ожидаемо:** `200`, `total = 9` (8 проектов контрольного набора и DEFN из шага 3). В верхнем уровне ответа:
  - `refreshed_at` — момент последнего обновления (после закрытия спринта в 5c);
  - `staleness_seconds` — возраст снимка в секундах, небольшое число.

Пояснение: сводка обновляется после закрытия спринта, вручную, и сервисом `refresher` каждые `STATS_REFRESH_SEC` секунд (по умолчанию 300). Допустимая задержка — не более 5 минут.

```powershell
Invoke-RestMethod -Uri 'http://localhost:8000/api/reports/project-stats?sort_by=code'
```

### 8b. Ручное обновление

- **Запрос:** `POST /api/reports/project-stats/refresh`, `X-User-Id: 1` (тела нет)
- **Ожидаемо:** `200`, `refreshed_at` — новое время. Повторный `GET` из 8a показывает то же значение `refreshed_at` и `staleness_seconds` около нуля.

```powershell
Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/reports/project-stats/refresh -Headers @{'X-User-Id'='1'}
```

### 8c. Аналитика P&L, утилизация студии, импорт CSV и журнал аудита

- **P&L договоров (Отчёт 3):** `GET /api/reports/contracts-pnl?today=2026-12-14` — выручка, акты, фактическая и прогнозная себестоимость, маржа и вердикт по всем договорам.
- **Утилизация студии (Отчёт 4):** `GET /api/reports/utilization?today=2026-12-14` — коммерческие и внутренние часы, `billable_pct`, текущая аллокация и ранги сотрудников.
- **Пакетный импорт CSV:** `POST /api/imports/tasks` (`X-User-Id: 1`, файл `db/import/tasks_control_sample.csv`) → `201`: `loaded = 4`, `rejected = 8` с причинами отклонения по строкам.
- **Журнал аудита:** `GET /api/audit-log?limit=10` — записи `INSERT`/`UPDATE` с `app_user_id` и `jsonb`-снимками `old_data`/`new_data`.

---

## 9. (Опционально) Демонстрации на уровне БД

Если есть время, покажите SQL-демонстрации из `db/demo/`. Команды запуска через `docker compose exec db psql ...` приведены в [README.md](../README.md), раздел «Демонстрационные SQL-скрипты».

Скрипты рассчитаны на свежий контрольный набор. `budget.sql`, `members.sql` и `worklogs.sql` откатывают свои изменения, `constraints.sql` состоит из команд, которые должны завершиться ошибкой. А `scenario.sql` (новая задача в активном спринте MOB) и `transactions.sql` (проект `DEMO`) **сохраняют** данные. После шагов 2–8 состояние базы уже другое: например, спринт 1 MOB закрыт. Поэтому показывайте SQL-демонстрации на отдельно поднятой свежей базе (`docker compose down -v`, затем `docker compose up -d --build`) и запускайте каждый скрипт один раз.

| Файл | Что демонстрирует |
|---|---|
| `db/demo/constraints.sql` | бизнес-ограничения: каждая команда должна завершиться ошибкой (CHECK, UNIQUE, триггеры) |
| `db/demo/transactions.sql` | атомарность составных операций (откат целиком) |
| `db/demo/scenario.sql` | сквозной сценарий жизни задачи: создание, назначение, спринт, статусы, проверка |
| `db/demo/worklogs.sql` | учёт трудозатрат и правила списания |
| `db/demo/budget.sql` | прогноз перерасхода бюджета договора |
| `db/demo/members.sql` | исключение участника из команды |
| `db/demo/concurrency.sh` | конкурентное планирование задач в спринт: инвариант «сумма оценок ≤ ёмкости» |

Эти файлы не запускались при подготовке этого документа; перед защитой проверьте их на копии БД.

---

## Шпаргалка ошибок

Ошибки БД и проверок приложения возвращают JSON с полями `code`, `detail`, `hint`, `constraint` (ошибки формата запроса устроены иначе, см. последнюю строку таблицы). Каждая ошибка откатывает транзакцию **целиком**: ни одна часть запроса не сохраняется (`get_tx` выполняет ROLLBACK при любом исключении).

| Код | HTTP | Значение |
|---|---|---|
| `PM001` | 409 | Недопустимый переход статуса задачи |
| `PM002` | 422 | Нельзя взять в работу задачу без исполнителя |
| `PM003` | 409 | Операция недопустима в текущем состоянии спринта (например, закрытие неактивного) |
| `PM004` | 409 | Превышена ёмкость спринта |
| `PM005` | 422 | Договор возможен только у проекта с заказчиком |
| `PM006` | 409 | Превышен суточный лимит 24 ч списания на сотрудника |
| `PM007` | 422 | Списание часов недопустимо (задача не в работе, не участник, дата вне периода) |
| `PM008` | 409 | Сумма этапов оплаты превышает сумму договора |
| `PM009` | 409 | Недопустимый переход статуса этапа оплаты |
| `PM010` | 409 | Превышена суммарная аллокация сотрудника по активным проектам (лимит 100 %) |
| `23505` | 409 | Нарушение уникальности (email, код проекта, номер договора и т. д.) |
| `23514` | 422 | Нарушение CHECK (формат email, пустой комментарий, даты и т. д.) |
| `23503` | 409 | Нарушение ссылочной целостности (несуществующий пользователь или заказчик) |
| `23P01` | 409 | Пересечение периодов (например, спринтов проекта) |
| `23502` | 422 | Не заполнено обязательное поле |
| `P0002` | 404 | Запись не найдена в хранимой функции |
| `NOT_FOUND` | 404 | Запись не найдена (проверка на уровне приложения) |
| `INVALID_SORT` | 422 | Недопустимое поле сортировки |
| `INVALID_RANGE` | 422 | Начало периода позже конца |
| `EMPTY_UPDATE` | 422 | В PATCH не переданы поля для обновления |
| без `code` | 422 | Ошибка формата запроса (лишнее поле, неверный тип); `detail` — список ошибок Pydantic |

Напоминание: при любой ошибке из таблицы данные не меняются. Это следует из отката транзакции; на показе проверено состояние после шагов 3b (проект `DEFM` не создан) и 4a (статус задачи MOB-3 остался `todo`).
