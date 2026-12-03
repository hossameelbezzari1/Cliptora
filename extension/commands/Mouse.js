// extension/commands/Mouse.js

// ============================================================
// MOUSE COMMAND DEFINITIONS
// ============================================================

export const MOUSE_DEFINITIONS = Object.freeze({

    mouse_move: {
        keyword: 'MOUSEMOVE',
        label: 'Move Mouse',
        category: 'mouse',
        description: 'Move the mouse to a target or coordinates',

        parameters: {
            target: {
                type: 'selector',
                required: false,
            },

            x: {
                type: 'number',
                required: false,
            },

            y: {
                type: 'number',
                required: false,
            },

            steps: {
                type: 'integer',
                required: false,
                default: 1,
                min: 1,
                max: 100,
            },

            timeout_ms: {
                type: 'integer',
                required: false,
                default: 30000,
            },
        },

        recordable: true,
        retryable: true,
        cancellable: true,
    },

    mouse_click: {
        keyword: 'MOUSECLICK',
        label: 'Mouse Click',
        category: 'mouse',
        description: 'Click a target or viewport coordinates',

        parameters: {
            target: {
                type: 'selector',
                required: false,
            },

            x: {
                type: 'number',
                required: false,
            },

            y: {
                type: 'number',
                required: false,
            },

            button: {
                type: 'select',
                options: ['left', 'middle', 'right'],
                default: 'left',
                required: false,
            },

            timeout_ms: {
                type: 'integer',
                required: false,
                default: 30000,
            },
        },

        recordable: true,
        retryable: false,
        cancellable: true,
    },

    mouse_down: {
        keyword: 'MOUSEDOWN',
        label: 'Mouse Down',
        category: 'mouse',
        description: 'Dispatch a mouse button down event',

        parameters: {
            target: {
                type: 'selector',
                required: false,
            },

            x: {
                type: 'number',
                required: false,
            },

            y: {
                type: 'number',
                required: false,
            },

            button: {
                type: 'select',
                options: ['left', 'middle', 'right'],
                default: 'left',
                required: false,
            },

            timeout_ms: {
                type: 'integer',
                required: false,
                default: 30000,
            },
        },

        recordable: true,
        retryable: false,
        cancellable: true,
    },

    mouse_up: {
        keyword: 'MOUSEUP',
        label: 'Mouse Up',
        category: 'mouse',
        description: 'Dispatch a mouse button up event',

        parameters: {
            target: {
                type: 'selector',
                required: false,
            },

            x: {
                type: 'number',
                required: false,
            },

            y: {
                type: 'number',
                required: false,
            },

            button: {
                type: 'select',
                options: ['left', 'middle', 'right'],
                default: 'left',
                required: false,
            },

            timeout_ms: {
                type: 'integer',
                required: false,
                default: 30000,
            },
        },

        recordable: true,
        retryable: false,
        cancellable: true,
    },

    mouse_drag: {
        keyword: 'MOUSEDRAG',
        label: 'Mouse Drag',
        category: 'mouse',
        description: 'Drag between elements or coordinates',

        parameters: {
            target: {
                type: 'selector',
                required: false,
            },

            destination: {
                type: 'selector',
                required: false,
            },

            start_x: {
                type: 'number',
                required: false,
            },

            start_y: {
                type: 'number',
                required: false,
            },

            end_x: {
                type: 'number',
                required: false,
            },

            end_y: {
                type: 'number',
                required: false,
            },

            steps: {
                type: 'integer',
                required: false,
                default: 10,
                min: 1,
                max: 100,
            },

            timeout_ms: {
                type: 'integer',
                required: false,
                default: 30000,
            },
        },

        recordable: true,
        retryable: false,
        cancellable: true,
    },

    scroll: {
        keyword: 'SCROLL',
        label: 'Scroll',
        category: 'mouse',
        description: 'Scroll the page or a specific element',

        parameters: {
            target: {
                type: 'selector',
                required: false,
            },

            pixels: {
                type: 'number',
                required: false,
            },

            delta_x: {
                type: 'number',
                required: false,
                default: 0,
            },

            delta_y: {
                type: 'number',
                required: false,
            },

            timeout_ms: {
                type: 'integer',
                required: false,
                default: 30000,
            },
        },

        recordable: true,
        retryable: false,
        cancellable: true,
    },
})


// ============================================================
// DYNAMIC COMMAND REGISTRY
// ============================================================

export const MOUSE_COMMANDS = new Set(
    Object.keys(MOUSE_DEFINITIONS),
)

