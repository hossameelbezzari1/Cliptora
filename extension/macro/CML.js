import {
    COMMAND_SCHEMAS,
    validateCommand,
    PROTOCOL_VERSION,
} from '../core/CommandRegistry.js'
import { MOUSE_ALIASES } from '../commands/Mouse.js'

import { compare } from '../commands/Logic.js'

const own = (object, key) =>
    Object.prototype.hasOwnProperty.call(object, key)

const namePattern = /^[A-Za-z_][A-Za-z0-9_]{0,63}$/

const refPattern =
    /\{\{([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)*)\}\}/g

const forbidden =
    /^(?:cookies_|storage_|session_|recorder_|macro_|discover_accounts$|switch_account$|get_current_account$|verify_account$|get_session_status$)/

const aliases = Object.freeze({
    ...MOUSE_ALIASES,
    URL: 'navigate',
    REFRESH: 'reload',
    DOUBLECLICK: 'double_click',
    RIGHTCLICK: 'right_click',
    EXTRACT: 'extract_text',
    COUNT: 'count_elements',
    FIND: 'find_element',
    FINDALL: 'find_elements',
    ATTRIBUTE: 'get_attribute',
    UPLOAD: 'upload_file',
    WAITREADY: 'wait_for_page_ready',
    WAITVISIBLE: 'wait_for_element',
    WAITHIDDEN: 'wait_for_element',
    WAITURL: 'wait_for_navigation',
    WAITTEXT: 'wait_for_text',
    GETURL: 'get_url',
    GETTITLE: 'get_title',
    WAITDOWNLOAD: 'wait_for_download',
})

const selectors = [
    'CSS',
    'XPATH',
    'TEXT',
    'LABEL',
    'PLACEHOLDER',
    'REFERENCE',
    'ROLE',
    'ID',
    'NAME',
]

function error(
    message,
    line,
    code = 'invalid_macro',
) {
    return Object.assign(
        new Error(
            line ? `Line ${line}: ${message}` : message,
        ),
        { code, line },
    )
}

function assertName(name, line) {
    if (
        !namePattern.test(name) ||
        ['__proto__', 'constructor', 'prototype'].includes(name)
    ) {
        throw error('Invalid variable name', line)
    }

    return name
}

// =============================================
// TOKENIZER
// =============================================

function tokens(source, line) {
    const output = []

    let index = 0

    while (index < source.length) {
        while (
            /\s/.test(source[index] || '') &&
            index < source.length
        ) {
            index++
        }

        if (index >= source.length) break

        const start = index

        let quote = false
        let escaped = false
        let depth = 0

        for (; index < source.length; index++) {
            const char = source[index]

            if (quote) {
                if (escaped) {
                    escaped = false
                } else if (char === '\\') {
                    escaped = true
                } else if (char === '"') {
                    quote = false
                }

                continue
            }

            if (char === '"') {
                quote = true
            } else if (char === '[' || char === '{') {
                depth++
            } else if (char === ']' || char === '}') {
                if (--depth < 0) {
                    throw error('Unbalanced value', line)
                }
            } else if (/\s/.test(char) && depth === 0) {
                break
            }
        }

        if (quote || depth) {
            throw error(
                'Unclosed quoted or structured value',
                line,
            )
        }

        output.push(source.slice(start, index))
    }

    return output
}

// =============================================
// VALUES
// =============================================

