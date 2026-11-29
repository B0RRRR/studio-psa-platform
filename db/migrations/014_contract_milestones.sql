-- 014. Этапы оплаты / акты по договорам (contract_milestones).
-- Сумма всех этапов договора не может превышать contracts.amount; статус этапа проходит
-- строгий жизненный цикл planned → invoiced → paid с автоматической фиксацией времени.
--
-- Новые коды ошибок:
--   PM008 — сумма этапов оплаты превышает сумму договора (или попытка уменьшить сумму договора ниже этапов);
--   PM009 — недопустимый переход статуса этапа оплаты (разрешено только planned → invoiced → paid).

CREATE TABLE contract_milestones (
    milestone_id SERIAL         PRIMARY KEY,
    project_id   INTEGER        NOT NULL
                 REFERENCES contracts (project_id) ON DELETE RESTRICT,
    title        VARCHAR(200)   NOT NULL,
    amount       NUMERIC(12, 2) NOT NULL,
    due_date     DATE           NOT NULL,
    status       VARCHAR(12)    NOT NULL DEFAULT 'planned',
    invoiced_at  TIMESTAMP,
    paid_at      TIMESTAMP,

    CONSTRAINT chk_milestones_title  CHECK (length(trim(title)) > 0),
    CONSTRAINT chk_milestones_amount CHECK (amount > 0),
    CONSTRAINT chk_milestones_status CHECK (status IN ('planned', 'invoiced', 'paid')),
    CONSTRAINT chk_milestones_dates  CHECK (
        (status = 'planned'  AND invoiced_at IS NULL     AND paid_at IS NULL)
        OR (status = 'invoiced' AND invoiced_at IS NOT NULL AND paid_at IS NULL)
        OR (status = 'paid'     AND invoiced_at IS NOT NULL AND paid_at IS NOT NULL AND paid_at >= invoiced_at)
    )
);

CREATE INDEX ix_milestones_project ON contract_milestones (project_id);

-- Контроль лимита суммы этапов договора и жизненного цикла статуса этапа.
-- Строка договора блокируется (FOR UPDATE), поэтому параллельные добавления и изменения
-- этапов одного договора сериализуются (как блокировка спринта в sprint_capacity_guard).
CREATE FUNCTION milestone_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    c           contracts%ROWTYPE;
    total_other numeric;
BEGIN
    SELECT * INTO c FROM contracts WHERE project_id = NEW.project_id FOR UPDATE;
    IF NOT FOUND THEN
        -- Позволяем стандартному внешнему ключу вернуть 23503 (foreign_key_violation).
        RETURN NEW;
    END IF;

    -- 1. Жизненный цикл статуса и автоматические метки времени.
    IF TG_OP = 'INSERT' THEN
        IF NEW.status <> 'planned' THEN
            RAISE EXCEPTION 'Новый этап оплаты по договору % создаётся только в статусе planned (передано: %)',
                            c.number, NEW.status
                USING ERRCODE = 'PM009',
                      HINT = 'Порядок: planned → invoiced → paid.';
        END IF;
    ELSIF NEW.status <> OLD.status THEN
        IF (OLD.status, NEW.status) NOT IN (('planned', 'invoiced'), ('invoiced', 'paid')) THEN
            RAISE EXCEPTION 'Недопустимый переход статуса этапа %: % → %',
                            OLD.milestone_id, OLD.status, NEW.status
                USING ERRCODE = 'PM009',
                      HINT = 'Порядок: planned → invoiced → paid.';
        END IF;

        IF NEW.status = 'invoiced' THEN
            NEW.invoiced_at := COALESCE(NEW.invoiced_at, now());
        ELSIF NEW.status = 'paid' THEN
            NEW.invoiced_at := COALESCE(NEW.invoiced_at, OLD.invoiced_at, now());
            NEW.paid_at     := COALESCE(NEW.paid_at, GREATEST(now(), NEW.invoiced_at));
        END IF;
    END IF;

    -- 2. Сумма всех этапов договора не должна превышать contracts.amount.
    SELECT COALESCE(sum(amount), 0) INTO total_other
    FROM contract_milestones
    WHERE project_id = NEW.project_id
      AND (TG_OP = 'INSERT' OR milestone_id <> OLD.milestone_id);

    IF total_other + NEW.amount > c.amount THEN
        RAISE EXCEPTION 'Сумма этапов договора % превышена: уже %, этап %, сумма договора %',
                        c.number, total_other, NEW.amount, c.amount
            USING ERRCODE = 'PM008';
    END IF;

    RETURN NEW;
END $$;

CREATE TRIGGER trg_contract_milestones_guard BEFORE INSERT OR UPDATE ON contract_milestones
    FOR EACH ROW EXECUTE FUNCTION milestone_guard();

-- Нельзя уменьшить сумму договора ниже суммы уже заведённых этапов.
CREATE FUNCTION contract_amount_shrink_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    milestones_total numeric;
BEGIN
    SELECT COALESCE(sum(amount), 0) INTO milestones_total
    FROM contract_milestones
    WHERE project_id = NEW.project_id;

    IF NEW.amount < milestones_total THEN
        RAISE EXCEPTION 'Сумма договора % (%) не может быть меньше суммы заведённых этапов (%)',
                        NEW.number, NEW.amount, milestones_total
            USING ERRCODE = 'PM008';
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER trg_contracts_amount_shrink BEFORE UPDATE OF amount ON contracts
    FOR EACH ROW EXECUTE FUNCTION contract_amount_shrink_guard();

CREATE TRIGGER trg_contract_milestones_audit AFTER INSERT OR UPDATE OR DELETE ON contract_milestones
    FOR EACH ROW EXECUTE FUNCTION audit_row('milestone_id');

-- Атомарный переход статуса этапа оплаты (planned → invoiced → paid).
-- Если p_new_status не задан, переводит этап на следующий шаг жизненного цикла.
CREATE FUNCTION advance_milestone_status(
    p_milestone_id integer,
    p_new_status   text      DEFAULT NULL,
    p_at           timestamp DEFAULT NULL
) RETURNS contract_milestones
LANGUAGE plpgsql AS $$
DECLARE
    m      contract_milestones%ROWTYPE;
    target text;
BEGIN
    SELECT * INTO m FROM contract_milestones WHERE milestone_id = p_milestone_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Этап оплаты % не найден', p_milestone_id USING ERRCODE = 'no_data_found';
    END IF;

    IF p_new_status IS NULL THEN
        IF m.status = 'planned' THEN
            target := 'invoiced';
        ELSIF m.status = 'invoiced' THEN
            target := 'paid';
        ELSE
            RAISE EXCEPTION 'Этап оплаты % уже находится в конечном статусе paid', p_milestone_id
                USING ERRCODE = 'PM009';
        END IF;
    ELSE
        target := p_new_status;
    END IF;

    UPDATE contract_milestones
    SET status      = target,
        invoiced_at = CASE WHEN target = 'invoiced' THEN COALESCE(p_at, now()) ELSE invoiced_at END,
        paid_at     = CASE WHEN target = 'paid'     THEN COALESCE(p_at, GREATEST(now(), invoiced_at)) ELSE paid_at END
    WHERE milestone_id = p_milestone_id
    RETURNING * INTO m;

    RETURN m;
END $$;

GRANT SELECT, INSERT, UPDATE, DELETE ON contract_milestones TO pm_app;
GRANT USAGE ON SEQUENCE contract_milestones_milestone_id_seq TO pm_app;
