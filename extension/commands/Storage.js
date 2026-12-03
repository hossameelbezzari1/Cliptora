export const STORAGE_SCHEMAS = Object.freeze({
    storage_count: [
        ['kind'],
        [],
    ],

    storage_has_key: [
        ['kind', 'key'],
        [],
    ],

    storage_usage: [
        [],
        [],
    ],
})

export const STORAGE_COMMANDS = new Set(
    Object.keys(STORAGE_SCHEMAS)
)

async function inspectStorage(command, parameters) {
    if (command === 'storage_usage') {
        const estimate = await navigator.storage.estimate()

        return {
            usage: estimate.usage ?? null,
            quota: estimate.quota ?? null,
        }
    }

    const storage = parameters.kind === 'local'
        ? localStorage
        : parameters.kind === 'session'
            ? sessionStorage
            : null

    if (!storage) {
        throw new Error('Invalid storage kind')
    }

    switch (command) {
        case 'storage_count':
            return {
                kind: parameters.kind,
                count: storage.length,
            }

        case 'storage_has_key':
            return {
                exists: storage.getItem(parameters.key) !== null,
            }

        default:
            throw new Error('Unsupported storage command')
    }
}

export async function executeStorage(command, parameters, context) {
    const tabId = context.sessions.assertTab(context.session)
    const tab = await chrome.tabs.get(tabId)

    context.tabs.assertAllowed(
        tab.url,
        context.allowedHosts,
    )

    const frameId = context.session.activeFrameId || 0

    const frames = await chrome.webNavigation.getAllFrames({ tabId })
    const frame = frames.find(item => item.frameId === frameId)

    if (!frame) {
        throw new Error('Frame unavailable')
    }

    context.tabs.assertAllowed(frame.url, context.allowedHosts)

    return context.tabs.run(
        tabId,
        inspectStorage,
        [command, parameters],
        frameId,
    )
}