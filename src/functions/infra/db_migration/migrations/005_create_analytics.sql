-- Create shared_todos table
-- 他のユーザーと共有されたTodoを管理するテーブル
CREATE TABLE IF NOT EXISTS shared_todos (
    id VARCHAR(36) PRIMARY KEY,
    todo_id VARCHAR(36) NOT NULL, -- todos.id を参照
    shared_with_user_id VARCHAR(36) NOT NULL, -- users.id を参照
    permission VARCHAR(20) NOT NULL, -- 'view', 'edit'
    created_at TIMESTAMP NOT NULL,
    UNIQUE (todo_id, shared_with_user_id)
);

-- Create indexes (DSQL syntax)
CREATE INDEX ASYNC IF NOT EXISTS idx_shared_todos_todo_id ON shared_todos(todo_id);
CREATE INDEX ASYNC IF NOT EXISTS idx_shared_todos_shared_with ON shared_todos(shared_with_user_id);
