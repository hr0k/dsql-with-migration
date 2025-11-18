-- Create categories table
-- Todoのカテゴリを管理するテーブル(例: 仕事、個人、買い物など)
CREATE TABLE IF NOT EXISTS categories (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL, -- users.id を参照
    name VARCHAR(100) NOT NULL,
    color VARCHAR(7), -- カラーコード(例: #FF5733)
    created_at TIMESTAMP NOT NULL,
    updated_at TIMESTAMP NOT NULL,
    UNIQUE (user_id, name)
);

-- Create todo_categories junction table
-- Todoとカテゴリのリレーション
CREATE TABLE IF NOT EXISTS todo_categories (
    todo_id VARCHAR(36) NOT NULL, -- todos.id を参照
    category_id VARCHAR(36) NOT NULL, -- categories.id を参照
    created_at TIMESTAMP NOT NULL,
    PRIMARY KEY (todo_id, category_id)
);

-- Create indexes (DSQL syntax)
CREATE INDEX ASYNC IF NOT EXISTS idx_categories_user_id ON categories(user_id);
CREATE INDEX ASYNC IF NOT EXISTS idx_todo_categories_category_id ON todo_categories(category_id);
