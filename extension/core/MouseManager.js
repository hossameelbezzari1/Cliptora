import { TargetResolver } from './mouse/TargetResolver.js'
import { assertNotCancelled } from './mouse/Timing.js'

const fail = (message, code = 'invalid_command') =>
    Object.assign(new Error(message), { code })

async function assertContext(context) {
    assertNotCancelled(context.signal)

    const tabId = context.sessions.assertTab(
        context.session
    )

    const frameId = context.session.activeFrameId || 0

    const tab = await chrome.tabs.get(tabId)

    context.tabs.assertAllowed(
        tab.url,
        context.allowedHosts
    )

    const frames = await chrome.webNavigation.getAllFrames({
        tabId,
    })

    const frame = frames?.find(
        item => item.frameId === frameId
    )

    if (!frame) {
        throw fail(
            'Frame unavailable',
            'frame_not_found'
        )
    }

    context.tabs.assertAllowed(
        frame.url,
        context.allowedHosts
    )

    assertNotCancelled(context.signal)

    return { tabId, frameId }
}

export async function executeMouse(
    command,
    parameters,
    context,
    executeExisting
) {
    const p = { ...parameters }
    const own = key => Object.hasOwn(p, key)

    const { tabId, frameId } = await assertContext(
        context
    )

    const run = async (operation, params) => {
        const active = await assertContext(context)

        if (
            active.tabId !== tabId ||
            active.frameId !== frameId
        ) {
            throw fail(
                'Active browser context changed',
                'context_changed'
            )
        }

        const result = await executeExisting(
            operation,
            params
        )

        assertNotCancelled(context.signal)

        return result
    }

    const pair = (x, y) => {
        if (own(x) !== own(y)) {
            throw fail(
                `Both ${x} and ${y} are required`
            )
        }

        if (
            own(x) &&
            (
                !Number.isFinite(p[x]) ||
                !Number.isFinite(p[y]) ||
                p[x] < 0 ||
                p[y] < 0
            )
        ) {
            throw fail('Invalid coordinates')
        }

        return own(x)
    }

    const metadata = {
        tab_id: tabId,
        frame_id: frameId,
        input_mode: 'synthetic_dom_events',
    }

    // ========================================
    // LOCATE ELEMENT
    // ========================================

    if (command === 'mouse_locate') {
        if (!p.target) {
            throw fail('Target is required')
        }

        const rect = await run(
            'get_element_rect',
            { target: p.target }
        )

        const viewport = await run(
            'get_page_dimensions',
            {}
        )

        return {
            located: true,
            ...TargetResolver.describe(rect, viewport),
            ...metadata,
        }
    }

    // ========================================
    // VALIDATION
    // ========================================

    if (own('steps') && p.steps !== 1) {
        throw fail(
            'Multi-step input is not supported',
            'unsupported_operation'
        )
    }

    if (
        own('button') &&
        !['left', 'right'].includes(p.button)
    ) {
        throw fail(
            'Unsupported mouse button',
            'unsupported_operation'
        )
    }

    if (
        command === 'mouse_click' &&
        p.button === 'right'
    ) {
        throw fail(
            'Use RIGHTCLICK for right button',
            'unsupported_operation'
        )
    }

    if (command === 'mouse_drag') {
        if (
            !p.target ||
            pair('start_x', 'start_y')
        ) {
            throw fail(
                'Drag requires a source selector',
                'unsupported_operation'
            )
        }

        const end = pair('end_x', 'end_y')

        if (Boolean(p.destination) === end) {
            throw fail(
                'Choose one drag destination'
            )
        }
    } else if (command === 'scroll') {
        if (
            own('pixels') &&
            own('delta_y')
        ) {
            throw fail(
                'Choose pixels or delta_y'
            )
        }
    } else {
        if (Boolean(p.target) === pair('x', 'y')) {
            throw fail(
                'Choose selector or coordinates'
            )
        }
    }

    // ========================================
    // STANDARD MOUSE EXECUTION
    // ========================================

    const result = await run(command, p)

    return {
        ...result,
        ...metadata,
    }
}