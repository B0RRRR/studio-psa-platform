-- Прогноз перерасхода бюджета договора (испытание И20, показатель У9).
-- Запуск на копии базы с контрольными данными: psql -d pm_demo -f db/demo/budget.sql
-- Бюджет договора SHOP уменьшается до 240 ч: факт 201 ч ещё меньше бюджета, а прогноз 263 ч
-- уже больше, поэтому отчёт О2 должен заранее выдать вердикт «перерасход бюджета».
-- В конце транзакция откатывается, данные не меняются.
\set ON_ERROR_STOP on
\set VERBOSITY terse
\set today 2026-11-14
BEGIN;
UPDATE contracts SET budget_hours = 240
WHERE project_id = (SELECT project_id FROM projects WHERE code = 'SHOP');
\echo 'Отчёты О1 и О2 на дату 14.11.2026; в О2 у SHOP ожидается вердикт «перерасход бюджета»'
\ir ../queries/reports.sql
ROLLBACK;
