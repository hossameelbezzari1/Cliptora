CREATE TABLE IF NOT EXISTS telegram_execution_subscriptions (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    run_id INT NOT NULL,
    credential_id INT NOT NULL,
    node_id VARCHAR(48) NOT NULL,
    chat_id VARCHAR(80) NOT NULL,
    message_id BIGINT NOT NULL,
    title VARCHAR(200) NOT NULL,
    template TEXT NOT NULL,
    interval_seconds INT NOT NULL DEFAULT 10,
    status VARCHAR(24) NOT NULL DEFAULT 'active',
    last_text TEXT NULL,
    last_updated_at DATETIME NULL,
    created_at DATETIME NOT NULL,
    CONSTRAINT uq_telegram_execution_node UNIQUE (run_id, node_id),
    CONSTRAINT fk_telegram_execution_run FOREIGN KEY (run_id)
        REFERENCES workflow_runs(id) ON DELETE CASCADE,
    INDEX ix_telegram_execution_user_id (user_id),
    INDEX ix_telegram_execution_run_id (run_id),
    INDEX ix_telegram_execution_status (status)
);

CREATE TABLE IF NOT EXISTS telegram_conversation_sessions (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    credential_id INT NOT NULL,
    chat_id VARCHAR(80) NOT NULL,
    session_key VARCHAR(100) NOT NULL,
    data_json TEXT NOT NULL,
    expires_at DATETIME NOT NULL,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    CONSTRAINT uq_telegram_conversation_session
        UNIQUE (user_id, credential_id, chat_id, session_key),
    INDEX ix_telegram_conversation_user_id (user_id),
    INDEX ix_telegram_conversation_expires_at (expires_at)
);
