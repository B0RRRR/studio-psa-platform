-- 015. Ресурсная аллокация сотрудников по проектам (project_members.allocation_pct).
-- Миграция меняет структуру заполненной базы с сохранением данных: существующим участникам
-- выставляется процент занятости так, чтобы суммарная аллокация по активным проектам ≤ 100 %.
--
-- Новый код ошибки:
--   PM010 — превышена суммарная аллокация сотрудника по активным проектам (> 100 %).

ALTER TABLE project_members
    ADD COLUMN allocation_pct SMALLINT NOT NULL DEFAULT 50,
    ADD CONSTRAINT chk_members_allocation CHECK (allocation_pct BETWEEN 5 AND 100);

-- ---------------------------------------------------------------- перенос существующих данных
-- Руководителям задаём 30 %, исполнителям в одном активном проекте — 80 %,
-- при совмещении нескольких активных проектов — поровну (кратно 5 %, суммарно ≤ 100 %).
UPDATE project_members SET allocation_pct = 30 WHERE role = 'manager';

WITH active_cnt AS (
    SELECT pm.user_id, count(*) AS cnt
    FROM project_members pm
    JOIN projects p ON p.project_id = pm.project_id
    WHERE p.status = 'active'
    GROUP BY pm.user_id
)
UPDATE project_members pm
SET allocation_pct = CASE
        WHEN pm.role = 'manager' AND ac.cnt <= 3 THEN 30
        WHEN ac.cnt = 1 THEN 80
        ELSE GREATEST(5, (100 / ac.cnt / 5) * 5)
    END
FROM active_cnt ac
JOIN projects p ON p.status = 'active'
WHERE pm.user_id = ac.user_id
  AND pm.project_id = p.project_id;

-- ---------------------------------------------------------------- контроль аллокации (PM010)
-- Строка сотрудника в users блокируется (FOR NO KEY UPDATE), чтобы параллельные назначения
-- и активации проектов для одного сотрудника выполнялись последовательно (READ COMMITTED).
CREATE FUNCTION member_allocation_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    proj_status text;
    allocated   integer;
BEGIN
    PERFORM FROM users WHERE user_id = NEW.user_id FOR NO KEY UPDATE;

    SELECT status INTO proj_status FROM projects WHERE project_id = NEW.project_id;
    IF NOT FOUND OR proj_status <> 'active' THEN
        RETURN NEW;
    END IF;

    SELECT COALESCE(sum(pm.allocation_pct), 0) INTO allocated
    FROM project_members pm
    JOIN projects p ON p.project_id = pm.project_id
    WHERE pm.user_id = NEW.user_id
      AND p.status = 'active'
      AND (TG_OP = 'INSERT' OR NOT (pm.project_id = OLD.project_id AND pm.user_id = OLD.user_id));

    IF allocated + NEW.allocation_pct > 100 THEN
        RAISE EXCEPTION 'Превышена аллокация сотрудника %: уже занято % %% по активным проектам, добавляется % %% (лимит 100 %%)',
                        NEW.user_id, allocated, NEW.allocation_pct
            USING ERRCODE = 'PM010';
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER trg_members_allocation_guard
    BEFORE INSERT OR UPDATE OF allocation_pct, project_id, user_id ON project_members
    FOR EACH ROW EXECUTE FUNCTION member_allocation_guard();

-- При переводе проекта в статус 'active' проверяем суммарную аллокацию всех его участников.
-- Детерминированный порядок блокировки (ORDER BY user_id) исключает взаимные блокировки (deadlock).
CREATE FUNCTION project_activation_allocation_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    rec record;
BEGIN
    IF NEW.status <> 'active' OR OLD.status = 'active' THEN
        RETURN NEW;
    END IF;

    PERFORM FROM users
    WHERE user_id IN (SELECT user_id FROM project_members WHERE project_id = NEW.project_id)
    ORDER BY user_id
    FOR NO KEY UPDATE;

    SELECT pm.user_id,
           u.full_name,
           sum(pm.allocation_pct) AS total_pct
    INTO rec
    FROM project_members pm
    JOIN projects p ON p.project_id = pm.project_id
    JOIN users u    ON u.user_id = pm.user_id
    WHERE pm.user_id IN (SELECT user_id FROM project_members WHERE project_id = NEW.project_id)
      AND (p.status = 'active' OR p.project_id = NEW.project_id)
    GROUP BY pm.user_id, u.full_name
    HAVING sum(pm.allocation_pct) > 100
    ORDER BY pm.user_id
    LIMIT 1;

    IF FOUND THEN
        RAISE EXCEPTION 'Нельзя активировать проект %: аллокация сотрудника % (%) составит % %% (лимит 100 %%)',
                        NEW.code, rec.user_id, rec.full_name, rec.total_pct
            USING ERRCODE = 'PM010';
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER trg_projects_activation_allocation
    BEFORE UPDATE OF status ON projects
    FOR EACH ROW EXECUTE FUNCTION project_activation_allocation_guard();

-- Обновляем create_project с обратной совместимостью: p_members опционально принимает allocation_pct.
CREATE OR REPLACE FUNCTION create_project(
    p_name        text,
    p_code        text,
    p_owner       integer,
    p_start       date,
    p_end         date    DEFAULT NULL,
    p_customer    integer DEFAULT NULL,
    p_description text    DEFAULT NULL,
    p_members     jsonb   DEFAULT '[]',
    p_contract    jsonb   DEFAULT NULL
) RETURNS integer
LANGUAGE plpgsql AS $$
DECLARE
    pid integer;
BEGIN
    IF p_contract IS NOT NULL AND p_customer IS NULL THEN
        RAISE EXCEPTION 'Договор возможен только у проекта с заказчиком' USING ERRCODE = 'PM005';
    END IF;

    INSERT INTO projects (name, code, description, owner_id, start_date, end_date, customer_id)
    VALUES (p_name, p_code, p_description, p_owner, p_start, p_end, p_customer)
    RETURNING project_id INTO pid;

    INSERT INTO project_members (project_id, user_id, role, joined_at, allocation_pct)
    VALUES (pid, p_owner, 'manager', p_start, 30);

    INSERT INTO project_members (project_id, user_id, role, joined_at, allocation_pct)
    SELECT pid, m.user_id, COALESCE(m.role, 'developer'), p_start, COALESCE(m.allocation_pct, 50)
    FROM jsonb_to_recordset(p_members) AS m(user_id integer, role text, allocation_pct smallint)
    WHERE m.user_id <> p_owner;

    IF p_contract IS NOT NULL THEN
        INSERT INTO contracts (project_id, customer_id, number, signed_on, amount, budget_hours)
        SELECT pid, p_customer, c.number, c.signed_on, c.amount, c.budget_hours
        FROM jsonb_to_record(p_contract)
             AS c(number text, signed_on date, amount numeric, budget_hours numeric);
    END IF;
    RETURN pid;
END $$;
