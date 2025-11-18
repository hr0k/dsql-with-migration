-- Create users table
-- Todoアプリのユーザーを管理するテーブル
-- DSQL compatible: SERIAL not supported, using UUID instead
CREATE TABLE IF NOT EXISTS users (
    id VARCHAR(36) PRIMARY KEY,
    email VARCHAR(255) NOT NULL UNIQUE,
    username VARCHAR(50) NOT NULL UNIQUE,
    created_at TIMESTAMP NOT NULL,
    updated_at TIMESTAMP NOT NULL
);

-- Create indexes (DSQL syntax)
CREATE INDEX ASYNC IF NOT EXISTS idx_users_email ON users(email);
　