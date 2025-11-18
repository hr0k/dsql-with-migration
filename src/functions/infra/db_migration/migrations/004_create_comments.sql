-- Create todo_notes table
-- Todoに関する追加メモ・コメントを管理するテーブル
CREATE TABLE IF NOT EXISTS todo_notes (
    id VARCHAR(36) PRIMARY KEY,
    todo_id VARCHAR(36) NOT NULL, -- todos.id を参照
    content TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL,
    updated_at TIMESTAMP NOT NULL
);

-- Create indexes (DSQL syntax)
CREATE INDEX ASYNC IF NOT EXISTS idx_todo_notes_todo_id ON todo_notes(todo_id);
CREATE INDEX ASYNC IF NOT EXISTS idx_todo_notes_created_at ON todo_notes(created_at);
