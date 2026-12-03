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

const sessions = new Map()

function getVariables(sessionId) {
    if (!sessions.has(sessionId)) {
        sessions.set(sessionId, new Map())
    }

    return sessions.get(sessionId)
}

function validateName(name) {
    if (
        typeof name !== 'string' ||
        !/^[A-Za-z_][A-Za-z0-9_.-]{0,100}$/.test(name)
    ) {
        throw new Error('Invalid variable name')
    }
}

export function executeVariables(command, parameters, context) {
    const sessionId = context.session.id
    const variables = getVariables(sessionId)
    const { name, value } = parameters

    if (name !== undefined) {
        validateName(name)
    }

    switch (command) {
        case 'set_variable':
            if (!variables.has(name) && variables.size >= 200) {
                throw new Error('Variable limit exceeded')
            }

            variables.set(name, value)
            return { name, value }

        case 'get_variable':
            return {
                name,
                value: variables.get(name) ?? null,
                exists: variables.has(name),
            }

        case 'delete_variable':
            return {
                name,
                deleted: variables.delete(name),
            }

        case 'variable_exists':
            return {
                name,
                exists: variables.has(name),
            }

        case 'list_variables':
            return {
                variables: Object.fromEntries(variables),
                count: variables.size,
            }

        case 'clear_variables':
            variables.clear()
            return { cleared: true }

        default:
            throw new Error(`Unknown variable command: ${command}`)
    }
}