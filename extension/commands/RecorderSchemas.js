export const RECORDER_SCHEMAS = Object.freeze({
    recorder_start: [[], []],
    recorder_stop: [[], []],
    recorder_pause: [[], []],
    recorder_resume: [[], []],
    recorder_status: [[], []],

    recorder_clear: [[], []],
    recorder_count: [[], []],

    recorder_get_commands: [
        [],
        ['offset', 'limit'],
    ],

    recorder_get_command: [
        ['index'],
        [],
    ],

    recorder_add_command: [
        ['item'],
        [],
    ],

    recorder_insert_command: [
        ['index', 'item'],
        [],
    ],

    recorder_update_command: [
        ['index', 'item'],
        [],
    ],

    recorder_delete_command: [
        ['index'],
        [],
    ],

    recorder_move_command: [
        ['from_index', 'to_index'],
        [],
    ],

    recorder_duplicate_command: [
        ['index'],
        [],
    ],

    recorder_import: [
        ['commands'],
        [],
    ],

    recorder_export: [[], []],
})

export const RECORDER_COMMANDS = new Set(
    Object.keys(RECORDER_SCHEMAS),
)

