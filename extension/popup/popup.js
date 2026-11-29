const providers = [
  ['youtube', 'YouTube'], ['tiktok', 'TikTok'],
  ['instagram', 'Instagram'], ['facebook', 'Facebook'],
]

const $ = id => document.getElementById(id)
const send = message => chrome.runtime.sendMessage(message)

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>'"]/g, character => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;',
  })[character])
}

function applyTheme(value) {
  document.documentElement.dataset.theme = value
  chrome.storage.local.set({ popupTheme: value })
}

async function action(message) {
  $('error').classList.add('hidden')
  try {
    const result = await send(message)
    if (!result?.ok) throw new Error(result?.error || 'Action failed')
    await refresh()
  } catch (error) {
    $('error').textContent = String(error?.message || error)
    $('error').classList.remove('hidden')
  }
}

function renderPlatforms() {
  $('platforms').innerHTML = providers.map(([id, name]) => `
    <article class="platform">
      <div><img src="../icons/logo48.png" alt=""><strong>${name}</strong></div>
      <div><button data-open="${id}" class="icon-button" title="Open ${name}">↗</button><button data-discover="${id}" class="secondary">Discover</button></div>
    </article>`).join('')
  document.querySelectorAll('[data-discover]').forEach(button => button.addEventListener('click', () => action({ type: 'discover', provider: button.dataset.discover })))
  document.querySelectorAll('[data-open]').forEach(button => button.addEventListener('click', () => action({ type: 'open_platform', provider: button.dataset.open })))
}

async function refresh() {
  const state = await send({ type: 'status' })
  const connected = state.connectionStatus === 'connected'
  const paired = Boolean(state.connectionId && state.pairingSecret)
  $('statusText').textContent = connected ? 'Connected' : paired ? 'Disconnected' : 'Not connected'
  $('statusDot').className = `status-dot ${connected ? 'online' : ''}`
  $('pairingBadge').textContent = paired ? 'Paired' : 'Not paired'
  $('pairPanel').classList.toggle('hidden', paired)
  $('connectedPanel').classList.toggle('hidden', !paired)
  $('disconnect').classList.toggle('hidden', !paired)
  $('pendingCount').textContent = String(state.pendingJobs || 0)
  $('runningCount').textContent = state.runningJob ? '1' : '0'
  $('progressValue').textContent = state.runningJob?.progress != null ? `${state.runningJob.progress}%` : '—'
  const accounts = Array.isArray(state.accounts) ? state.accounts : []
  $('accountCount').textContent = String(accounts.length)
  $('accounts').className = `list ${accounts.length ? '' : 'empty'}`
  $('accounts').innerHTML = accounts.length ? accounts.map(account => `
    <article class="account"><span class="avatar">${escapeHtml((account.account_name || account.username || '?').slice(0, 1).toUpperCase())}</span>
      <div><strong>${escapeHtml(account.channel_name || account.account_name)}</strong><small>${escapeHtml(account.provider)} · ${escapeHtml(account.username || account.account_id)}</small></div>
      ${account.active ? '<i class="active-mark">Active</i>' : ''}</article>`).join('') : 'No accounts discovered.'
  const logs = Array.isArray(state.recentLogs) ? state.recentLogs.slice(-8).reverse() : []
  $('logs').className = `logs ${logs.length ? '' : 'empty'}`
  $('logs').innerHTML = logs.length ? logs.map(item => `<div><time>${escapeHtml(new Date(item.at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }))}</time><span>${escapeHtml(item.type.replaceAll('_', ' '))}</span></div>`).join('') : 'No activity yet.'
  $('theme').value = state.popupTheme || 'system'
  document.documentElement.dataset.theme = state.popupTheme || 'system'
}

$('pairButton').addEventListener('click', () => action({ type: 'pair', code: $('pairingCode').value.trim(), serverAddress: $('serverAddress').value.trim() }))
$('openCliptora').addEventListener('click', () => action({ type: 'open_cliptora' }))
$('pauseQueue').addEventListener('click', () => action({ type: 'pause' }))
$('resumeQueue').addEventListener('click', () => action({ type: 'resume' }))
$('cancelJob').addEventListener('click', () => action({ type: 'cancel' }))
$('disconnect').addEventListener('click', () => action({ type: 'disconnect' }))
$('theme').addEventListener('change', event => applyTheme(event.target.value))
chrome.runtime.onMessage.addListener(message => { if (message?.type === 'bridge_event') refresh() })
renderPlatforms()
refresh().catch(error => { $('error').textContent = String(error); $('error').classList.remove('hidden') })

