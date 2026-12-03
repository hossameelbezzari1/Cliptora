export const COMMAND_ALIASES = Object.freeze({
    navigate_and_wait: 'navigate',
    type_text: 'type',
    append_text: 'type',
    replace_text: 'fill',
    set_value: 'fill',
    keyboard_type: 'type',
    scroll_to_element: 'scroll_into_view',
    get_page_text: 'get_visible_text',
    get_download_progress: 'download_status',
    wait_for_download_complete: 'wait_for_download',
    get_session_info: 'session_get',
})

export const ALIAS_SCHEMAS = Object.freeze({
    click_by_text: [
        ['text'],
        ['timeout_ms'],
    ],

    wait_for_url: [
        ['url_contains'],
        ['timeout_ms'],
    ],

    wait_for_element_visible: [
        ['target'],
        ['timeout_ms'],
    ],

    wait_for_element_hidden: [
        ['target'],
        ['timeout_ms'],
    ],
})

export function normalizeCommand(message) {
    const parameters = {
        ...(message.parameters || {}),
    }

    const command = message.command

    if (
        Object.prototype.hasOwnProperty.call(
            COMMAND_ALIASES,
            command,
        )
    ) {
        return {
            ...message,
            command: COMMAND_ALIASES[command],
            parameters,
        }
    }

    switch (command) {
        case 'click_by_text':
            return {
                ...message,
                command: 'click',
                parameters: {
                    target: {
                        strategy: 'text',
                        value: parameters.text,
                    },
                    ...(parameters.timeout_ms !== undefined
                        ? { timeout_ms: parameters.timeout_ms }
                        : {}),
                },
            }

        case 'wait_for_url':
            return {
                ...message,
                command: 'wait_for_navigation',
                parameters,
            }

        case 'wait_for_element_visible':
            return {
                ...message,
                command: 'wait_for_element',
                parameters: {
                    ...parameters,
                    state: 'visible',
                },
            }

        case 'wait_for_element_hidden':
            return {
                ...message,
                command: 'wait_for_element',
                parameters: {
                    ...parameters,
                    state: 'hidden',
                },
            }

        default:
            return message
    }
}
