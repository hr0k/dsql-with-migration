-- Create todos table
-- Todoタスクを管理するテーブル
-- DSQL compatible:
-- - SERIAL not supported, using UUID instead
-- - FOREIGN KEY not supported, enforce referential integrity at application level
CREATE TABLE IF NOT EXISTS todos (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL, -- users.id を参照(アプリケーション層で整合性管理)
    title VARCHAR(255) NOT NULL,
    description TEXT,
    status VARCHAR(20) NOT NULL, -- 'pending', 'in_progress', 'completed'
    priority VARCHAR(20) NOT NULL, -- 'low', 'medium', 'high'
    due_date TIMESTAMP,
    completed_at TIMESTAMP,
    created_at TIMESTAMP NOT NULL,
    updated_at TIMESTAMP NOT NULL
);

-- Create indexes (DSQL syntax)
CREATE INDEX ASYNC IF NOT EXISTS idx_todos_user_id ON todos(user_id);
CREATE INDEX ASYNC IF NOT EXISTS idx_todos_status ON todos(status);
CREATE INDEX ASYNC IF NOT EXISTS idx_todos_due_date ON todos(due_date);
CREATE INDEX ASYNC IF NOT EXISTS idx_todos_user_status ON todos(user_id, status);
