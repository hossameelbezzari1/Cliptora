import { validateCommand, PROTOCOL_VERSION } from '../core/CommandRegistry.js'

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

const MAX_COMMANDS = 1000
const MAX_RECORDING_SIZE = 96000

function fail(message, code = 'invalid_recording') {
    throw Object.assign(
        new Error(message),
        { code },
    )
}

function clone(value) {
    return JSON.parse(JSON.stringify(value))
}

function assertIndex(index, length, allowEnd = false) {
    const maximum = allowEnd ? length : length - 1

    if (
        !Number.isInteger(index) ||
        index < 0 ||
        index > maximum
    ) {
        fail(`Invalid command index: ${index}`)
    }
}

function assertStopped(state) {
    if (state.status !== 'stopped') {
        fail(
            'Stop the recording before modifying commands',
            'recorder_busy',
        )
    }
}

function assertOwnership(state, sessionId) {
    if (state.session_id !== sessionId) {
        fail(
            'Recording belongs to another session',
            'invalid_session',
        )
    }
}

function validateRecordedCommand(item, context) {
    if (
        !item ||
        typeof item !== 'object' ||
        Array.isArray(item)
    ) {
        fail('Invalid recorded command')
    }

    const command = item.command

    if (
        typeof command !== 'string' ||
        command.startsWith('recorder_')
    ) {
        fail('Nested recorder commands are not allowed')
    }

    // Do not import credential, account or storage
    // operations into a recorder macro.
    if (
        /^(cookies_|storage_|session_)/.test(command) ||
        [
            'switch_account',
            'discover_accounts',
            'get_current_account',
            'verify_account',
        ].includes(command)
    ) {
        fail('Protected command cannot be recorded')
    }

    const sessionId = context.session.sessionId
    const hosts = [...context.session.authorizedHosts]

    const validated = validateCommand({
        type: 'browser_command',
        protocol_version: PROTOCOL_VERSION,
        command_id: crypto.randomUUID(),
        session_id: sessionId,
        command,
        parameters: item.parameters || {},
        allowed_hosts: hosts,
        timeout_ms: item.timeout_ms ?? 30000,
    })

    const parameters = validated.parameters

    if (parameters.url) {
        const url = new URL(parameters.url)

        if (
            url.protocol !== 'https:' ||
            url.username ||
            url.password ||
            (url.port && url.port !== '443') ||
            !hosts.includes(url.hostname.toLowerCase())
        ) {
            fail('Recording URL is not authorized')
        }
    }

    // Reject common sensitive field selectors.
    const serializedTarget = JSON.stringify(
        parameters.target || '',
    )

    if (
        /password|passcode|secret|token|otp|one-time-code|verification.?code/i
            .test(serializedTarget)
    ) {
        fail('Sensitive field cannot be recorded')
    }

    return {
        command: validated.command,
        parameters: clone(parameters),
        timeout_ms: validated.timeout_ms,
        recorded_at: new Date().toISOString(),
    }
}

function validateRecording(commands, context) {
    if (
        !Array.isArray(commands) ||
        commands.length > MAX_COMMANDS
    ) {
        fail('Invalid recording command list')
    }

    const result = commands.map(
        item => validateRecordedCommand(item, context),
    )

    assertRecordingSize(result)

    return result
}

function assertRecordingSize(commands) {
    if (commands.length > MAX_COMMANDS) {
        fail('Recording command limit exceeded')
    }

    const size = new TextEncoder().encode(
        JSON.stringify(commands),
    ).length

    if (size > MAX_RECORDING_SIZE) {
        fail('Recording size limit exceeded')
    }
}

function summary(state) {
    return {
        status: state.status,
        session_id: state.session_id,
        command_count: state.commands.length,
        started_at: state.started_at,
    }
}

async function persist(recorder, state, commands) {
    assertRecordingSize(commands)

    recorder.state = {
        ...state,
        commands,
    }

    await recorder.save()

    return recorder.state
}

function assertNotCancelled(context) {
    if (context.signal?.aborted) {
        fail('Recorder command cancelled', 'cancelled')
    }
}

