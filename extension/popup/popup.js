import { initializePickle } from './Pickle.js'

const displayMode = new URLSearchParams(window.location.search).get('view')
document.documentElement.dataset.display = displayMode === 'tab' ? 'tab' : 'popup'

let macroDirty = false
let macroId = null
let lastState = null

const $ = id => document.getElementById(id)

const send = message => chrome.runtime.sendMessage(message)


function escapeHtml(value) {
    return String(value ?? '').replace(
        /[&<>'"]/g,
        character => ({
            '&': '&amp;',
            '<': '&lt;',
            '>': '&gt;',
            "'": '&#39;',
            '"': '&quot;'
        })[character]
    )
}


function showError(error) {
    $('error').textContent = String(
        error?.message || error
    )

    $('error').classList.remove('hidden')
}


function downloadJson(name, value) {
    const url = URL.createObjectURL(
        new Blob(
            [JSON.stringify(value, null, 2)],
            {
                type: 'application/json'
            }
        )
    )

    const anchor = document.createElement('a')

    anchor.href = url
    anchor.download = name
    anchor.click()

    setTimeout(
        () => URL.revokeObjectURL(url),
        1000
    )
}


async function ensureCookiePermission() {
    const granted = await chrome.permissions.request({
        permissions: ['cookies']
    })

    if (!granted) {
        throw new Error(
            'Cookie permission was not granted'
        )
    }
}


async function action(message, refreshAfter = true) {
    $('error').classList.add('hidden')

    const result = await send(message)

    if (!result?.ok) {
        throw new Error(
            result?.error || 'Action failed'
        )
    }

    if (refreshAfter) {
        await refresh()
    }

    return result
}


function renderSessions(sessions) {
    $('sessionCount').textContent = String(sessions.length)

    $('sessions').className =
        `list ${sessions.length ? '' : 'empty'}`

    $('sessions').innerHTML = sessions.length
        ? sessions.map(session => `
            <article class="session">
                <div>
                    <strong>
                        ${escapeHtml(session.session_id)}
                    </strong>

                    <small>
                        ${session.tab_ids.length} tab(s)
                        · ${escapeHtml(session.state)}
                    </small>
                </div>

                <span class="badge">
                    ${escapeHtml(session.authorized_hosts.join(', '))}
                </span>
            </article>
        `).join('')
        : 'No active sessions.'

    const selected = $('recorderSession').value

    $('recorderSession').innerHTML =
        '<option value="">Select a session</option>' +
        sessions.map(session => `
            <option value="${escapeHtml(session.session_id)}">
                ${escapeHtml(session.session_id)}
            </option>
        `).join('')

    if (sessions.some(session => session.session_id === selected)) {
        $('recorderSession').value = selected
    }
}


function renderRecorder(recording) {
    const status = recording.status || 'stopped'

    const commands = Array.isArray(recording.commands)
        ? recording.commands
        : []

    $('recorderStatus').textContent =
        `${status} · ${commands.length} command(s)`

    $('recTitle').textContent =
        status.charAt(0).toUpperCase() + status.slice(1)

    $('recCount').textContent = String(commands.length)

    const size = new TextEncoder().encode(
        JSON.stringify(commands)
    ).length

    $('recSize').textContent = size >= 1024
        ? `${(size / 1024).toFixed(1)} KB`
        : `${size} B`

    $('recDot').classList.toggle(
        'online',
        status === 'recording'
    )

    const search = $('recordSearch')
        .value
        .trim()
        .toLowerCase()

    const filtered = commands.filter(command => {
        if (!search) return true

        return String(command.command || '')
            .toLowerCase()
            .includes(search)
    })

    const rows = $('recordRows')

    rows.classList.toggle(
        'empty',
        !filtered.length
    )

    if (!filtered.length) {
        rows.textContent = search
            ? 'No matching commands.'
            : 'No recorded commands.'

        return
    }

    rows.replaceChildren()

    for (const command of filtered) {
        const row = document.createElement('div')

        row.className =
            'flex items-center gap-2 border-b ' +
            'border-[var(--line)] py-2 text-xs'

        const number = document.createElement('span')

        number.className =
            'shrink-0 text-[var(--muted)] tabular-nums'

        number.textContent = String(
            commands.indexOf(command) + 1
        ).padStart(2, '0')

        const title = document.createElement('strong')

        title.className = 'min-w-0 flex-1 break-all'

        title.textContent = String(
            command.command || 'Unknown command'
        ).replaceAll('_', ' ')

        row.append(number, title)

        rows.append(row)
    }
}


async function refresh() {
    const state = await send({ type: 'status' })

    if (!state?.ok) {
        throw new Error(
            state?.error || 'Unable to read agent status'
        )
    }

    lastState = state

    const connected =
        state.connectionStatus === 'connected'

    const paired = Boolean(state.paired)

    $('statusText').textContent = connected
        ? 'Connected'
        : paired
            ? 'Disconnected'
            : 'Not connected'

    $('statusDot').className =
        `status-dot ${connected ? 'online' : ''}`

    $('pairingBadge').textContent =
        paired ? 'Paired' : 'Not paired'

    $('protocol').textContent =
        state.protocolVersion || '2.0'

    $('version').textContent =
        state.extensionVersion || '—'

    $('footerVersion').textContent =
        state.extensionVersion || '—'

    $('footerState').textContent =
        connected ? 'Connected' : 'Offline'

    $('pendingCount').textContent = String(
        state.pendingJobs || 0
    )

    $('runningCount').textContent = String(
        state.runningCommands ||
        (state.runningJob ? 1 : 0)
    )

    $('heartbeat').textContent =
        state.lastHeartbeatAt
            ? new Date(state.lastHeartbeatAt)
                .toLocaleTimeString([], {
                    hour: '2-digit',
                    minute: '2-digit'
                })
            : '—'

    if (document.activeElement !== $('serverAddress')) {
        $('serverAddress').value =
            state.serverAddress ||
            $('serverAddress').value
    }

    $('theme').value =
        state.popupTheme || 'system'

    document.documentElement.dataset.theme =
        state.popupTheme || 'system'

    const sessions = Array.isArray(state.sessions)
        ? state.sessions
        : []

    renderSessions(sessions)

    $('activeSession').textContent =
        sessions.length
            ? `${sessions.length} managed session(s)`
            : 'No session selected'

    $('runningCommands').textContent =
        state.runningCommands
            ? `${state.runningCommands} command(s) running`
            : 'No command is running.'

    const logs = Array.isArray(state.recentLogs)
        ? state.recentLogs.slice(-80).reverse()
        : []

    $('logs').className =
        `logs ${logs.length ? '' : 'empty'}`

    $('logs').innerHTML = logs.length
        ? logs.map(item => `
            <div>
                <time>
                    ${escapeHtml(
                        new Date(item.at).toLocaleTimeString()
                    )}
                </time>
                <span>
                    ${escapeHtml(
                        String(item.type || '').replaceAll('_', ' ')
                    )}
                </span>
            </div>
        `).join('')
        : 'No activity yet.'

    const recorderResponse = await send({
        type: 'recorder_status'
    })

    const recorder = recorderResponse?.recording || {
        status: 'stopped',
        commands: []
    }

    renderRecorder(recorder)

    if (
        !macroDirty &&
        !macroId &&
        document.activeElement !== $('recordingJson')
    ) {
        const macro = await send({
            type: 'macro_recording'
        })

        if (macro?.ok) {
            $('recordingJson').value = macro.source
        }
    }
}


// NAVIGATION

function selectTab(name) {
    document.querySelectorAll('[data-tab]').forEach(button => {
        button.classList.toggle(
            'active',
            button.dataset.tab === name
        )
    })

    document.querySelectorAll('[data-panel]').forEach(panel => {
        panel.classList.toggle(
            'hidden',
            panel.dataset.panel !== name
        )
    })
}

document.querySelectorAll('[data-tab]').forEach(button => {
    button.addEventListener('click', () => {
        selectTab(button.dataset.tab)
    })
})


$('headerSettings').addEventListener('click', () => {
    selectTab('settings')
})


$('expandPopup').addEventListener('click', async () => {
    try {
        await chrome.tabs.create({
            url: chrome.runtime.getURL('popup/index.html?view=tab')
        })
    } catch (error) {
        showError(error)
    }
})


// CONNECTION

$('pairButton').addEventListener('click', () => {
    action({
        type: 'pair',

        code: $('pairingCode').value.trim(),

        serverAddress: $('serverAddress').value.trim()

    }).catch(showError)
})


$('connect').addEventListener('click', () => {
    action({
        type: 'connect'
    }).catch(showError)
})


$('disconnect').addEventListener('click', () => {
    action({
        type: 'disconnect'
    }).catch(showError)
})


$('unpair').addEventListener('click', () => {
    if (confirm('Remove this Browser Agent pairing?')) {
        action({
            type: 'unpair'
        }).catch(showError)
    }
})


$('openCliptora').addEventListener('click', () => {
    action({
        type: 'open_cliptora'
    }, false).catch(showError)
})


// QUEUE

$('pauseQueue').addEventListener('click', () => {
    action({
        type: 'pause'
    }).catch(showError)
})


$('resumeQueue').addEventListener('click', () => {
    action({
        type: 'resume'
    }).catch(showError)
})


$('cancelJob').addEventListener('click', () => {
    action({
        type: 'cancel'
    }).catch(showError)
})


$('refreshSessions').addEventListener('click', () => {
    refresh().catch(showError)
})


// THEME

$('theme').addEventListener('change', event => {
    const theme = event.target.value

    document.documentElement.dataset.theme = theme

    chrome.storage.local.set({
        popupTheme: theme
    }).catch(showError)
})


// RECORDER

$('recordStart').addEventListener('click', () => {
    action({
        type: 'recorder_start',

        session_id: $('recorderSession').value

    }).catch(showError)
})


$('recordPause').addEventListener('click', () => {
    action({
        type: 'recorder_pause'
    }).catch(showError)
})


$('recordResume').addEventListener('click', () => {
    action({
        type: 'recorder_resume'
    }).catch(showError)
})


$('recordStop').addEventListener('click', () => {
    action({
        type: 'recorder_stop'
    }).catch(showError)
})


$('recordSearch').addEventListener('input', async () => {
    try {
        const result = await send({
            type: 'recorder_status'
        })

        if (result?.recording) {
            renderRecorder(result.recording)
        }

    } catch (error) {
        showError(error)
    }
})


$('recordSend').addEventListener('click', () => {
    action({
        type: 'recorder_send'
    }, false).catch(showError)
})


$('recordExport').addEventListener('click', () => {
    const url = URL.createObjectURL(
        new Blob(
            [$('recordingJson').value],
            {
                type: 'text/plain'
            }
        )
    )

    const anchor = document.createElement('a')

    anchor.href = url
    anchor.download = 'cliptora-macro.cml'
    anchor.click()

    setTimeout(
        () => URL.revokeObjectURL(url),
        1000
    )
})


$('recordImport').addEventListener('change', async event => {
    try {
        const file = event.target.files?.[0]

        if (!file) return

        $('recordingJson').value = await file.text()

        macroDirty = true

        await renderMacroInputs()

    } catch (error) {
        showError(error)

    } finally {
        event.target.value = ''
    }
})


// COOKIES

$('cookieInspect').addEventListener('click', async () => {
    try {
        await ensureCookiePermission()

        const result = await action({
            type: 'cookie_metadata',

            domain: $('cookieDomain').value.trim()

        }, false)

        $('cookieOutput').textContent =
            JSON.stringify(result.cookies, null, 2)

    } catch (error) {
        showError(error)
    }
})


$('cookieExport').addEventListener('click', async () => {
    try {
        if (!confirm(
            'Export non-sensitive, non-HttpOnly cookies to a local JSON file?'
        )) {
            return
        }

        await ensureCookiePermission()

        const domain = $('cookieDomain').value.trim()

        const result = await action({
            type: 'cookie_export_local',
            domain
        }, false)

        downloadJson(
            `cliptora-cookies-${domain}.json`,
            result.cookies
        )

    } catch (error) {
        showError(error)
    }
})


$('cookieImport').addEventListener('change', async event => {
    try {
        const file = event.target.files?.[0]

        if (
            !file ||
            !confirm(
                'Import this local cookie file for the selected domain?'
            )
        ) {
            return
        }

        await ensureCookiePermission()

        await action({
            type: 'cookie_import_local',

            domain: $('cookieDomain').value.trim(),

            cookies: JSON.parse(await file.text())
        })

    } catch (error) {
        showError(error)

    } finally {
        event.target.value = ''
    }
})


$('cookieClear').addEventListener('click', async () => {
    try {
        const domain = $('cookieDomain').value.trim()

        if (
            !domain ||
            !confirm(
                `Clear all cookies for ${domain}? This cannot be undone.`
            )
        ) {
            return
        }

        await ensureCookiePermission()

        await action({
            type: 'cookie_clear_local',
            domain
        })

    } catch (error) {
        showError(error)
    }
})


// MACRO STUDIO

$('recordingJson').addEventListener('input', () => {
    macroDirty = true
})


async function renderMacroInputs() {
    const data = await action({
        type: 'macro_validate',
        source: $('recordingJson').value
    }, false)

    const root = $('macroInputs')

    const old = Object.fromEntries(
        [...root.querySelectorAll('input')].map(element => [
            element.dataset.name,
            element.value
        ])
    )

    root.replaceChildren()

    for (const name of data.inputs) {
        const label = document.createElement('label')

        label.textContent = name

        const input = document.createElement('input')

        input.dataset.name = name
        input.value = old[name] || ''
        input.placeholder = 'Text or JSON value'

        label.append(input)
        root.append(label)
    }

    return data.inputs
}


$('macroValidate').addEventListener('click', async () => {
    try {
        await renderMacroInputs()

        $('macroResult').textContent =
            'Syntax valid. Command parameters are validated at execution.'

    } catch (error) {
        showError(error)
    }
})


$('macroLoad').addEventListener('click', async () => {
    try {
        if (
            macroDirty &&
            !confirm('Replace edited script with the recording?')
        ) {
            return
        }

        const result = await action({
            type: 'macro_recording'
        }, false)

        $('recordingJson').value = result.source

        macroDirty = false

        await renderMacroInputs()

    } catch (error) {
        showError(error)
    }
})


$('macroCancel').addEventListener('click', () => {
    if (macroId) {
        action({
            type: 'macro_cancel',
            command_id: macroId
        }, false).catch(showError)
    }
})


$('recordReplay').addEventListener('click', async () => {
    if (macroId) return

    try {
        const prior = [
            ...$('macroInputs').querySelectorAll('input')
        ].map(element => element.dataset.name)

        const names = await renderMacroInputs()

        if (names.some(name => !prior.includes(name))) {
            $('macroResult').textContent =
                'Fill in the inputs, then click Run CML again.'

            return
        }

        const inputs = Object.fromEntries(
            [...$('macroInputs').querySelectorAll('input')]
                .map(element => {
                    let value = element.value

                    try {
                        value = JSON.parse(value)
                    } catch (_) {}

                    return [
                        element.dataset.name,
                        value
                    ]
                })
        )

        const session = $('recorderSession').value

        if (!session) {
            throw new Error('Select a session')
        }

        macroId = crypto.randomUUID()

        $('macroResult').textContent = 'Running...'

        $('recordReplay').disabled = true

        const result = await action({
            type: 'macro_run',
            command_id: macroId,
            session_id: session,
            source: $('recordingJson').value,
            inputs
        }, false)

        $('macroResult').textContent =
            JSON.stringify(result.result, null, 2)

    } catch (error) {
        showError(error)

        $('macroResult').textContent =
            String(error.message || error)

    } finally {
        macroId = null

        $('recordReplay').disabled = false
    }
})


// COMMAND CATALOG

send({
    type: 'macro_catalog'
})
    .then(result => {
        if (!result?.ok) return

        $('macroCatalog').textContent =
            result.commands.map(command => {

                const required = command.required.map(
                    key => key.toUpperCase() + '=...'
                ).join(' ')

                const optional = command.optional.map(
                    key => '[' + key.toUpperCase() + '=...]'
                ).join(' ')

                return `${command.keyword} ${required} ${optional}`

            }).join('\n')
    })
    .catch(showError)


// EVENTS

chrome.runtime.onMessage.addListener(message => {

    if (message?.type === 'bridge_event') {
        refresh().catch(() => {})
    }

    if (
        macroId &&
        message?.event?.type === 'macro_progress' &&
        message.event.detail?.command_id === macroId
    ) {
        const detail = message.event.detail

        $('macroResult').textContent =
            `Running line ${detail.line} · step ${detail.step}` +
            (
                detail.message
                    ? ` — ${detail.message}`
                    : ''
            )
    }
})


// INITIALIZATION

initializePickle()

refresh().catch(showError)
