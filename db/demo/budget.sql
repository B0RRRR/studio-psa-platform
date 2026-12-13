-- Прогноз перерасхода бюджета договора.
-- Запуск на копии базы с контрольными данными: psql -d pm_demo -f db/demo/budget.sql
\set ON_ERROR_STOP on
\set VERBOSITY terse
\set today 2026-11-14
BEGIN;
UPDATE contracts SET budget_hours = 240
WHERE project_id = (SELECT project_id FROM projects WHERE code = 'SHOP');
\echo 'Отчёты О1 и О2 на дату 14.11.2026; в О2 у SHOP ожидается вердикт «перерасход бюджета»'
\ir ../queries/reports.sql
ROLLBACK;