export async function executeRecorder(
    command,
    parameters = {},
    context,
    recorder,
) {
    if (!recorder) {
        fail(
            'Recorder manager unavailable',
            'recorder_unavailable',
        )
    }

    const sessionId = context?.session?.sessionId

    if (!sessionId) {
        fail('Browser session unavailable', 'invalid_session')
    }

    assertNotCancelled(context)

    let state = await recorder.status()

    if (!Array.isArray(state.commands)) {
        fail('Invalid recorder state')
    }

    // A remote command cannot silently start recording.
    // The existing extension popup handles local start.
    if (command === 'recorder_start') {
        if (
            state.status === 'recording' &&
            state.session_id === sessionId
        ) {
            return summary(state)
        }

        fail(
            'Start recording from the CLIPTORA extension popup',
            'awaiting_user_action',
        )
    }

    // Empty recorder status is safe to return.
    if (
        command === 'recorder_status' &&
        !state.session_id
    ) {
        return {
            status: state.status,
            session_id: null,
            command_count: 0,
            started_at: null,
        }
    }

    // Import creates a recording associated with
    // the currently authorized browser session.
    if (command === 'recorder_import') {
        assertStopped(state)

        if (state.session_id) {
            assertOwnership(state, sessionId)
        }

        const commands = validateRecording(
            parameters.commands,
            context,
        )

        state = await persist(
            recorder,
            {
                status: 'stopped',
                session_id: sessionId,
                commands: [],
                started_at: null,
            },
            commands,
        )

        return {
            ...summary(state),
            imported: commands.length,
        }
    }

    assertOwnership(state, sessionId)

    switch (command) {
        // ========================================
        // RECORDING LIFECYCLE
        // ========================================

        case 'recorder_status':
            return summary(state)

        case 'recorder_pause':
            if (state.status !== 'recording') {
                fail('Recorder is not recording')
            }

            state = await recorder.pause()

            return summary(state)

        case 'recorder_resume':
            if (state.status !== 'paused') {
                fail('Recorder is not paused')
            }

            state = await recorder.resume()

            return summary(state)

        case 'recorder_stop':
            if (state.status !== 'stopped') {
                state = await recorder.stop()
            }

            return summary(state)

        // ========================================
        // READ COMMANDS
        // ========================================

        case 'recorder_count':
            return {
                count: state.commands.length,
            }

        case 'recorder_get_commands': {
            const offset = parameters.offset ?? 0
            const limit = parameters.limit ?? 100

            if (
                !Number.isInteger(offset) ||
                offset < 0 ||
                !Number.isInteger(limit) ||
                limit < 1 ||
                limit > 200
            ) {
                fail('Invalid pagination')
            }

            return {
                commands: clone(
                    state.commands.slice(
                        offset,
                        offset + limit,
                    ),
                ),
                offset,
                limit,
                total: state.commands.length,
            }
        }

        case 'recorder_get_command': {
            const { index } = parameters

            assertIndex(index, state.commands.length)

            return {
                index,
                item: clone(state.commands[index]),
            }
        }

        // ========================================
        // ADD COMMAND
        // ========================================

        case 'recorder_add_command': {
            assertStopped(state)

            const item = validateRecordedCommand(
                parameters.item,
                context,
            )

            const commands = [
                ...state.commands,
                item,
            ]

            state = await persist(
                recorder,
                state,
                commands,
            )

            return {
                ...summary(state),
                index: commands.length - 1,
                item,
            }
        }

        // ========================================
        // INSERT COMMAND
        // ========================================

        case 'recorder_insert_command': {
            assertStopped(state)

            const { index } = parameters

            assertIndex(
                index,
                state.commands.length,
                true,
            )

            const item = validateRecordedCommand(
                parameters.item,
                context,
            )

            const commands = [...state.commands]

            commands.splice(index, 0, item)

            state = await persist(
                recorder,
                state,
                commands,
            )

            return {
                ...summary(state),
                index,
                item,
            }
        }

        // ========================================
        // UPDATE COMMAND
        // ========================================

        case 'recorder_update_command': {
            assertStopped(state)

            const { index } = parameters

            assertIndex(index, state.commands.length)

            const item = validateRecordedCommand(
                parameters.item,
                context,
            )

            const commands = [...state.commands]

            commands[index] = item

            state = await persist(
                recorder,
                state,
                commands,
            )

            return {
                ...summary(state),
                index,
                item,
            }
        }

        // ========================================
        // DELETE COMMAND
        // ========================================

        case 'recorder_delete_command': {
            assertStopped(state)

            const { index } = parameters

            assertIndex(index, state.commands.length)

            const commands = [...state.commands]
            const [removed] = commands.splice(index, 1)

            state = await persist(
                recorder,
                state,
                commands,
            )

            return {
                ...summary(state),
                deleted: true,
                index,
                removed,
            }
        }

        // ========================================
        // MOVE COMMAND
        // ========================================

        case 'recorder_move_command': {
            assertStopped(state)

            const {
                from_index,
                to_index,
            } = parameters

            assertIndex(from_index, state.commands.length)
            assertIndex(to_index, state.commands.length)

            const commands = [...state.commands]

            const [item] = commands.splice(from_index, 1)

            commands.splice(to_index, 0, item)

            state = await persist(
                recorder,
                state,
                commands,
            )

            return {
                ...summary(state),
                from_index,
                to_index,
                moved: true,
            }
        }

        // ========================================
        // DUPLICATE COMMAND
        // ========================================

        case 'recorder_duplicate_command': {
            assertStopped(state)

            const { index } = parameters

            assertIndex(index, state.commands.length)

            const item = clone(state.commands[index])

            item.recorded_at = new Date().toISOString()

            const commands = [...state.commands]

            commands.splice(index + 1, 0, item)

            state = await persist(
                recorder,
                state,
                commands,
            )

            return {
                ...summary(state),
                original_index: index,
                duplicate_index: index + 1,
            }
        }

        // ========================================
        // CLEAR RECORDING
        // ========================================

        case 'recorder_clear': {
            assertStopped(state)

            const count = state.commands.length

            state = await persist(
                recorder,
                state,
                [],
            )

            return {
                ...summary(state),
                removed_count: count,
                cleared: true,
            }
        }

        // ========================================
        // EXPORT RECORDING
        // ========================================

        case 'recorder_export': {
            assertStopped(state)

            const commands = validateRecording(
                state.commands,
                context,
            )

            return {
                format: 'cliptora-browser-macro',
                version: '1.0',
                protocol_version: PROTOCOL_VERSION,
                exported_at: new Date().toISOString(),
                command_count: commands.length,
                commands,
            }
        }

        default:
            fail(
                `Unsupported recorder command: ${command}`,
                'unsupported_operation',
            )
    }
}