export const MOUSE_SCHEMAS = Object.freeze(
    Object.fromEntries(
        Object.entries(MOUSE_DEFINITIONS).map(
            ([command, definition]) => {

                const required = []
                const optional = []

                for (
                    const [name, field]
                    of Object.entries(definition.parameters)
                ) {
                    if (field.required) {
                        required.push(name)
                    } else {
                        optional.push(name)
                    }
                }

                return [
                    command,
                    [required, optional],
                ]
            },
        ),
    ),
)

export const MOUSE_ALIASES = Object.freeze(
    Object.fromEntries(
        Object.entries(MOUSE_DEFINITIONS).map(
            ([command, definition]) => [
                definition.keyword,
                command,
            ],
        ),
    ),
)


// ============================================================
// ERRORS
// ============================================================

function fail(
    message,
    code = 'invalid_command',
) {
    throw Object.assign(
        new Error(message),
        { code },
    )
}


// ============================================================
// VALIDATION HELPERS
// ============================================================

const own = (object, key) =>
    Object.prototype.hasOwnProperty.call(object, key)

function isNumber(value) {
    return (
        typeof value === 'number' &&
        Number.isFinite(value)
    )
}

function validateSelector(value) {

    if (typeof value === 'string') {
        if (!value.trim() || value.length > 2000) {
            fail('Invalid mouse selector')
        }

        return
    }

    if (
        !value ||
        typeof value !== 'object' ||
        Array.isArray(value)
    ) {
        fail('Invalid mouse target')
    }

    const strategies = [
        'css',
        'xpath',
        'text',
        'label',
        'placeholder',
        'role',
        'reference',
    ]

    if (
        !strategies.includes(
            value.strategy || 'css',
        )
    ) {
        fail('Unsupported selector strategy')
    }

    if (
        typeof value.value !== 'string' ||
        !value.value.trim() ||
        value.value.length > 2000
    ) {
        fail('Invalid selector value')
    }
}

function validateField(
    name,
    value,
    definition,
) {

    switch (definition.type) {

        case 'selector':

            validateSelector(value)

            break

        case 'number':

            if (!isNumber(value)) {
                fail(`Invalid number: ${name}`)
            }

            break

        case 'integer':

            if (!Number.isInteger(value)) {
                fail(`Invalid integer: ${name}`)
            }

            break

        case 'select':

            if (!definition.options.includes(value)) {
                fail(`Invalid option: ${name}`)
            }

            break

        default:

            fail(`Unknown parameter type: ${name}`)
    }

    if (
        definition.min !== undefined &&
        value < definition.min
    ) {
        fail(`${name} is below minimum`)
    }

    if (
        definition.max !== undefined &&
        value > definition.max
    ) {
        fail(`${name} exceeds maximum`)
    }
}

function assertCoordinates(parameters, x, y) {

    const hasX = own(parameters, x)
    const hasY = own(parameters, y)

    if (hasX !== hasY) {
        fail(`Both ${x} and ${y} are required`)
    }

    if (
        hasX &&
        (
            !isNumber(parameters[x]) ||
            !isNumber(parameters[y]) ||
            parameters[x] < 0 ||
            parameters[y] < 0
        )
    ) {
        fail('Invalid viewport coordinates')
    }

    return hasX && hasY
}


// ============================================================
// VALIDATE MOUSE COMMAND
// ============================================================

