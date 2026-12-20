CREATE TABLE IF NOT EXISTS workflow_form_drafts (
    project_link_id INT NOT NULL,
    node_id VARCHAR(48) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL,
    fields JSON NOT NULL,
    updated_at DATETIME NOT NULL,
    PRIMARY KEY (project_link_id, node_id),
    FOREIGN KEY (project_link_id) REFERENCES workflow_project_links(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
