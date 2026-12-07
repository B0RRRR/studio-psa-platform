-- 016. Финансовая витрина рентабельности договоров (v_contract_pnl).
-- Сводит выручку договора, выставленные и оплаченные этапы, фактическую себестоимость
-- (списанные часы × историческая ставка себестоимости сотрудника на дату работ),
-- прогноз итоговой себестоимости, валовую прибыль, маржу и эффективную ставку.

CREATE VIEW v_contract_pnl AS
WITH wl_priced AS (
    SELECT t.project_id,
           w.task_id,
           w.hours,
           w.hours * COALESCE(er.hourly_cost, 0) AS cost
    FROM worklogs w
    JOIN tasks t ON t.task_id = w.task_id
    LEFT JOIN employee_rates er
           ON er.user_id = w.user_id
          AND w.work_date >= er.valid_from
          AND (er.valid_to IS NULL OR w.work_date <= er.valid_to)
), task_fact AS (
    SELECT task_id,
           sum(hours) AS hours,
           sum(cost)  AS cost
    FROM wl_priced
    GROUP BY task_id
), spent AS (
    SELECT t.project_id,
           COALESCE(sum(tf.hours), 0)                                     AS fact_hours,
           COALESCE(sum(tf.cost), 0)                                      AS fact_cost,
           COALESCE(sum(tf.hours) FILTER (WHERE t.status = 'done'), 0)    AS fact_done,
           COALESCE(sum(t.estimate_hours) FILTER (WHERE t.status = 'done'), 0) AS done_est
    FROM tasks t
    LEFT JOIN task_fact tf ON tf.task_id = t.task_id
    GROUP BY t.project_id
), remaining AS (
    SELECT t.project_id,
           sum(GREATEST(
               COALESCE(tf.hours, 0),
               COALESCE(sp.fact_done / NULLIF(sp.done_est, 0), 1) * COALESCE(t.estimate_hours, 0)
           )) AS hours
    FROM tasks t
    JOIN spent sp ON sp.project_id = t.project_id
    LEFT JOIN task_fact tf ON tf.task_id = t.task_id
    WHERE t.status <> 'done'
    GROUP BY t.project_id
), team_rate AS (
    -- Средняя текущая ставка участников проекта (запасной ориентир, если списаний ещё нет).
    SELECT pm.project_id,
           avg(er.hourly_cost) AS avg_hourly_cost
    FROM project_members pm
    JOIN employee_rates er
      ON er.user_id = pm.user_id
     AND er.valid_from <= CURRENT_DATE
     AND (er.valid_to IS NULL OR CURRENT_DATE <= er.valid_to)
    GROUP BY pm.project_id
), milestones AS (
    SELECT project_id,
           COALESCE(sum(amount), 0)                                                    AS milestones_total,
           COALESCE(sum(amount) FILTER (WHERE status IN ('invoiced', 'paid')), 0)      AS invoiced_amount,
           COALESCE(sum(amount) FILTER (WHERE status = 'paid'), 0)                     AS paid_amount
    FROM contract_milestones
    GROUP BY project_id
), base AS (
    SELECT c.project_id,
           p.code,
           p.name                                                                      AS project_name,
           p.status                                                                    AS project_status,
           cu.name                                                                     AS customer,
           c.number                                                                    AS contract_number,
           c.amount                                                                    AS contract_amount,
           c.budget_hours,
           COALESCE(ms.milestones_total, 0)                                            AS milestones_total,
           COALESCE(ms.invoiced_amount, 0)                                             AS invoiced_amount,
           COALESCE(ms.paid_amount, 0)                                                 AS paid_amount,
           COALESCE(sp.fact_hours, 0)                                                  AS fact_hours,
           round(COALESCE(sp.fact_cost, 0), 2)                                         AS fact_cost,
           CASE
               WHEN p.status IN ('completed', 'cancelled') THEN COALESCE(sp.fact_hours, 0)
               ELSE COALESCE(sp.fact_done, 0) + COALESCE(rm.hours, 0)
           END                                                                         AS forecast_hours,
           COALESCE(sp.fact_cost / NULLIF(sp.fact_hours, 0), tr.avg_hourly_cost, 0)    AS cost_rate
    FROM contracts c
    JOIN projects p        ON p.project_id = c.project_id
    JOIN customers cu      ON cu.customer_id = c.customer_id
    LEFT JOIN spent sp     ON sp.project_id = c.project_id
    LEFT JOIN remaining rm ON rm.project_id = c.project_id
    LEFT JOIN team_rate tr ON tr.project_id = c.project_id
    LEFT JOIN milestones ms ON ms.project_id = c.project_id
), calc AS (
    SELECT b.*,
           CASE
               WHEN b.project_status IN ('completed', 'cancelled') THEN b.fact_cost
               ELSE round(b.fact_cost + GREATEST(b.forecast_hours - b.fact_hours, 0) * b.cost_rate, 2)
           END AS forecast_cost
    FROM base b
)
SELECT project_id,
       code,
       project_name,
       project_status,
       customer,
       contract_number,
       contract_amount,
       budget_hours,
       milestones_total,
       invoiced_amount,
       paid_amount,
       round(invoiced_amount - paid_amount, 2)                                         AS receivable_amount,
       round(fact_hours, 1)                                                            AS fact_hours,
       round(forecast_hours, 1)                                                        AS forecast_hours,
       fact_cost,
       forecast_cost,
       round(contract_amount - forecast_cost, 2)                                       AS gross_profit,
       round(paid_amount - fact_cost, 2)                                               AS cashflow_profit,
       round(100.0 * (contract_amount - forecast_cost) / NULLIF(contract_amount, 0), 1) AS margin_pct,
       round(contract_amount / NULLIF(forecast_hours, 0), 0)                           AS effective_rate,
       CASE
           WHEN fact_hours = 0 AND forecast_hours = 0                                       THEN 'нет списаний'
           WHEN 100.0 * (contract_amount - forecast_cost) / NULLIF(contract_amount, 0) < 0  THEN 'убыточный'
           WHEN 100.0 * (contract_amount - forecast_cost) / NULLIF(contract_amount, 0) < 20 THEN 'на грани'
           ELSE 'прибыльный'
       END                                                                             AS verdict
FROM calc;

GRANT SELECT ON v_contract_pnl TO pm_app;