function literal(raw, line) {
    if (raw === undefined || raw === '') {
        throw error('Missing value', line)
    }

    if (
        /^\{\{[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)*\}\}$/
            .test(raw)
    ) {
        return raw
    }

    if (
        /^["\[{]/.test(raw) ||
        /^(?:true|false|null|-?\d+(?:\.\d+)?(?:e[+-]?\d+)?)$/i
            .test(raw)
    ) {
        try {
            return JSON.parse(raw)
        } catch {
            throw error('Invalid literal', line)
        }
    }

    return raw
}

function assignments(parts, line) {
    const result = Object.create(null)

    for (const part of parts) {
        const index = part.indexOf('=')

        if (index < 1) {
            throw error(
                `Expected NAME=VALUE: ${part}`,
                line,
            )
        }

        const key = part.slice(0, index).toUpperCase()

        if (
            !/^[A-Z_][A-Z0-9_]*$/.test(key) ||
            own(result, key)
        ) {
            throw error(
                `Invalid or duplicate argument: ${key}`,
                line,
            )
        }

        result[key] = literal(
            part.slice(index + 1),
            line,
        )
    }

    return result
}

// =============================================
// DYNAMIC VARIABLE RESOLUTION
// =============================================

function readRef(variables, path, line) {
    let value = variables

    for (const key of path.split('.')) {
        if (
            ['__proto__', 'constructor', 'prototype'].includes(key) ||
            value == null ||
            !own(value, key)
        ) {
            throw error(`Unknown variable: ${path}`, line)
        }

        value = value[key]
    }

    return value
}

function resolve(value, variables, line, depth = 0) {
    if (depth > 30) {
        throw error('Value nesting limit exceeded', line)
    }

    if (typeof value === 'string') {
        const exact = value.match(/^\{\{([\w.]+)\}\}$/)

        if (exact) {
            return readRef(
                variables,
                exact[1],
                line,
            )
        }

        return value.replace(
            refPattern,
            (_, path) => {
                const resolved = readRef(
                    variables,
                    path,
                    line,
                )

                return typeof resolved === 'object'
                    ? JSON.stringify(resolved)
                    : String(resolved)
            },
        )
    }

    if (Array.isArray(value)) {
        return value.map(item =>
            resolve(item, variables, line, depth + 1),
        )
    }

    if (value && typeof value === 'object') {
        return Object.fromEntries(
            Object.entries(value).map(([key, item]) => [
                key,
                resolve(
                    item,
                    variables,
                    line,
                    depth + 1,
                ),
            ]),
        )
    }

    return value
}

// =============================================
// DYNAMIC COMMAND CATALOG
// =============================================

export function catalog() {
    return Object.entries(COMMAND_SCHEMAS)
        .filter(([name]) => !forbidden.test(name))
        .map(([name, [required, optional]]) => ({
            name,

            keyword:
                Object.keys(aliases).find(
                    key => aliases[key] === name,
                ) || name.toUpperCase(),

            required,
            optional,
        }))
}

// =============================================
// CONDITIONS
// =============================================

function condition(parts, line) {
    if (parts.length === 1) {
        return {
            left: literal(parts[0], line),
        }
    }

    if (parts.length !== 3) {
        throw error(
            'Use IF value or IF left operator right',
            line,
        )
    }

    return {
        left: literal(parts[0], line),
        operator: parts[1],
        right: literal(parts[2], line),
    }
}

// =============================================
// PARSER
// =============================================

export function parse(source) {
    if (
        typeof source !== 'string' ||
        source.length > 64000
    ) {
        throw error('Script exceeds 64000 characters')
    }

    const root = []
    const stack = [{ body: root }]
    const inputs = []

    let count = 0

    for (const [index, raw] of source.split(/\r?\n/).entries()) {
        const line = index + 1
        const text = raw.trim()

        if (
            !text ||
            text.startsWith('#') ||
            text.startsWith("'") ||
            text.startsWith('//')
        ) {
            continue
        }

        if (++count > 1000) {
            throw error('Too many instructions', line)
        }

        const [first, ...parts] = tokens(text, line)
        const op = first.toUpperCase()
        const top = stack.at(-1)

        const push = node =>
            top.body.push({ line, ...node })

        // VERSION

        if (op === 'VERSION') {
            if (parts.join(' ') !== '1.0') {
                throw error(
                    'Unsupported CML version',
                    line,
                )
            }

            continue
        }

        // INPUT

        if (op === 'INPUT') {
            if (
                stack.length !== 1 ||
                parts.length !== 1
            ) {
                throw error(
                    'INPUT requires one name at top level',
                    line,
                )
            }

            const name = assertName(parts[0], line)

            if (inputs.includes(name)) {
                throw error('Duplicate input', line)
            }

            inputs.push(name)

            continue
        }

        // CONTROL FLOW

        if (
            ['IF', 'WHILE', 'LOOP', 'FOREACH'].includes(op)
        ) {
            const node = {
                line,
                op,
                body: [],
            }

            if (op === 'IF' || op === 'WHILE') {
                node.condition = condition(parts, line)
            }

            if (op === 'LOOP') {
                if (parts.length !== 1) {
                    throw error(
                        'LOOP requires a count',
                        line,
                    )
                }

                node.count = literal(parts[0], line)
            }

            if (op === 'FOREACH') {
                if (
                    parts.length !== 3 ||
                    parts[1].toUpperCase() !== 'IN'
                ) {
                    throw error(
                        'Use FOREACH item IN value',
                        line,
                    )
                }

                node.name = assertName(parts[0], line)
                node.values = literal(parts[2], line)
            }

            top.body.push(node)
            stack.push(node)

            if (stack.length > 21) {
                throw error(
                    'Nesting limit exceeded',
                    line,
                )
            }

            continue
        }

        // ELSE

        if (op === 'ELSE') {
            if (
                top.op !== 'IF' ||
                top.otherwise ||
                parts.length
            ) {
                throw error('Unexpected ELSE', line)
            }

            top.otherwise = []

            stack[stack.length - 1] = {
                ...top,
                body: top.otherwise,
                otherwise: top.otherwise,
            }

            continue
        }

        // END BLOCK

        if (
            [
                'ENDIF',
                'ENDWHILE',
                'ENDLOOP',
                'ENDFOREACH',
            ].includes(op)
        ) {
            if (
                stack.length === 1 ||
                top.op !== op.slice(3) ||
                parts.length
            ) {
                throw error(`Unexpected ${op}`, line)
            }

            stack.pop()

            continue
        }

        // SET / RETURN

        if (op === 'SET' || op === 'RETURN') {
            const values = Object.create(null)

            for (const part of parts) {
                const index = part.indexOf('=')

                const key = assertName(
                    part.slice(0, index),
                    line,
                )

                if (index < 1 || own(values, key)) {
                    throw error('Invalid assignment', line)
                }

                values[key] = literal(
                    part.slice(index + 1),
                    line,
                )
            }

            if (!parts.length) {
                throw error('Expected assignment', line)
            }

            push({ op, values })

            continue
        }

        // BREAK / CONTINUE

        if (['BREAK', 'CONTINUE'].includes(op)) {
            if (
                parts.length ||
                !stack.some(item =>
                    ['LOOP', 'WHILE', 'FOREACH'].includes(
                        item.op,
                    ),
                )
            ) {
                throw error(`${op} outside loop`, line)
            }

            push({ op })

            continue
        }

        // LOG / THROW

        if (op === 'LOG' || op === 'THROW') {
            const args = assignments(parts, line)

            if (
                !own(args, 'MESSAGE') ||
                Object.keys(args).length !== 1
            ) {
                throw error('Expected MESSAGE=', line)
            }

            push({
                op,
                message: args.MESSAGE,
            })

            continue
        }

        // ASSERT

        if (op === 'ASSERT') {
            push({
                op,
                condition: condition(parts, line),
            })

            continue
        }

        // DYNAMIC BROWSER COMMANDS

        let command = own(aliases, op)
            ? aliases[op]
            : op.toLowerCase()

        const args = assignments(parts, line)

        if (['TAB', 'WINDOW', 'FRAME'].includes(op)) {
            const group = {
                TAB: {
                    OPEN: 'new_tab',
                    SELECT: 'switch_tab',
                    CLOSE: 'close_tab',
                    LIST: 'list_tabs',
                },

                WINDOW: {
                    OPEN: 'new_window',
                    SELECT: 'switch_window',
                    CLOSE: 'close_window',
                    LIST: 'list_windows',
                },

                FRAME: {
                    SELECT: 'switch_frame',
                    MAIN: 'switch_to_main_frame',
                    LIST: 'list_frames',
                },
            }[op]

            const action = String(
                args.ACTION || '',
            ).toUpperCase()

            command = group[action]

            delete args.ACTION
        }

        if (
            !command ||
            !own(COMMAND_SCHEMAS, command) ||
            forbidden.test(command)
        ) {
            throw error(
                `Unsupported command: ${op}`,
                line,
            )
        }

        push({
            op: 'COMMAND',
            command,
            args,
            keyword: op,
        })
    }

    if (stack.length !== 1) {
        throw error(
            `Missing END${stack.at(-1).op}`,
            stack.at(-1).line,
        )
    }

    return {
        inputs,
        body: root,
    }
}

// =============================================
// COMMAND COMPILER
// =============================================

function prepare(node, variables, context) {
    const args = resolve(
        node.args,
        variables,
        node.line,
    )

    const params = Object.create(null)

    const { command, keyword } = node

    const output = args.AS

    delete args.AS

    if (output !== undefined) {
        assertName(output, node.line)
    }

    const field = args.RESULT

    delete args.RESULT

    if (
        field !== undefined &&
        (typeof field !== 'string' || !output)
    ) {
        throw error(
            'RESULT requires AS and a field path',
            node.line,
        )
    }

    const timeout =
        args.TIMEOUT === undefined
            ? Math.min(context.timeoutMs, 30000)
            : Number(args.TIMEOUT) * 1000

    delete args.TIMEOUT

    const [required, optional] =
        COMMAND_SCHEMAS[command]

    const keys = [...required, ...optional]

    // SELECTORS

    const candidates = selectors.filter(
        key => own(args, key) && keys.includes('target'),
    )

    if (candidates.length > 1) {
        throw error('Choose one selector', node.line)
    }

    if (candidates.length) {
        const key = candidates[0]
        const value = args[key]

        delete args[key]

        if (typeof value !== 'string' || !value) {
            throw error('Invalid selector', node.line)
        }

        if (key === 'CSS') {
            params.target = value
        } else if (key === 'ID' || key === 'NAME') {
            params.target =
                `[${key.toLowerCase()}="${CSS.escape(value)}"]`
        } else {
            params.target = {
                strategy: key.toLowerCase(),
                value,
            }

            if (
                key === 'ROLE' &&
                own(args, 'ARIA_NAME')
            ) {
                params.target.name = args.ARIA_NAME

                delete args.ARIA_NAME
            }
        }
    }

    // URL

    if (keyword === 'URL' && own(args, 'GOTO')) {
        params.url = args.GOTO

        delete args.GOTO
    }

    // UPLOAD

    if (keyword === 'UPLOAD' && own(args, 'FILE')) {
        params.media_url = args.FILE

        delete args.FILE
    }

    // WAIT

    if (command === 'wait' && own(args, 'SECONDS')) {
        params.milliseconds =
            Number(args.SECONDS) * 1000

        delete args.SECONDS
    }

    if (
        keyword === 'WAITVISIBLE' ||
        keyword === 'WAITHIDDEN'
    ) {
        params.state =
            keyword === 'WAITVISIBLE'
                ? 'visible'
                : 'hidden'
    }

    // DYNAMIC PARAMETERS

    for (const [key, value] of Object.entries(args)) {
        const parameter = key.toLowerCase()

        if (
            !keys.includes(parameter) ||
            own(params, parameter)
        ) {
            throw error(
                `Unknown or duplicate argument: ${key}`,
                node.line,
            )
        }

        params[parameter] = value
    }

    // VALIDATION

    if (
        !Number.isInteger(timeout) ||
        timeout < 100 ||
        timeout > context.timeoutMs
    ) {
        throw error('Invalid step timeout', node.line)
    }

    if (
        own(params, 'timeout_ms') &&
        (
            !Number.isInteger(params.timeout_ms) ||
            params.timeout_ms < 100 ||
            params.timeout_ms > timeout
        )
    ) {
        throw error(
            'Invalid parameter timeout',
            node.line,
        )
    }

    if (
        command === 'wait' &&
        own(params, 'milliseconds') &&
        (
            !Number.isFinite(params.milliseconds) ||
            params.milliseconds < 0 ||
            params.milliseconds > timeout
        )
    ) {
        throw error(
            'Invalid wait duration',
            node.line,
        )
    }

    if (command === 'type' && params.delay_ms) {
        throw error(
            'Delayed typing is not supported in CML',
            node.line,
        )
    }

    if (
        [
            'upload_file',
            'upload_media',
            'upload_multiple',
            'select_file',
        ].includes(command) &&
        typeof params.target !== 'string'
    ) {
        throw error(
            'Upload requires a CSS selector',
            node.line,
        )
    }

    const message = validateCommand({
        type: 'browser_command',
        protocol_version: PROTOCOL_VERSION,

        command_id: crypto.randomUUID(),

        session_id: context.session.sessionId,

        command,

        parameters: params,

        allowed_hosts: context.allowedHosts,

        timeout_ms: timeout,
    })

    return {
        message,
        output,
        field,
    }
}

// =============================================
// RECORDER TO CML
// =============================================

export function serialize(commands) {
    return [
        'VERSION 1.0',

        ...commands.map(row => {
            const params = { ...row.parameters }

            const command = row.command

            const keyword =
                Object.keys(aliases).find(
                    key => aliases[key] === command,
                ) || command.toUpperCase()

            const parts = []

            if (
                command === 'navigate' &&
                own(params, 'url')
            ) {
                parts.push(
                    `GOTO=${JSON.stringify(params.url)}`,
                )

                delete params.url
            }

            if (own(params, 'target')) {
                const target = params.target

                if (typeof target === 'string') {
                    parts.push(
                        `CSS=${JSON.stringify(target)}`,
                    )
                } else if (
                    target &&
                    selectors.includes(
                        String(target.strategy).toUpperCase(),
                    ) &&
                    !target.name &&
                    !target.role
                ) {
                    parts.push(
                        `${target.strategy.toUpperCase()}=${JSON.stringify(target.value)}`,
                    )
                } else {
                    parts.push(
                        `TARGET=${JSON.stringify(target)}`,
                    )
                }

                delete params.target
            }

            for (
                const [key, value]
                of Object.entries(params)
            ) {
                parts.push(
                    `${key.toUpperCase()}=${JSON.stringify(value)}`,
                )
            }

            if (
                row.timeout_ms &&
                !own(params, 'timeout_ms')
            ) {
                parts.push(
                    `TIMEOUT=${row.timeout_ms / 1000}`,
                )
            }

            return [keyword, ...parts].join(' ')
        }),
    ].join('\n')
}

// =============================================
// MACRO RUNTIME
// =============================================

export async function runCML(
    source,
    inputs,
    context,
    execute,
    onProgress = () => {},
) {
    const program = parse(source)

    const variables = Object.create(null)

    const supplied = inputs || {}

    if (
        typeof supplied !== 'object' ||
        Array.isArray(supplied)
    ) {
        throw error('Inputs must be an object')
    }

    for (const key of program.inputs) {
        if (!own(supplied, key)) {
            throw error(`Missing input: ${key}`)
        }

        variables[key] = supplied[key]
    }

    let steps = 0
    let returned = null

    const deadline = Date.now() + context.timeoutMs

    const check = line => {
        if (context.signal.aborted) {
            throw error(
                'Cancelled',
                line,
                'cancelled',
            )
        }

        if (Date.now() >= deadline) {
            throw error(
                'Macro timed out',
                line,
                'timeout',
            )
        }
    }

    const test = (node, line) => {
        const left = resolve(
            node.left,
            variables,
            line,
        )

        return node.operator
            ? compare(
                left,
                node.operator,
                resolve(node.right, variables, line),
            )
            : Boolean(left)
    }

    async function block(nodes) {
        for (const node of nodes) {
            check(node.line)

            while (context.session.state === 'paused') {
                await new Promise(resolve =>
                    setTimeout(resolve, 100),
                )

                check(node.line)
            }

            if (++steps > 5000) {
                throw error(
                    'Macro instruction limit exceeded',
                    node.line,
                )
            }

            await onProgress({
                line: node.line,
                step: steps,
                operation: node.op,
            })

            // SET

            if (node.op === 'SET') {
                for (
                    const [key, value]
                    of Object.entries(node.values)
                ) {
                    variables[key] = resolve(
                        value,
                        variables,
                        node.line,
                    )
                }

                continue
            }

            // RETURN

            if (node.op === 'RETURN') {
                returned = resolve(
                    node.values,
                    variables,
                    node.line,
                )

                return 'return'
            }

            // BREAK / CONTINUE

            if (
                node.op === 'BREAK' ||
                node.op === 'CONTINUE'
            ) {
                return node.op.toLowerCase()
            }

            // ASSERT

            if (node.op === 'ASSERT') {
                if (!test(node.condition, node.line)) {
                    throw error(
                        'Assertion failed',
                        node.line,
                        'assertion_failed',
                    )
                }

                continue
            }

            // LOG

            if (node.op === 'LOG') {
                await onProgress({
                    line: node.line,
                    step: steps,
                    operation: 'LOG',

                    message: String(
                        resolve(
                            node.message,
                            variables,
                            node.line,
                        ),
                    ).slice(0, 300),
                })

                continue
            }

            // THROW

            if (node.op === 'THROW') {
                throw error(
                    String(
                        resolve(
                            node.message,
                            variables,
                            node.line,
                        ),
                    ).slice(0, 300),

                    node.line,

                    'macro_error',
                )
            }

            // IF

            if (node.op === 'IF') {
                const flow = await block(
                    test(node.condition, node.line)
                        ? node.body
                        : node.otherwise || [],
                )

                if (flow) return flow

                continue
            }

            // LOOPS

            if (
                ['LOOP', 'FOREACH', 'WHILE'].includes(node.op)
            ) {
                const values =
                    node.op === 'FOREACH'
                        ? resolve(
                            node.values,
                            variables,
                            node.line,
                        )
                        : null

                const count =
                    node.op === 'LOOP'
                        ? resolve(
                            node.count,
                            variables,
                            node.line,
                        )
                        : node.op === 'FOREACH'
                            ? (
                                Array.isArray(values)
                                    ? values.length
                                    : -1
                            )
                            : 1000

                if (
                    !Number.isInteger(count) ||
                    count < 0 ||
                    count > 1000
                ) {
                    throw error(
                        'Invalid loop length',
                        node.line,
                    )
                }

                let finished = false

                for (let index = 0; index < count; index++) {
                    check(node.line)

                    if (++steps > 5000) {
                        throw error(
                            'Macro instruction limit exceeded',
                            node.line,
                        )
                    }

                    if (
                        node.op === 'WHILE' &&
                        !test(node.condition, node.line)
                    ) {
                        finished = true

                        break
                    }

                    if (node.op === 'FOREACH') {
                        variables[node.name] = values[index]
                    }

                    const flow = await block(node.body)

                    if (flow === 'return') {
                        return flow
                    }

                    if (flow === 'break') {
                        finished = true

                        break
                    }
                }

                if (
                    node.op === 'WHILE' &&
                    !finished &&
                    test(node.condition, node.line)
                ) {
                    throw error(
                        'WHILE iteration limit exceeded',
                        node.line,
                    )
                }

                continue
            }

            // COMMAND EXECUTION

            const remaining = deadline - Date.now()

            const {
                message,
                output,
                field,
            } = prepare(
                node,
                variables,
                {
                    ...context,

                    timeoutMs: Math.min(
                        context.timeoutMs,
                        remaining,
                    ),
                },
            )

            try {
                const result = await execute(message)

                check(node.line)

                if (output) {
                    variables[output] =
                        field === undefined
                            ? result
                            : readRef(
                                result,
                                String(field),
                                node.line,
                            )
                }
            } catch (exception) {
                throw error(
                    String(
                        exception?.message || exception,
                    ),

                    node.line,

                    exception?.code || 'execution_failed',
                )
            }
        }
    }

    await block(program.body)

    return {
        steps,
        outputs: returned || {},
    }
}