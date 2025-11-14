-- Create posts table
-- DSQL compatible:
-- - SERIAL not supported, using UUID instead
-- - FOREIGN KEY not supported, enforce referential integrity at application level
-- - DEFAULT removed for explicit value insertion
CREATE TABLE posts (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL,
    title VARCHAR(255) NOT NULL,
    content TEXT,
    published BOOLEAN NOT NULL,
    created_at TIMESTAMP NOT NULL,
    updated_at TIMESTAMP NOT NULL
);

-- Create indexes (DSQL requires ASYNC mode)
CREATE INDEX ASYNC idx_posts_user_id ON posts(user_id);
CREATE INDEX ASYNC idx_posts_published ON posts(published);
