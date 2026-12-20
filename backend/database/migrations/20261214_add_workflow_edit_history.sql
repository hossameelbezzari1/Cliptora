ALTER TABLE workflow_versions
    ADD COLUMN action_label VARCHAR(160) NOT NULL DEFAULT 'Edited workflow' AFTER name;

UPDATE workflow_versions
SET action_label = CASE
    WHEN version = 1 THEN 'Created workflow'
    ELSE 'Edited workflow'
END;
