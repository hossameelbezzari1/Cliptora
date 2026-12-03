export const LOGIC_SCHEMAS = Object.freeze({
    compare_values: [
        ['left', 'operator', 'right'],
        [],
    ],

    assert_value: [
        ['left', 'operator', 'right'],
        ['message'],
    ],

    random_wait: [
        ['min_ms', 'max_ms'],
        [],
    ],

    evaluate_condition: [
        ['condition'],
        [],
    ],

    assert_condition: [
        ['condition'],
        ['message'],
    ],

    calculate_value: [
        ['left', 'operator', 'right'],
        [],
    ],

    coalesce_values: [
        ['values'],
        [],
    ],
})

export const LOGIC_COMMANDS = new Set(
    Object.keys(LOGIC_SCHEMAS),
)

function fail(message, code = 'invalid_command') {
    throw Object.assign(new Error(message), { code })
}

function assertNotCancelled(context) {
    if (context?.signal?.aborted) {
        fail('Command cancelled', 'cancelled')
    }
}

function toNumber(value) {
    if (
        value === null ||
        value === undefined ||
        typeof value === 'boolean' ||
        (
            typeof value === 'string' &&
            !value.trim()
        )
    ) {
        fail('Invalid numeric value')
    }

    const number = Number(value)

    if (!Number.isFinite(number)) {
        fail('Invalid numeric value')
    }

    return number
}

function isEmpty(value) {
    if (value == null) return true

    if (typeof value === 'string') {
        return value.trim().length === 0
    }

    if (Array.isArray(value)) {
        return value.length === 0
    }

    if (typeof value === 'object') {
        return Object.keys(value).length === 0
    }

    return false
}

function deepEqual(left, right, depth = 0) {
    if (depth > 30) {
        fail('Maximum comparison depth exceeded')
    }

    if (Object.is(left, right)) {
        return true
    }

    if (
        left === null ||
        right === null ||
        typeof left !== 'object' ||
        typeof right !== 'object'
    ) {
        return false
    }

    if (Array.isArray(left) !== Array.isArray(right)) {
        return false
    }

    const leftKeys = Object.keys(left)
    const rightKeys = Object.keys(right)

    if (leftKeys.length !== rightKeys.length) {
        return false
    }

    return leftKeys.every(key =>
        Object.prototype.hasOwnProperty.call(right, key) &&
        deepEqual(left[key], right[key], depth + 1)
    )
}

const operators = Object.freeze({
    equals: (a, b) => a === b,

    '==': (a, b) => a === b,

    not_equals: (a, b) => a !== b,

    '!=': (a, b) => a !== b,

    deep_equals: (a, b) => deepEqual(a, b),

    deep_not_equals: (a, b) => !deepEqual(a, b),

    greater_than: (a, b) => toNumber(a) > toNumber(b),

    '>': (a, b) => toNumber(a) > toNumber(b),

    greater_or_equal: (a, b) => toNumber(a) >= toNumber(b),

    '>=': (a, b) => toNumber(a) >= toNumber(b),

    less_than: (a, b) => toNumber(a) < toNumber(b),

    '<': (a, b) => toNumber(a) < toNumber(b),

    less_or_equal: (a, b) => toNumber(a) <= toNumber(b),

    '<=': (a, b) => toNumber(a) <= toNumber(b),

    contains: (a, b) => Array.isArray(a)
        ? a.some(item => deepEqual(item, b))
        : String(a).includes(String(b)),

    not_contains: (a, b) => !compare(a, 'contains', b),

    starts_with: (a, b) => String(a).startsWith(String(b)),

    ends_with: (a, b) => String(a).endsWith(String(b)),

    equals_ignore_case: (a, b) =>
        String(a).toLowerCase() === String(b).toLowerCase(),

    contains_ignore_case: (a, b) =>
        String(a).toLowerCase().includes(
            String(b).toLowerCase(),
        ),

    is_empty: value => isEmpty(value),

    is_not_empty: value => !isEmpty(value),

    is_null: value => value === null,

    is_not_null: value => value != null,

    is_true: value => value === true,

    is_false: value => value === false,

    is_array: value => Array.isArray(value),

    is_number: value =>
        typeof value === 'number' &&
        Number.isFinite(value),

    is_string: value => typeof value === 'string',

    is_boolean: value => typeof value === 'boolean',

    in: (a, b) =>
        Array.isArray(b) &&
        b.some(item => deepEqual(item, a)),

    not_in: (a, b) =>
        Array.isArray(b) &&
        !b.some(item => deepEqual(item, a)),

    between: (value, range) => {
        if (!Array.isArray(range) || range.length !== 2) {
            fail('Between requires [minimum, maximum]')
        }

        const number = toNumber(value)
        const min = toNumber(range[0])
        const max = toNumber(range[1])

        if (min > max) {
            fail('Invalid comparison range')
        }

        return number >= min && number <= max
    },
})

export const COMPARISON_OPERATORS = Object.freeze(
    Object.keys(operators),
)

export function compare(left, operator, right) {
    if (
        !Object.prototype.hasOwnProperty.call(
            operators,
            operator,
        )
    ) {
        fail(`Unsupported operator: ${operator}`)
    }

    return operators[operator](left, right)
}

