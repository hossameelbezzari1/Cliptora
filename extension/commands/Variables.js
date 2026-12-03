export const VARIABLE_SCHEMAS = Object.freeze({
    set_variable: [['name', 'value'], []],
    get_variable: [['name'], []],
    delete_variable: [['name'], []],
    list_variables: [[], []],
    clear_variables: [[], []],
    variable_exists: [['name'], []],
})

export const VARIABLE_COMMANDS = new Set(
    Object.keys(VARIABLE_SCHEMAS)
)

