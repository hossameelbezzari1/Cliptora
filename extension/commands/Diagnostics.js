export const DIAGNOSTIC_SCHEMAS = Object.freeze({
    ping: [[], []],
    get_browser_version: [[], []],
    get_extension_version: [[], []],
    get_capabilities: [[], []],
    get_execution_status: [[], []],
})

export const DIAGNOSTIC_COMMANDS = new Set(
    Object.keys(DIAGNOSTIC_SCHEMAS)
)

export async function executeDiagnostics(
    command,
    parameters,
    context,
    executor,
    capabilities,
) {
    switch (command) {
        case 'ping':
            return {
                status: 'online',
                timestamp: Date.now(),
            }

        case 'get_browser_version':
            return {
                user_agent: navigator.userAgent,
                platform: navigator.platform,
            }

        case 'get_extension_version': {
            const manifest = chrome.runtime.getManifest()

            return {
                name: manifest.name,
                version: manifest.version,
                manifest_version: manifest.manifest_version,
            }
        }

        case 'get_capabilities':
            return capabilities()

        case 'get_execution_status':
            return {
                session_id: context.session.sessionId,
                state: context.session.state,
                active_tab_id: context.session.activeTabId,
                running: executor.running.size,
                cancelled: context.signal.aborted,
            }

        default:
            throw new Error(`Unknown diagnostic command: ${command}`)
    }
}