export function evaluateCondition(condition) {
    let visited = 0

    function evaluate(node, depth = 0) {
        visited += 1

        if (depth > 20 || visited > 500) {
            fail('Condition complexity limit exceeded')
        }

        if (typeof node === 'boolean') {
            return node
        }

        if (
            !node ||
            typeof node !== 'object' ||
            Array.isArray(node)
        ) {
            fail('Invalid condition')
        }

        const groups = ['all', 'any', 'not'].filter(
            key => Object.prototype.hasOwnProperty.call(
                node,
                key,
            ),
        )

        if (groups.length > 1) {
            fail('Ambiguous condition group')
        }

        if (groups.length && 'operator' in node) {
            fail('Condition cannot mix groups and operators')
        }

        if ('all' in node) {
            if (
                !Array.isArray(node.all) ||
                node.all.length === 0 ||
                node.all.length > 100
            ) {
                fail('Invalid all condition')
            }

            return node.all.every(
                child => evaluate(child, depth + 1),
            )
        }

        if ('any' in node) {
            if (
                !Array.isArray(node.any) ||
                node.any.length === 0 ||
                node.any.length > 100
            ) {
                fail('Invalid any condition')
            }

            return node.any.some(
                child => evaluate(child, depth + 1),
            )
        }

        if ('not' in node) {
            return !evaluate(node.not, depth + 1)
        }

        if (
            typeof node.operator !== 'string' ||
            !Object.prototype.hasOwnProperty.call(
                node,
                'left',
            )
        ) {
            fail('Invalid comparison condition')
        }

        return compare(
            node.left,
            node.operator,
            node.right,
        )
    }

    return evaluate(condition)
}

export function calculate(left, operator, right) {
    const a = toNumber(left)
    const b = toNumber(right)

    let result

    switch (operator) {
        case 'add':
        case '+':
            result = a + b
            break

        case 'subtract':
        case '-':
            result = a - b
            break

        case 'multiply':
        case '*':
            result = a * b
            break

        case 'divide':
        case '/':
            if (b === 0) fail('Division by zero')
            result = a / b
            break

        case 'modulo':
        case '%':
            if (b === 0) fail('Modulo by zero')
            result = a % b
            break

        case 'power':
        case '**':
            result = Math.pow(a, b)
            break

        case 'minimum':
            result = Math.min(a, b)
            break

        case 'maximum':
            result = Math.max(a, b)
            break

        default:
            fail(`Unsupported calculation: ${operator}`)
    }

    if (!Number.isFinite(result)) {
        fail('Calculation produced an invalid result')
    }

    return result
}

async function cancellableWait(duration, signal) {
    if (signal?.aborted) {
        fail('Command cancelled', 'cancelled')
    }

    return new Promise((resolve, reject) => {
        const cleanup = () => {
            signal?.removeEventListener('abort', onAbort)
        }

        const timer = setTimeout(() => {
            cleanup()
            resolve()
        }, duration)

        function onAbort() {
            clearTimeout(timer)
            cleanup()

            reject(
                Object.assign(
                    new Error('Command cancelled'),
                    { code: 'cancelled' },
                ),
            )
        }

        signal?.addEventListener(
            'abort',
            onAbort,
            { once: true },
        )
    })
}

export async function executeLogic(
    command,
    parameters = {},
    context,
) {
    assertNotCancelled(context)

    switch (command) {
        case 'compare_values':
        case 'assert_value': {
            const result = compare(
                parameters.left,
                parameters.operator,
                parameters.right,
            )

            if (
                command === 'assert_value' &&
                !result
            ) {
                fail(
                    parameters.message || 'Assertion failed',
                    'assertion_failed',
                )
            }

            return { result }
        }

        case 'evaluate_condition':
        case 'assert_condition': {
            const result = evaluateCondition(
                parameters.condition,
            )

            if (
                command === 'assert_condition' &&
                !result
            ) {
                fail(
                    parameters.message || 'Condition failed',
                    'assertion_failed',
                )
            }

            return { result }
        }

        case 'calculate_value': {
            return {
                result: calculate(
                    parameters.left,
                    parameters.operator,
                    parameters.right,
                ),
            }
        }

        case 'coalesce_values': {
            if (
                !Array.isArray(parameters.values) ||
                parameters.values.length > 500
            ) {
                fail('Invalid values array')
            }

            const result = parameters.values.find(
                value => value !== null &&
                    value !== undefined,
            )

            return {
                result: result ?? null,
                found: result !== undefined,
            }
        }

        case 'random_wait': {
            const min = Number(parameters.min_ms)
            const max = Number(parameters.max_ms)

            const timeout = Number(
                context?.timeoutMs ?? 30000,
            )

            if (
                !Number.isInteger(min) ||
                !Number.isInteger(max) ||
                !Number.isFinite(timeout) ||
                min < 0 ||
                max < min ||
                max > Math.min(timeout, 2147483647)
            ) {
                fail('Invalid random wait range')
            }

            const duration = Math.floor(
                min + Math.random() * (max - min + 1),
            )

            await cancellableWait(
                duration,
                context?.signal,
            )

            return {
                waited_ms: duration,
            }
        }

        default:
            fail(
                `Unsupported logic command: ${command}`,
                'unsupported_operation',
            )
    }
}
