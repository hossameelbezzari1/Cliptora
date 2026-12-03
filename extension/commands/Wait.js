export const WAIT_SCHEMAS = Object.freeze({
    wait_for_title: [
        ['text'],
        ['timeout_ms'],
    ],

    wait_for_text: [
        ['text'],
        ['timeout_ms'],
    ],

    wait_for_element_enabled: [
        ['target'],
        ['timeout_ms'],
    ],

    wait_for_element_removed: [
        ['target'],
        ['timeout_ms'],
    ],

    wait_for_element_count: [
        ['target', 'count'],
        ['timeout_ms'],
    ],

    wait_for_page_ready: [
        [],
        ['timeout_ms'],
    ],
})

export const WAIT_COMMANDS = new Set(
    Object.keys(WAIT_SCHEMAS)
)

function inspectPage(command, parameters) {
    switch (command) {
        case 'wait_for_text':
            return {
                matched: (document.body?.innerText || '')
                    .includes(parameters.text),
            }

        case 'wait_for_page_ready':
            return {
                matched: document.readyState === 'complete',
            }

        default:
            throw new Error('Invalid page wait command')
    }
}

export async function executeWait(
    command,
    parameters,
    context,
    executeExisting,
) {
    const timeout = Math.min(
        context.timeoutMs,
        Number(parameters.timeout_ms || context.timeoutMs),
    )

    const deadline = Date.now() + timeout

    while (Date.now() < deadline) {
        if (context.signal.aborted) {
            throw Object.assign(
                new Error('Cancelled'),
                { code: 'cancelled' },
            )
        }

        const tabId = context.sessions.assertTab(context.session)
        const tab = await chrome.tabs.get(tabId)

        context.tabs.assertAllowed(
            tab.url,
            context.allowedHosts,
        )

        let matched = false

        switch (command) {
            case 'wait_for_title':
                matched = String(tab.title || '')
                    .includes(parameters.text)
                break

            case 'wait_for_element_enabled': {
                const result = await executeExisting(
                    'is_enabled',
                    { target: parameters.target },
                )

                matched = result.enabled === true
                break
            }

            case 'wait_for_element_removed': {
                const result = await executeExisting(
                    'exists',
                    { target: parameters.target },
                )

                matched = result.exists === false
                break
            }

            case 'wait_for_element_count': {
                const result = await executeExisting(
                    'count_elements',
                    { target: parameters.target },
                )

                matched = result.count === parameters.count
                break
            }

            case 'wait_for_text':
            case 'wait_for_page_ready': {
                const frameId = context.session.activeFrameId || 0

                const frames = await chrome.webNavigation.getAllFrames({
                    tabId,
                })

                const frame = frames.find(
                    item => item.frameId === frameId
                )

                if (!frame) {
                    throw new Error('Frame unavailable')
                }

                context.tabs.assertAllowed(
                    frame.url,
                    context.allowedHosts,
                )

                const result = await context.tabs.run(
                    tabId,
                    inspectPage,
                    [command, parameters],
                    frameId,
                )

                matched = result?.matched === true
                break
            }

            default:
                throw new Error(`Unknown wait command: ${command}`)
        }

        if (matched) {
            return {
                matched: true,
                tab_id: tabId,
            }
        }

        await new Promise(resolve => setTimeout(resolve, 150))
    }

    throw Object.assign(
        new Error(`${command} timed out`),
        { code: 'timeout' },
    )
}
