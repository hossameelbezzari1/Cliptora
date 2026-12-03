const $ = id => document.getElementById(id)
const send = message => chrome.runtime.sendMessage(message)
let lastState = null

function escapeHtml(value) { return String(value ?? '').replace(/[&<>'"]/g, character => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;' })[character]) }
function showError(error) { $('error').textContent = String(error?.message || error); $('error').classList.remove('hidden') }
function downloadJson(name, value) { const url = URL.createObjectURL(new Blob([JSON.stringify(value, null, 2)], { type: 'application/json' })); const anchor = document.createElement('a'); anchor.href = url; anchor.download = name; anchor.click(); setTimeout(() => URL.revokeObjectURL(url), 1000) }
async function ensureCookiePermission() { if (!(await chrome.permissions.request({ permissions: ['cookies'] }))) throw new Error('Cookie permission was not granted') }

async function action(message, refreshAfter = true) {
  $('error').classList.add('hidden')
  const result = await send(message); if (!result?.ok) throw new Error(result?.error || 'Action failed')
  if (refreshAfter) await refresh(); return result
}

function renderSessions(sessions) {
  $('sessionCount').textContent = String(sessions.length)
  $('sessions').className = `list ${sessions.length ? '' : 'empty'}`
  $('sessions').innerHTML = sessions.length ? sessions.map(session => `<article class="session"><div><strong>${escapeHtml(session.session_id)}</strong><small>${session.tab_ids.length} tab(s) · ${escapeHtml(session.state)}</small></div><span class="badge">${escapeHtml(session.authorized_hosts.join(', '))}</span></article>`).join('') : 'No active sessions.'
  const selected = $('recorderSession').value
  $('recorderSession').innerHTML = '<option value="">Select a session</option>' + sessions.map(session => `<option value="${escapeHtml(session.session_id)}">${escapeHtml(session.session_id)}</option>`).join('')
  if (sessions.some(session => session.session_id === selected)) $('recorderSession').value = selected
}

async function refresh() {
  const state = await send({ type: 'status' }); lastState = state
  const connected = state.connectionStatus === 'connected'; const paired = Boolean(state.paired)
  $('statusText').textContent = connected ? 'Connected' : paired ? 'Disconnected' : 'Not connected'
  $('statusDot').className = `status-dot ${connected ? 'online' : ''}`; $('pairingBadge').textContent = paired ? 'Paired' : 'Not paired'
  $('protocol').textContent = state.protocolVersion || '2.0'; $('version').textContent = state.extensionVersion || '—'
  $('pendingCount').textContent = String(state.pendingJobs || 0); $('runningCount').textContent = String(state.runningCommands || (state.runningJob ? 1 : 0))
  $('heartbeat').textContent = state.lastHeartbeatAt ? new Date(state.lastHeartbeatAt).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : '—'
  $('serverAddress').value = state.serverAddress || $('serverAddress').value; $('theme').value = state.popupTheme || 'system'; document.documentElement.dataset.theme = state.popupTheme || 'system'
  renderSessions(Array.isArray(state.sessions) ? state.sessions : [])
  $('runningCommands').textContent = state.runningCommands ? `${state.runningCommands} command(s) running` : 'No command is running.'
  const logs = Array.isArray(state.recentLogs) ? state.recentLogs.slice(-80).reverse() : []
  $('logs').className = `logs ${logs.length ? '' : 'empty'}`; $('logs').innerHTML = logs.length ? logs.map(item => `<div><time>${escapeHtml(new Date(item.at).toLocaleTimeString())}</time><span>${escapeHtml(item.type.replaceAll('_', ' '))}</span></div>`).join('') : 'No activity yet.'
  const recorder = (await send({ type: 'recorder_status' }))?.recording || { status: 'stopped', commands: [] }
  $('recorderStatus').textContent = `${recorder.status || 'stopped'} · ${(recorder.commands || []).length} command(s)`; $('recordingJson').value = JSON.stringify(recorder.commands || [], null, 2)
}

