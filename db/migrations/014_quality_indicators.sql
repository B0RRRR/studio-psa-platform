-- 014. Качество как мера удовлетворённости потребителей: потребители, функции системы,
-- показатели качества У1–У12 и испытания, которые их измеряют.
-- Показатель достигнут, если у него есть испытания и все они пройдены в последнем прогоне
-- (представление v_indicators). Критерии качества продукта переименованы в КП1–КП7,
-- чтобы не совпадать с обозначениями компонентов К1–К6.

ALTER TABLE quality.criteria DROP CONSTRAINT chk_crit_code;
UPDATE quality.criteria SET crit_code = 'КП' || substring(crit_code FROM 2) WHERE crit_code ~ '^К[0-9]+$';
ALTER TABLE quality.criteria ADD CONSTRAINT chk_crit_code CHECK (crit_code ~ '^КП[0-9]+$');

-- Потребитель программного комплекса: руководитель проекта, участник, администратор,
-- руководство компании, служба ИТ, заказчик (получает результат через отчёт).
CREATE TABLE quality.consumers (
    consumer_code VARCHAR(20) PRIMARY KEY,
    title         TEXT        NOT NULL
);

-- Функция системы верхнего уровня (процесс DFD уровня 1).
CREATE TABLE quality.functions (
    func_no SMALLINT PRIMARY KEY,
    title   TEXT     NOT NULL,

    CONSTRAINT chk_func_no CHECK (func_no BETWEEN 1 AND 6)
);

-- Показатель качества — эффект для потребителя: чего он ждёт, чем это измеряется, каким методом,
-- «было» и требуемое значение. direction: '>=' — «больше — лучше», '<=' — «меньше — лучше».
CREATE TABLE quality.indicators (
    ind_code       VARCHAR(4)  PRIMARY KEY,
    expectation    TEXT        NOT NULL,
    measure        TEXT        NOT NULL,
    unit           VARCHAR(10) NOT NULL,
    method         VARCHAR(20) NOT NULL,     -- измерительный, регистрационный, расчётный, социологический
    baseline       TEXT        NOT NULL,     -- «было»: при учёте в переписке и таблицах
    required_value NUMERIC     NOT NULL,
    direction      VARCHAR(2)  NOT NULL,

    CONSTRAINT chk_ind_code      CHECK (ind_code ~ '^У[0-9]+$'),
    CONSTRAINT chk_ind_direction CHECK (direction IN ('>=', '<=')),
    CONSTRAINT chk_ind_method    CHECK (method IN ('измерительный', 'регистрационный', 'расчётный', 'социологический'))
);

-- Потребитель ожидает показатель (M : N): доверие к данным важно и руководителю, и руководству.
CREATE TABLE quality.indicator_consumers (
    ind_code      VARCHAR(4)  NOT NULL REFERENCES quality.indicators ON DELETE CASCADE ON UPDATE CASCADE,
    consumer_code VARCHAR(20) NOT NULL REFERENCES quality.consumers ON DELETE RESTRICT ON UPDATE CASCADE,
    PRIMARY KEY (ind_code, consumer_code)
);

-- Показатель относится к функциям (M : N); показатель службы ИТ — ко всем сразу, без строк.
CREATE TABLE quality.indicator_functions (
    ind_code VARCHAR(4) NOT NULL REFERENCES quality.indicators ON DELETE CASCADE ON UPDATE CASCADE,
    func_no  SMALLINT   NOT NULL REFERENCES quality.functions ON DELETE RESTRICT,
    PRIMARY KEY (ind_code, func_no)
);

-- Испытание измеряет показатель (M : N).
CREATE TABLE quality.indicator_tests (
    ind_code  VARCHAR(4) NOT NULL REFERENCES quality.indicators ON DELETE CASCADE ON UPDATE CASCADE,
    test_code VARCHAR(5) NOT NULL REFERENCES quality.tests ON DELETE RESTRICT ON UPDATE CASCADE,
    PRIMARY KEY (ind_code, test_code)
);

-- Достижение показателей в последнем прогоне.
CREATE VIEW quality.v_indicators AS
WITH last_run AS (
    SELECT max(run_id) AS run_id FROM quality.runs
)
SELECT i.ind_code, i.measure, i.method, i.baseline, i.direction, i.required_value, i.unit,
       (SELECT string_agg(t.test_code, ', ' ORDER BY substring(t.test_code FROM 2)::int)
        FROM quality.indicator_tests t WHERE t.ind_code = i.ind_code)                AS tests,
       EXISTS (SELECT 1 FROM quality.indicator_tests t WHERE t.ind_code = i.ind_code)
         AND NOT EXISTS (
             SELECT 1 FROM quality.indicator_tests t
             LEFT JOIN quality.test_results tr
                    ON tr.test_code = t.test_code AND tr.run_id = (SELECT run_id FROM last_run)
             WHERE t.ind_code = i.ind_code AND tr.passed IS NOT TRUE)                AS achieved
FROM quality.indicators i;

-- Прослеживаемость требований: коды критериев теперь КП<n>, номер начинается с третьего символа.
CREATE OR REPLACE VIEW quality.v_requirements AS
WITH last_run AS (
    SELECT max(run_id) AS run_id FROM quality.runs
), coverage AS (
    SELECT r.req_code,
           (SELECT string_agg(t.test_code, ', ' ORDER BY substring(t.test_code FROM 2)::int)
            FROM quality.requirement_tests t WHERE t.req_code = r.req_code)     AS tests,
           (SELECT string_agg(k.crit_code, ', ' ORDER BY substring(k.crit_code FROM 3)::int)
            FROM quality.requirement_criteria k WHERE k.req_code = r.req_code)  AS criteria,
           (SELECT count(*) FROM quality.requirement_tests t
            LEFT JOIN quality.test_results tr
                   ON tr.test_code = t.test_code AND tr.run_id = (SELECT run_id FROM last_run)
            WHERE t.req_code = r.req_code AND tr.passed IS NOT TRUE)            AS failed_tests,
           (SELECT count(*) FROM quality.requirement_criteria k
            LEFT JOIN quality.v_criteria vc
                   ON vc.crit_code = k.crit_code AND vc.run_id = (SELECT run_id FROM last_run)
            WHERE k.req_code = r.req_code AND vc.met IS NOT TRUE)               AS failed_criteria
    FROM quality.requirements r
)
SELECT r.req_code, r.kind, r.title, c.tests, c.criteria,
       (c.tests IS NOT NULL OR c.criteria IS NOT NULL)                          AS covered,
       (c.tests IS NOT NULL OR c.criteria IS NOT NULL)
         AND c.failed_tests = 0 AND c.failed_criteria = 0                       AS satisfied
FROM quality.requirements r
JOIN coverage c ON c.req_code = r.req_code;

GRANT SELECT ON quality.consumers, quality.functions, quality.indicators, quality.indicator_consumers,
                quality.indicator_functions, quality.indicator_tests, quality.v_indicators TO pm_app;
