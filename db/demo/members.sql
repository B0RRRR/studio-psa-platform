-- Исключение участника из команды (испытание И19, показатель У8).
-- Запуск на копии базы с контрольными данными: psql -d pm_demo -f db/demo/members.sql
-- Ожидается: задачи исключённого участника сохранены без исполнителя, задач с исполнителем
-- вне команды нет; в конце транзакция откатывается, данные не меняются.
\set ON_ERROR_STOP on
\set VERBOSITY terse
BEGIN;
\echo '1. Участник с наибольшим числом задач в проекте'
SELECT t.project_id, t.assignee_id AS user_id, count(*) AS tasks
FROM tasks t
WHERE t.assignee_id IS NOT NULL
GROUP BY t.project_id, t.assignee_id
ORDER BY count(*) DESC, t.project_id, t.assignee_id
LIMIT 1 \gset m_
\echo 'проект' :m_project_id ', сотрудник' :m_user_id ', задач:' :m_tasks
CREATE TEMP TABLE m_tasks ON COMMIT DROP AS
SELECT task_id FROM tasks WHERE project_id = :m_project_id AND assignee_id = :m_user_id;
\echo '2. Исключение участника из команды (FK исполнителя ON DELETE SET NULL)'
DELETE FROM project_members WHERE project_id = :m_project_id AND user_id = :m_user_id;
\echo '3. Задачи сохранены и стали неназначенными: kept = unassigned = числу задач участника'
SELECT count(t.task_id) AS kept, count(*) FILTER (WHERE t.assignee_id IS NULL) AS unassigned
FROM m_tasks m LEFT JOIN tasks t USING (task_id);
\echo '4. Задач с исполнителем вне команды нет (ожидается 0)'
SELECT count(*) AS outside_team
FROM tasks t
WHERE t.assignee_id IS NOT NULL
  AND NOT EXISTS (SELECT 1 FROM project_members pm
                  WHERE pm.project_id = t.project_id AND pm.user_id = t.assignee_id);
ROLLBACK;
