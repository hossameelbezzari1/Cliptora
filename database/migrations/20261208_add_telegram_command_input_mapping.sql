ALTER TABLE telegram_bot_commands
    ADD COLUMN input_mapping_json TEXT NULL AFTER default_parameters_json;

UPDATE telegram_bot_commands
SET input_mapping_json = '{}'
WHERE input_mapping_json IS NULL;
