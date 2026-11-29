CREATE TABLE IF NOT EXISTS browser_connections (
    id VARCHAR(36) NOT NULL PRIMARY KEY,
    user_id INT NOT NULL,
    name VARCHAR(160) NOT NULL,
    installation_id VARCHAR(120) NOT NULL,
    encrypted_secret TEXT NOT NULL,
    status VARCHAR(24) NOT NULL DEFAULT 'offline',
    extension_version VARCHAR(32) NULL,
    browser_name VARCHAR(32) NULL,
    last_heartbeat_at DATETIME NULL,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    UNIQUE KEY uq_browser_connection_installation (installation_id),
    KEY ix_browser_connections_user_id (user_id),
    CONSTRAINT fk_browser_connections_user
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS browser_accounts (
    id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    connection_id VARCHAR(36) NOT NULL,
    credential_id INT NULL,
    provider VARCHAR(32) NOT NULL,
    external_account_id VARCHAR(190) NOT NULL,
    channel_id VARCHAR(190) NOT NULL DEFAULT '',
    account_name VARCHAR(190) NOT NULL,
    username VARCHAR(190) NULL,
    avatar_url VARCHAR(1000) NULL,
    channel_name VARCHAR(190) NULL,
    session_status VARCHAR(32) NOT NULL DEFAULT 'available',
    is_active TINYINT(1) NOT NULL DEFAULT 0,
    metadata_json TEXT NOT NULL,
    last_verified_at DATETIME NULL,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    UNIQUE KEY uq_browser_account_identity
        (connection_id, provider, external_account_id, channel_id),
    KEY ix_browser_accounts_user_id (user_id),
    KEY ix_browser_accounts_connection_id (connection_id),
    KEY ix_browser_accounts_credential_id (credential_id),
    KEY ix_browser_accounts_provider (provider),
    CONSTRAINT fk_browser_accounts_user
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_browser_accounts_connection
        FOREIGN KEY (connection_id) REFERENCES browser_connections(id) ON DELETE CASCADE,
    CONSTRAINT fk_browser_accounts_credential
        FOREIGN KEY (credential_id) REFERENCES credentials(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS browser_jobs (
    id VARCHAR(36) NOT NULL PRIMARY KEY,
    user_id INT NOT NULL,
    connection_id VARCHAR(36) NOT NULL,
    account_id INT NULL,
    workflow_run_id INT NULL,
    node_id VARCHAR(48) NOT NULL,
    credential_id INT NULL,
    provider VARCHAR(32) NOT NULL,
    operation VARCHAR(80) NOT NULL,
    state VARCHAR(32) NOT NULL DEFAULT 'queued',
    progress INT NOT NULL DEFAULT 0,
    parameters_json LONGTEXT NOT NULL,
    result_json LONGTEXT NULL,
    logs_json LONGTEXT NOT NULL,
    error TEXT NULL,
    idempotency_key VARCHAR(96) NOT NULL,
    timeout_seconds INT NOT NULL DEFAULT 900,
    dispatched_at DATETIME NULL,
    started_at DATETIME NULL,
    finished_at DATETIME NULL,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    UNIQUE KEY uq_browser_job_idempotency (user_id, idempotency_key),
    KEY ix_browser_jobs_user_id (user_id),
    KEY ix_browser_jobs_connection_id (connection_id),
    KEY ix_browser_jobs_account_id (account_id),
    KEY ix_browser_jobs_workflow_run_id (workflow_run_id),
    KEY ix_browser_jobs_state (state),
    KEY ix_browser_jobs_provider (provider),
    CONSTRAINT fk_browser_jobs_user
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_browser_jobs_connection
        FOREIGN KEY (connection_id) REFERENCES browser_connections(id) ON DELETE CASCADE,
    CONSTRAINT fk_browser_jobs_account
        FOREIGN KEY (account_id) REFERENCES browser_accounts(id) ON DELETE SET NULL,
    CONSTRAINT fk_browser_jobs_credential
        FOREIGN KEY (credential_id) REFERENCES credentials(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS browser_audit_logs (
    id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    connection_id VARCHAR(36) NULL,
    job_id VARCHAR(36) NULL,
    event VARCHAR(80) NOT NULL,
    detail_json TEXT NOT NULL,
    created_at DATETIME NOT NULL,
    KEY ix_browser_audit_logs_user_id (user_id),
    KEY ix_browser_audit_logs_connection_id (connection_id),
    KEY ix_browser_audit_logs_job_id (job_id),
    KEY ix_browser_audit_logs_event (event),
    CONSTRAINT fk_browser_audit_user
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_browser_audit_connection
        FOREIGN KEY (connection_id) REFERENCES browser_connections(id) ON DELETE SET NULL,
    CONSTRAINT fk_browser_audit_job
        FOREIGN KEY (job_id) REFERENCES browser_jobs(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
