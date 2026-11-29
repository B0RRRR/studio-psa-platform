-- 013. История часовых ставок себестоимости сотрудников (employee_rates).
-- Ставки хранятся с периодами действия [valid_from, valid_to] (NULL = действует сейчас).
-- Периоды ставок одного сотрудника не пересекаются (ограничение EXCLUDE USING gist).

CREATE TABLE employee_rates (
    rate_id     SERIAL         PRIMARY KEY,
    user_id     INTEGER        NOT NULL
                REFERENCES users (user_id) ON DELETE CASCADE,
    hourly_cost NUMERIC(10, 2) NOT NULL,
    valid_from  DATE           NOT NULL,
    valid_to    DATE,

    CONSTRAINT chk_rates_cost  CHECK (hourly_cost > 0),
    CONSTRAINT chk_rates_dates CHECK (valid_to IS NULL OR valid_to >= valid_from),
    CONSTRAINT excl_rates_overlap EXCLUDE USING gist
        (user_id WITH =, daterange(valid_from, COALESCE(valid_to, 'infinity'::date), '[]') WITH &&)
);

-- Поиск действующей ставки сотрудника на дату и просмотр истории ставок.
CREATE INDEX ix_employee_rates_user_from ON employee_rates (user_id, valid_from DESC);

CREATE TRIGGER trg_employee_rates_audit AFTER INSERT OR UPDATE OR DELETE ON employee_rates
    FOR EACH ROW EXECUTE FUNCTION audit_row('rate_id');

-- Действующая часовая ставка себестоимости сотрудника на дату p_date (NULL, если не задана).
CREATE FUNCTION employee_rate_on(p_user_id integer, p_date date) RETURNS numeric
LANGUAGE sql STABLE AS $$
    SELECT hourly_cost
    FROM employee_rates
    WHERE user_id = p_user_id
      AND valid_from <= p_date
      AND (valid_to IS NULL OR p_date <= valid_to)
    ORDER BY valid_from DESC
    LIMIT 1
$$;

GRANT SELECT, INSERT, UPDATE, DELETE ON employee_rates TO pm_app;
GRANT USAGE ON SEQUENCE employee_rates_rate_id_seq TO pm_app;
