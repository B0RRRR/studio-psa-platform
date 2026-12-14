-- 017. Защита финансовых фактов и устранение межтабличной гонки при аллокации.
CREATE OR REPLACE FUNCTION member_allocation_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    proj_status text;
    allocated   integer;
BEGIN
    SELECT status INTO proj_status
    FROM projects
    WHERE project_id = NEW.project_id
    FOR SHARE;

    IF NOT FOUND OR proj_status <> 'active' THEN
        RETURN NEW;
    END IF;

    PERFORM FROM users WHERE user_id = NEW.user_id FOR NO KEY UPDATE;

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

-- Защита финансовых фактов на уровне привилегий роли приложения pm_app и аудит корректировок трудозатрат.
CREATE TRIGGER trg_worklogs_audit
    AFTER INSERT OR UPDATE OR DELETE ON worklogs
    FOR EACH ROW EXECUTE FUNCTION audit_row('worklog_id');

REVOKE DELETE ON worklogs, contract_milestones FROM pm_app;
REVOKE UPDATE ON contract_milestones FROM pm_app;
GRANT UPDATE (status, invoiced_at, paid_at) ON contract_milestones TO pm_app;
