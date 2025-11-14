-- Create users table
-- DSQL compatible: SERIAL not supported, using UUID instead
CREATE TABLE users (
    id VARCHAR(36) PRIMARY KEY,
    username VARCHAR(100) NOT NULL UNIQUE,
    email VARCHAR(255) NOT NULL UNIQUE,
    created_at TIMESTAMP NOT NULL,
    updated_at TIMESTAMP NOT NULL
);

-- Create index on email (DSQL requires ASYNC mode)
CREATE INDEX ASYNC idx_users_email ON users(email);