export function validateMouseCommand(
    command,
    parameters = {},
) {

    if (!own(MOUSE_DEFINITIONS, command)) {
        fail(
            `Unsupported mouse command: ${command}`,
            'unsupported_operation',
        )
    }

    if (
        !parameters ||
        typeof parameters !== 'object' ||
        Array.isArray(parameters)
    ) {
        fail('Invalid mouse parameters')
    }

    const definition = MOUSE_DEFINITIONS[command]

    const output = { ...parameters }

    for (
        const [name, value]
        of Object.entries(output)
    ) {

        if (!own(definition.parameters, name)) {
            fail(`Unknown mouse parameter: ${name}`)
        }

        validateField(
            name,
            value,
            definition.parameters[name],
        )
    }

    for (
        const [name, field]
        of Object.entries(definition.parameters)
    ) {

        if (field.required && !own(output, name)) {
            fail(`Missing mouse parameter: ${name}`)
        }
    }

    if (
        own(output, 'timeout_ms') &&
        (
            output.timeout_ms < 100 ||
            output.timeout_ms > 600000
        )
    ) {
        fail('Invalid mouse timeout')
    }

    switch (command) {

        case 'mouse_move':
        case 'mouse_click':
        case 'mouse_down':
        case 'mouse_up': {

            const coordinates = assertCoordinates(
                output,
                'x',
                'y',
            )

            const hasTarget = own(output, 'target')

            if (!hasTarget && !coordinates) {
                fail('Mouse target or coordinates required')
            }

            if (hasTarget && coordinates) {
                fail('Choose a target or coordinates, not both')
            }

            break
        }

        case 'mouse_drag': {

            const start = assertCoordinates(
                output,
                'start_x',
                'start_y',
            )

            const end = assertCoordinates(
                output,
                'end_x',
                'end_y',
            )

            if (!output.target && !start) {
                fail('Drag source required')
            }

            if (!output.destination && !end) {
                fail('Drag destination required')
            }

            if (output.target && start) {
                fail('Choose one drag source')
            }

            if (output.destination && end) {
                fail('Choose one drag destination')
            }

            break
        }

        case 'scroll':

            if (
                own(output, 'pixels') &&
                own(output, 'delta_y')
            ) {
                fail('Choose pixels or delta_y, not both')
            }

            if (
                !own(output, 'pixels') &&
                !own(output, 'delta_y') &&
                !own(output, 'delta_x')
            ) {
                output.delta_y = 600
            }

            break
    }

    return output
}


// ============================================================
// DYNAMIC COMMAND CATALOG
// ============================================================

export function getMouseCapabilities() {

    return Object.entries(
        MOUSE_DEFINITIONS,
    ).map(([command, definition]) => ({

        command,

        keyword: definition.keyword,

        label: definition.label,

        category: definition.category,

        description: definition.description,

        parameters: Object.entries(
            definition.parameters,
        ).map(([name, field]) => ({
            name,
            ...field,
        })),

        recordable: definition.recordable,

        retryable: definition.retryable,

        cancellable: definition.cancellable,

        input_mode: 'synthetic_dom_events',

        native_input: false,
    }))
}


// ============================================================
// EXECUTION ADAPTER
// ============================================================

export async function executeMouse(
    command,
    parameters,
    context,
    executeExisting,
) {

    if (context?.signal?.aborted) {
        fail(
            'Mouse command cancelled',
            'cancelled',
        )
    }

    if (typeof executeExisting !== 'function') {
        fail(
            'Mouse execution engine unavailable',
            'executor_unavailable',
        )
    }

    const validated = validateMouseCommand(
        command,
        parameters,
    )

    if (!context?.session) {
        fail(
            'Browser session unavailable',
            'invalid_session',
        )
    }

    const tabId = context.sessions.assertTab(
        context.session,
    )

    const tab = await chrome.tabs.get(tabId)

    context.tabs.assertAllowed(
        tab.url,
        context.allowedHosts,
    )

    const frameId =
        context.session.activeFrameId || 0

    const frames =
        await chrome.webNavigation.getAllFrames({
            tabId,
        })

    const frame = frames?.find(
        item => item.frameId === frameId,
    )

    if (!frame) {
        fail(
            'Mouse target frame unavailable',
            'frame_not_found',
        )
    }

    context.tabs.assertAllowed(
        frame.url,
        context.allowedHosts,
    )

    // The existing executor currently supports
    // synthetic DOM input, not native OS input.

    if (
        command === 'mouse_drag' &&
        !validated.target
    ) {
        fail(
            'Coordinate-only drag is not supported by the current engine',
            'unsupported_operation',
        )
    }

    if (
        command === 'mouse_click' &&
        validated.button &&
        validated.button !== 'left'
    ) {
        fail(
            'Use right_click for right-button clicks',
            'unsupported_operation',
        )
    }

    if (validated.button === 'middle') {
        fail(
            'Middle-button input is not supported',
            'unsupported_operation',
        )
    }

    if (
        validated.steps !== undefined &&
        validated.steps > 1
    ) {
        fail(
            'Multi-step mouse movement is not supported by the current engine',
            'unsupported_operation',
        )
    }

    if (context.signal?.aborted) {
        fail(
            'Mouse command cancelled',
            'cancelled',
        )
    }

    const result = await executeExisting(
        command,
        validated,
    )

    if (context.signal?.aborted) {
        fail(
            'Mouse command cancelled',
            'cancelled',
        )
    }

    return {
        ...result,

        command,

        tab_id: tabId,

        frame_id: frameId,

        input_mode: 'synthetic_dom_events',
    }
}