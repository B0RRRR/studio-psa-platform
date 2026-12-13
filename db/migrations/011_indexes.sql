-- 011. Индексы по результатам исследования производительности.

-- задачи спринта
CREATE INDEX IF NOT EXISTS ix_tasks_sprint ON tasks (sprint_id);
-- задачи участника в проекте
CREATE INDEX IF NOT EXISTS ix_tasks_project_assignee ON tasks (project_id, assignee_id);
-- комментарии задачи и комментарии автора
CREATE INDEX IF NOT EXISTS ix_comments_task ON comments (task_id);
CREATE INDEX IF NOT EXISTS ix_comments_author ON comments (author_id);
-- история задачи в порядке времени
CREATE INDEX IF NOT EXISTS ix_history_task ON task_status_history (task_id, changed_at);
-- метки задачи
CREATE INDEX IF NOT EXISTS ix_marks_tasks_task ON marks_tasks (task_id);
-- проекты пользователя
CREATE INDEX IF NOT EXISTS ix_members_user ON project_members (user_id);