document.querySelectorAll('[data-tab]').forEach(button => button.addEventListener('click', () => {
  document.querySelectorAll('[data-tab]').forEach(item => item.classList.toggle('active', item === button))
  document.querySelectorAll('[data-panel]').forEach(panel => panel.classList.toggle('hidden', panel.dataset.panel !== button.dataset.tab))
}))

$('pairButton').addEventListener('click', () => action({ type: 'pair', code: $('pairingCode').value.trim(), serverAddress: $('serverAddress').value.trim() }).catch(showError))
$('connect').addEventListener('click', () => action({ type: 'connect' }).catch(showError)); $('disconnect').addEventListener('click', () => action({ type: 'disconnect' }).catch(showError)); $('unpair').addEventListener('click', () => { if (confirm('Remove this Browser Agent pairing?')) action({ type: 'unpair' }).catch(showError) })
$('openCliptora').addEventListener('click', () => action({ type: 'open_cliptora' }, false).catch(showError)); $('pauseQueue').addEventListener('click', () => action({ type: 'pause' }).catch(showError)); $('resumeQueue').addEventListener('click', () => action({ type: 'resume' }).catch(showError)); $('cancelJob').addEventListener('click', () => action({ type: 'cancel' }).catch(showError)); $('refreshSessions').addEventListener('click', () => refresh().catch(showError))
$('theme').addEventListener('change', event => { document.documentElement.dataset.theme = event.target.value; chrome.storage.local.set({ popupTheme: event.target.value }) })

$('recordStart').addEventListener('click', () => action({ type: 'recorder_start', session_id: $('recorderSession').value }).catch(showError)); $('recordPause').addEventListener('click', () => action({ type: 'recorder_pause' }).catch(showError)); $('recordResume').addEventListener('click', () => action({ type: 'recorder_resume' }).catch(showError)); $('recordStop').addEventListener('click', () => action({ type: 'recorder_stop' }).catch(showError))
$('recordReplay').addEventListener('click', () => action({ type: 'recorder_replay', session_id: $('recorderSession').value }).catch(showError)); $('recordSend').addEventListener('click', () => action({ type: 'recorder_send' }, false).catch(showError)); $('recordExport').addEventListener('click', () => { try { downloadJson('cliptora-recording.json', JSON.parse($('recordingJson').value)) } catch (error) { showError(error) } })
$('recordImport').addEventListener('change', async event => { try { const file = event.target.files?.[0]; if (!file) return; await action({ type: 'recorder_import', commands: JSON.parse(await file.text()) }) } catch (error) { showError(error) } finally { event.target.value = '' } })

$('cookieInspect').addEventListener('click', async () => { try { await ensureCookiePermission(); const result = await action({ type: 'cookie_metadata', domain: $('cookieDomain').value.trim() }, false); $('cookieOutput').textContent = JSON.stringify(result.cookies, null, 2) } catch (error) { showError(error) } })
$('cookieExport').addEventListener('click', async () => { try { if (!confirm('Export non-sensitive, non-HttpOnly cookies to a local JSON file?')) return; await ensureCookiePermission(); const domain = $('cookieDomain').value.trim(); const result = await action({ type: 'cookie_export_local', domain }, false); downloadJson(`cliptora-cookies-${domain}.json`, result.cookies) } catch (error) { showError(error) } })
$('cookieImport').addEventListener('change', async event => { try { const file = event.target.files?.[0]; if (!file || !confirm('Import this local cookie file for the selected domain?')) return; await ensureCookiePermission(); await action({ type: 'cookie_import_local', domain: $('cookieDomain').value.trim(), cookies: JSON.parse(await file.text()) }) } catch (error) { showError(error) } finally { event.target.value = '' } })
$('cookieClear').addEventListener('click', async () => { try { const domain = $('cookieDomain').value.trim(); if (!domain || !confirm(`Clear all cookies for ${domain}? This cannot be undone.`)) return; await ensureCookiePermission(); await action({ type: 'cookie_clear_local', domain }) } catch (error) { showError(error) } })

chrome.runtime.onMessage.addListener(message => { if (message?.type === 'bridge_event') refresh().catch(() => {}) })
refresh().catch(showError)
