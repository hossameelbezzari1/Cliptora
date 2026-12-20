import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Activity, ArrowLeft, Bot, CheckCircle2, Command, Copy, Eye, FileText, LayoutGrid, LoaderCircle,
  Plus, RefreshCw, Save, Send, ShieldCheck, Sparkles, Trash2, UserCheck, Wifi,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import { Header } from '../../components/common/Header'
import { useAppConfig } from '../../lib/appConfig'
import { Button } from '../../components/ui/Button'
import { CodeEditor } from '../../components/ui/CodeEditor'
import { Modal } from '../../components/ui/Modal'
import { api } from '../../lib/api'

type Credential = { id: number; name: string; provider: string; auth_type: string }
type BotProfile = {
  id: number; credential_id: number; name: string; enabled: boolean; delivery_mode: string
  assistant_enabled: boolean; memory_retention_days: number; default_language: string
  connection_status: string; bot_username: string | null; last_connected_at: string | null
}
type BotCommand = {
  id: number; command: string; description: string; enabled: boolean; action_type: string
  target_workflow_id: number | null; target_project_id: number | null; target_template_id: number | null
  allowed_user_ids: number[]; default_parameters: Record<string, unknown>; input_mapping: Record<string, string>; required_parameters: string[]
  optional_parameters: string[]; confirmation_required: boolean; success_response: string | null
  error_response: string | null; scope_type: string; scope_chat_id: string; language_code: string
  is_default: boolean
}
type MessageTemplate = {
  id: number; bot_id: number | null; name: string; category: string; body: string
  favorite: boolean; enabled: boolean; variables: string[]; defaults: Record<string, unknown>
  workflow_id: number | null
}
type ActivityRow = { id: number; bot_id: number | null; action: string; status: string; created_at: string }
type Permission = { id: number; telegram_user_id: number; role: string; permissions: string[]; enabled: boolean }
type Capability = { command: string; description: string; action_type: string; available: boolean }
type Workflow = { id: number; name: string; project_id: number }
type MenuItem = { label: string; value: string; action: string; row: number; column: number; command?: string; target_menu_id?: number }
type TelegramMenu = {
  id: number; bot_id: number; parent_id: number | null; name: string; message: string
  keyboard_type: 'inline' | 'reply'; enabled: boolean; favorite: boolean; page_size: number
  items: MenuItem[]; advanced: Record<string, unknown>
}

const panel = 'rounded-2xl border border-[#e5e7eb] dark:border-[#374151] bg-white dark:bg-cl-dark-panel shadow-sm'
const input = 'h-10 w-full rounded-xl border border-[#dfe2e7] dark:border-[#374151] bg-white dark:bg-[#171b24] px-3 text-sm outline-none focus:border-violet-500'
const label = 'grid gap-1.5 text-xs font-semibold text-[#4b5563] dark:text-[#c3cad5]'
type Tab = 'bots' | 'commands' | 'menus' | 'templates' | 'permissions' | 'activity'

const emptyCommand = {
  command: '', description: '', enabled: true, action_type: 'retrieve_information',
  target_workflow_id: '', target_project_id: '', target_template_id: '', allowed_user_ids: '',
  default_parameters: '{}', input_mapping: '{}', required_parameters: '', optional_parameters: '', confirmation_required: false,
  success_response: '', error_response: '', scope_type: 'default', scope_chat_id: '', language_code: '',
}
const emptyTemplate = { name: '', category: 'General', body: '', favorite: false, enabled: true, variables: '', defaults: '{}' }
const emptyMenu = { name: '', message: 'Choose an option:', keyboard_type: 'inline' as 'inline'|'reply', enabled: true, favorite: false,
  parent_id: '', page_size: '20', items: JSON.stringify([{ label:'Start', value:'start', action:'command', command:'start', row:1, column:1 }], null, 2), advanced: '{}' }

export function TelegramManagerPage() {
  const app = useAppConfig()
  const [credentials, setCredentials] = useState<Credential[]>([])
  const [bots, setBots] = useState<BotProfile[]>([])
  const [commands, setCommands] = useState<BotCommand[]>([])
  const [templates, setTemplates] = useState<MessageTemplate[]>([])
  const [menus, setMenus] = useState<TelegramMenu[]>([])
  const [activity, setActivity] = useState<ActivityRow[]>([])
  const [permissions, setPermissions] = useState<Permission[]>([])
  const [capabilities, setCapabilities] = useState<Capability[]>([])
  const [workflows, setWorkflows] = useState<Workflow[]>([])
  const [selectedBot, setSelectedBot] = useState<number | null>(null)
  const [tab, setTab] = useState<Tab>('bots')
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [botDraft, setBotDraft] = useState({ credential_id: '', name: `${app.name} Assistant` })
  const [commandDraft, setCommandDraft] = useState(emptyCommand)
  const [editingCommand, setEditingCommand] = useState<number | null>(null)
  const [previewMessage, setPreviewMessage] = useState('/recap\nMovie: Inception\nLanguage: Arabic')
  const [commandPreview, setCommandPreview] = useState<Record<string, unknown> | null>(null)
  const [templateDraft, setTemplateDraft] = useState(emptyTemplate)
  const [editingTemplate, setEditingTemplate] = useState<number | null>(null)
  const [menuDraft, setMenuDraft] = useState(emptyMenu)
  const [editingMenu, setEditingMenu] = useState<number | null>(null)
  const [menuPreview, setMenuPreview] = useState<Record<string, unknown> | null>(null)
  const [permissionDraft, setPermissionDraft] = useState({ telegram_user_id: '', role: 'operator', permissions: ['projects.read', 'workflows.read'] })

  const refresh = useCallback(async () => {
    const [credentialRows, botRows, templateRows, menuRows, activityRows, capabilityRows, workflowRows] = await Promise.all([
      api<Credential[]>('/credentials'), api<BotProfile[]>('/telegram-assistant/bots'),
      api<MessageTemplate[]>('/telegram-assistant/templates'), api<TelegramMenu[]>('/telegram-assistant/menus'),
      api<ActivityRow[]>('/telegram-assistant/activity?limit=100'),
      api<{ commands: Capability[] }>('/telegram-assistant/capabilities'), api<Workflow[]>('/workflows/definitions').catch(() => []),
    ])
    setCredentials(credentialRows.filter(row => row.provider === 'telegram'))
    setBots(botRows); setTemplates(templateRows); setMenus(menuRows); setActivity(activityRows)
    setCapabilities(capabilityRows.commands); setWorkflows(workflowRows)
    setSelectedBot(current => current && botRows.some(row => row.id === current) ? current : botRows[0]?.id ?? null)
  }, [])

  const refreshCommands = useCallback(async () => {
    if (!selectedBot) { setCommands([]); setPermissions([]); return }
    const [commandRows, permissionRows] = await Promise.all([
      api<BotCommand[]>(`/telegram-assistant/bots/${selectedBot}/commands`),
      api<Permission[]>(`/telegram-assistant/bots/${selectedBot}/permissions`),
    ])
    setCommands(commandRows); setPermissions(permissionRows)
  }, [selectedBot])

  useEffect(() => { void refresh().catch(reason => setError(reason instanceof Error ? reason.message : String(reason))) }, [refresh])
  useEffect(() => { void refreshCommands().catch(reason => setError(reason instanceof Error ? reason.message : String(reason))) }, [refreshCommands])

  async function perform(key: string, action: () => Promise<void>) {
    setBusy(key); setError(''); setMessage('')
    try { await action() } catch (reason) { setError(reason instanceof Error ? reason.message : String(reason)) } finally { setBusy('') }
  }

  const selected = bots.find(row => row.id === selectedBot) ?? null
  const availableCommands = useMemo(() => capabilities.filter(item => item.available), [capabilities])
  const menuItemsPreview = useMemo<MenuItem[]>(() => { try { const value = JSON.parse(menuDraft.items); return Array.isArray(value) ? value : [] } catch { return [] } }, [menuDraft.items])

  function createBot() {
    void perform('create-bot', async () => {
      const row = await api<BotProfile>('/telegram-assistant/bots', {
        method: 'POST', body: JSON.stringify({ credential_id: Number(botDraft.credential_id), name: botDraft.name, delivery_mode: 'polling' }),
      })
      await refresh(); setSelectedBot(row.id); setMessage('Telegram bot profile created. Test it before enabling workflows.')
    })
  }

  function botAction(action: 'test' | 'sync' | 'defaults') {
    if (!selectedBot) return
    void perform(action, async () => {
      if (action === 'test') await api(`/telegram-assistant/bots/${selectedBot}/test`, { method: 'POST' })
      else if (action === 'sync') await api(`/telegram-assistant/bots/${selectedBot}/commands/sync`, { method: 'POST' })
      else await api(`/telegram-assistant/bots/${selectedBot}/commands/defaults`, { method: 'POST' })
      await refresh(); await refreshCommands()
      setMessage(action === 'test' ? 'Telegram connection verified.' : action === 'sync' ? 'Enabled commands synchronized with Telegram.' : 'Default command catalog imported; unavailable operations remain disabled.')
    })
  }

  function openCommand(row?: BotCommand) {
    setEditingCommand(row?.id ?? 0)
    setCommandPreview(null)
    setCommandDraft(row ? {
      command: row.command, description: row.description, enabled: row.enabled, action_type: row.action_type,
      target_workflow_id: row.target_workflow_id ? String(row.target_workflow_id) : '',
      target_project_id: row.target_project_id ? String(row.target_project_id) : '',
      target_template_id: row.target_template_id ? String(row.target_template_id) : '',
      allowed_user_ids: row.allowed_user_ids.join(', '), default_parameters: JSON.stringify(row.default_parameters, null, 2),
      input_mapping: JSON.stringify(row.input_mapping, null, 2),
      required_parameters: row.required_parameters.join(', '), optional_parameters: row.optional_parameters.join(', '),
      confirmation_required: row.confirmation_required, success_response: row.success_response ?? '', error_response: row.error_response ?? '',
      scope_type: row.scope_type, scope_chat_id: row.scope_chat_id, language_code: row.language_code,
    } : emptyCommand)
  }

  function saveCommand() {
    if (!selectedBot || editingCommand === null) return
    void perform('save-command', async () => {
      const parseList = (value: string) => value.split(',').map(item => item.trim()).filter(Boolean)
      const payload = {
        ...commandDraft, command: commandDraft.command.replace(/^\//, ''),
        target_workflow_id: commandDraft.target_workflow_id ? Number(commandDraft.target_workflow_id) : null,
        target_project_id: commandDraft.target_project_id ? Number(commandDraft.target_project_id) : null,
        target_template_id: commandDraft.target_template_id ? Number(commandDraft.target_template_id) : null,
        allowed_user_ids: parseList(commandDraft.allowed_user_ids).map(Number),
        default_parameters: JSON.parse(commandDraft.default_parameters || '{}'),
        input_mapping: JSON.parse(commandDraft.input_mapping || '{}'),
        required_parameters: parseList(commandDraft.required_parameters), optional_parameters: parseList(commandDraft.optional_parameters),
      }
      await api(`/telegram-assistant/bots/${selectedBot}/commands${editingCommand ? `/${editingCommand}` : ''}`, {
        method: editingCommand ? 'PUT' : 'POST', body: JSON.stringify(payload),
      })
      setEditingCommand(null); await refreshCommands(); setMessage('Command saved and synchronized with Telegram.')
    })
  }

  function previewCommand() {
    if (!selectedBot || !editingCommand) return
    void perform('preview-command', async () => {
      const result = await api<Record<string, unknown>>(`/telegram-assistant/bots/${selectedBot}/commands/${editingCommand}/preview`, {
        method: 'POST', body: JSON.stringify({ message: previewMessage }),
      })
      setCommandPreview(result)
    })
  }

  function openTemplate(row?: MessageTemplate) {
    setEditingTemplate(row?.id ?? 0)
    setTemplateDraft(row ? { name: row.name, category: row.category, body: row.body, favorite: row.favorite,
      enabled: row.enabled, variables: row.variables.join(', '), defaults: JSON.stringify(row.defaults, null, 2) } : emptyTemplate)
  }

  function saveTemplate() {
    if (editingTemplate === null) return
    void perform('save-template', async () => {
      const payload = { ...templateDraft, bot_id: selectedBot, variables: templateDraft.variables.split(',').map(x => x.trim()).filter(Boolean),
        defaults: JSON.parse(templateDraft.defaults || '{}') }
      await api(`/telegram-assistant/templates${editingTemplate ? `/${editingTemplate}` : ''}`, {
        method: editingTemplate ? 'PUT' : 'POST', body: JSON.stringify(payload),
      })
      setEditingTemplate(null); await refresh(); setMessage('Message template saved.')
    })
  }

  function openMenu(row?: TelegramMenu) {
    setEditingMenu(row?.id ?? 0); setMenuPreview(null)
    setMenuDraft(row ? { name: row.name, message: row.message, keyboard_type: row.keyboard_type, enabled: row.enabled,
      favorite: row.favorite, parent_id: row.parent_id ? String(row.parent_id) : '', page_size: String(row.page_size),
      items: JSON.stringify(row.items, null, 2), advanced: JSON.stringify(row.advanced, null, 2) } : emptyMenu)
  }

  function saveMenu() {
    if (!selectedBot || editingMenu === null) return
    void perform('save-menu', async () => {
      const payload = { ...menuDraft, bot_id: selectedBot, parent_id: menuDraft.parent_id ? Number(menuDraft.parent_id) : null,
        page_size: Number(menuDraft.page_size), items: JSON.parse(menuDraft.items), advanced: JSON.parse(menuDraft.advanced || '{}') }
      const row = await api<TelegramMenu>(`/telegram-assistant/menus${editingMenu ? `/${editingMenu}` : ''}`, {
        method: editingMenu ? 'PUT' : 'POST', body: JSON.stringify(payload),
      })
      setEditingMenu(row.id); await refresh(); setMessage('Telegram menu saved.')
    })
  }

  function previewMenu() {
    if (!editingMenu) return
    void perform('preview-menu', async () => setMenuPreview(await api<Record<string, unknown>>(`/telegram-assistant/menus/${editingMenu}/preview`, { method:'POST', body:JSON.stringify({values:{name: app.name}}) })))
  }

  function duplicateMenu(id: number) {
    void perform('duplicate-menu', async () => { await api(`/telegram-assistant/menus/${id}/duplicate`, {method:'POST'}); await refresh(); setMessage('Menu duplicated as disabled.') })
  }

  function savePermission() {
    if (!selectedBot) return
    void perform('save-permission', async () => {
      await api(`/telegram-assistant/bots/${selectedBot}/permissions`, { method: 'PUT', body: JSON.stringify({
        telegram_user_id: Number(permissionDraft.telegram_user_id), role: permissionDraft.role,
        permissions: permissionDraft.permissions, enabled: true,
      }) })
      setPermissionDraft({...permissionDraft, telegram_user_id: ''}); await refreshCommands()
      setMessage('Telegram user permission saved.')
    })
  }

  function deletePermission(id: number) {
    if (!selectedBot) return
    void perform(`permission:${id}`, async () => {
      await api(`/telegram-assistant/bots/${selectedBot}/permissions/${id}`, { method: 'DELETE' })
      await refreshCommands(); setMessage('Telegram user access removed.')
    })
  }

  const tabs: Array<[Tab, string, typeof Bot]> = [['bots', 'Bot overview', Bot], ['commands', 'Commands', Command], ['menus', 'Menu builder', LayoutGrid], ['templates', 'Saved messages', FileText], ['permissions', 'Permissions', UserCheck], ['activity', 'Activity', Activity]]

  return <div className="min-h-screen bg-[#f7f8fa] dark:bg-[#151922] text-[#20242b] dark:text-[#f3f4f6]">
    <Header />
    <main className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
      <Link to="/settings" className="inline-flex items-center gap-2 text-xs text-[#6b7280] hover:text-violet-600"><ArrowLeft size={15}/>Settings</Link>
      <header className="mt-6 flex flex-wrap items-start justify-between gap-4">
        <div><p className="text-xs font-bold uppercase tracking-[.18em] text-violet-600">Telegram control center</p>
          <h1 className="mt-2 text-3xl font-bold">Bot Manager</h1>
          <p className="mt-2 max-w-2xl text-sm text-[#667085] dark:text-[#aeb7c5]">Manage encrypted bot connections, native Telegram commands, reusable messages, and synchronization status.</p></div>
        {selected && <div className="flex items-center gap-2 rounded-full border border-[#dfe3ea] dark:border-[#374151] bg-white dark:bg-cl-dark-panel px-3 py-2 text-xs">
          <span className={`size-2 rounded-full ${selected.connection_status === 'connected' ? 'bg-emerald-500' : 'bg-amber-500'}`}/>
          {selected.bot_username ? `@${selected.bot_username}` : selected.connection_status}
        </div>}
      </header>
      {error && <div role="alert" className="mt-5 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300">{error}</div>}
      {message && <div role="status" className="mt-5 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-300">{message}</div>}
      <div className="mt-6 grid gap-6 lg:grid-cols-[220px_minmax(0,1fr)]">
        <aside className={`${panel} h-fit p-3`}>
          <label className={label}>Active bot<select className={input} value={selectedBot ?? ''} onChange={e => setSelectedBot(Number(e.target.value) || null)}>
            <option value="">No bot selected</option>{bots.map(row => <option key={row.id} value={row.id}>{row.name}</option>)}</select></label>
          <nav className="mt-4 grid gap-1" aria-label="Telegram manager sections">{tabs.map(([id, text, Icon]) => <button key={id} onClick={() => setTab(id)} className={`flex items-center gap-2 rounded-xl px-3 py-2.5 text-left text-sm font-semibold ${tab === id ? 'bg-violet-600 text-white' : 'text-[#4b5563] hover:bg-[#f1f3f6] dark:text-[#c2c8d1] dark:hover:bg-[#222834]'}`}><Icon size={16}/>{text}</button>)}</nav>
        </aside>
        <section className="min-w-0">
          {tab === 'bots' && <div className="grid gap-5">
            <div className={`${panel} p-5`}><h2 className="font-semibold">Add a bot profile</h2><p className="mt-1 text-xs text-[#6b7280]">The token stays in encrypted credential storage and is never returned to this screen.</p>
              <div className="mt-4 grid gap-3 sm:grid-cols-[1fr_1fr_auto]"><label className={label}>Telegram credential<select className={input} value={botDraft.credential_id} onChange={e => setBotDraft({...botDraft, credential_id:e.target.value})}><option value="">Select credential</option>{credentials.map(row => <option key={row.id} value={row.id}>{row.name}</option>)}</select></label><label className={label}>Profile name<input className={input} value={botDraft.name} onChange={e=>setBotDraft({...botDraft,name:e.target.value})}/></label><Button appearance="light" variant="secondary" className="self-end" icon={busy === 'create-bot' ? <LoaderCircle className="animate-spin" size={16}/> : <Plus size={16}/>} disabled={!botDraft.credential_id || !botDraft.name.trim() || !!busy} onClick={createBot}>Add bot</Button></div>
            </div>
            {selected ? <div className={`${panel} p-5`}><div className="flex flex-wrap items-start justify-between gap-3"><div><h2 className="text-lg font-semibold">{selected.name}</h2><p className="mt-1 text-xs text-[#6b7280]">{selected.delivery_mode} · {selected.default_language} · {selected.memory_retention_days}-day memory retention</p></div><span className={`rounded-full px-3 py-1 text-xs font-semibold ${selected.enabled ? 'bg-emerald-100 text-emerald-700' : 'bg-gray-100 text-gray-600'}`}>{selected.enabled ? 'Enabled' : 'Disabled'}</span></div>
              <div className="mt-5 flex flex-wrap gap-2"><Button appearance="light" icon={<Wifi size={16}/>} disabled={!!busy} onClick={()=>botAction('test')}>Test connection</Button><Button appearance="light" icon={<Sparkles size={16}/>} disabled={!!busy} onClick={()=>botAction('defaults')}>Import defaults</Button><Button appearance="light" icon={<RefreshCw size={16}/>} disabled={!!busy} onClick={()=>botAction('sync')}>Sync commands</Button></div>
              <div className="mt-5 grid gap-3 sm:grid-cols-3"><div className="rounded-xl bg-[#f5f6f8] dark:bg-[#1c212b] p-4"><Wifi size={17}/><p className="mt-2 text-xs text-[#6b7280]">Connection</p><strong className="mt-1 block text-sm capitalize">{selected.connection_status}</strong></div><div className="rounded-xl bg-[#f5f6f8] dark:bg-[#1c212b] p-4"><Command size={17}/><p className="mt-2 text-xs text-[#6b7280]">Configured commands</p><strong className="mt-1 block text-sm">{commands.length}</strong></div><div className="rounded-xl bg-[#f5f6f8] dark:bg-[#1c212b] p-4"><ShieldCheck size={17}/><p className="mt-2 text-xs text-[#6b7280]">Secrets</p><strong className="mt-1 block text-sm">Encrypted and redacted</strong></div></div>
            </div> : <div className={`${panel} p-8 text-center text-sm text-[#6b7280]`}>Add or select a Telegram bot profile.</div>}
          </div>}
          {tab === 'commands' && <div className={`${panel} overflow-hidden`}><div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#e5e7eb] dark:border-[#374151] p-5"><div><h2 className="font-semibold">Native command registry</h2><p className="mt-1 text-xs text-[#6b7280]">Only enabled commands are published to Telegram suggestions. {availableCommands.length} built-in operations are currently backed by {app.name} services.</p></div><Button appearance="light" variant="secondary" icon={<Plus size={16}/>} disabled={!selectedBot} onClick={()=>openCommand()}>New command</Button></div>
            <div className="divide-y divide-[#e5e7eb] dark:divide-[#374151]">{commands.map(row => <button key={row.id} onClick={()=>openCommand(row)} className="flex w-full items-center gap-4 p-4 text-left hover:bg-[#fafafa] dark:hover:bg-[#1c212b]"><span className="grid size-10 shrink-0 place-items-center rounded-xl bg-violet-50 text-violet-600 dark:bg-violet-950/50 dark:text-violet-300"><Command size={17}/></span><span className="min-w-0 flex-1"><strong className="text-sm">/{row.command}</strong><span className="ml-2 text-xs text-[#6b7280]">{row.description}</span><span className="mt-1 block text-[11px] text-[#8a93a1]">{row.action_type.replaceAll('_',' ')} · {row.scope_type.replaceAll('_',' ')}</span></span><span className={`rounded-full px-2.5 py-1 text-[11px] font-semibold ${row.enabled ? 'bg-emerald-100 text-emerald-700' : 'bg-gray-100 text-gray-600'}`}>{row.enabled ? 'Synced' : 'Disabled'}</span></button>)}{!commands.length && <p className="p-8 text-center text-sm text-[#6b7280]">No commands configured for this bot.</p>}</div>
          </div>}
          {tab === 'menus' && <div className={`${panel} overflow-hidden`}><div className="flex items-center justify-between border-b border-[#e5e7eb] p-5 dark:border-[#374151]"><div><h2 className="font-semibold">Visual menu builder</h2><p className="mt-1 text-xs text-[#6b7280]">Persistent inline/reply keyboards with nesting, back actions, pagination and command routing.</p></div><Button appearance="light" variant="secondary" icon={<Plus size={16}/>} disabled={!selectedBot} onClick={()=>openMenu()}>New menu</Button></div><div className="grid gap-3 p-5 sm:grid-cols-2">{menus.filter(row=>!selectedBot||row.bot_id===selectedBot).map(row=><div key={row.id} className="rounded-xl border border-[#e3e6eb] p-4 dark:border-[#374151]"><button className="w-full text-left" onClick={()=>openMenu(row)}><div className="flex items-center justify-between"><strong className="text-sm">{row.favorite?'★ ':''}{row.name}</strong><span className={`rounded-full px-2 py-1 text-[10px] ${row.enabled?'bg-emerald-100 text-emerald-700':'bg-gray-100 text-gray-600'}`}>{row.enabled?'Enabled':'Disabled'}</span></div><p className="mt-1 text-xs text-[#6b7280]">{row.keyboard_type} · {row.items.length} buttons · {Math.max(1,Math.ceil(row.items.length/row.page_size))} pages</p><div className="mt-3 flex flex-wrap gap-1">{row.items.slice(0,8).map((item,index)=><span key={index} className="rounded-md bg-violet-50 px-2 py-1 text-[11px] text-violet-700 dark:bg-violet-950/50 dark:text-violet-200">{item.label}</span>)}</div></button><button className="mt-3 inline-flex items-center gap-1 text-xs text-[#6b7280] hover:text-violet-600" onClick={()=>duplicateMenu(row.id)}><Copy size={13}/>Duplicate</button></div>)}{!menus.filter(row=>!selectedBot||row.bot_id===selectedBot).length&&<p className="col-span-full py-8 text-center text-sm text-[#6b7280]">No menus configured for this bot.</p>}</div></div>}
          {tab === 'templates' && <div className={`${panel} overflow-hidden`}><div className="flex items-center justify-between border-b border-[#e5e7eb] dark:border-[#374151] p-5"><div><h2 className="font-semibold">Saved messages</h2><p className="mt-1 text-xs text-[#6b7280]">Use <code>{'{{ variable }}'}</code> placeholders for dynamic values.</p></div><Button appearance="light" variant="secondary" icon={<Plus size={16}/>} onClick={()=>openTemplate()}>New template</Button></div><div className="grid gap-3 p-5 sm:grid-cols-2">{templates.map(row => <button key={row.id} onClick={()=>openTemplate(row)} className="rounded-xl border border-[#e3e6eb] dark:border-[#374151] p-4 text-left hover:border-violet-400"><div className="flex items-center justify-between"><strong className="text-sm">{row.name}</strong>{row.favorite && <span className="text-amber-500">★</span>}</div><p className="mt-1 text-xs text-[#6b7280]">{row.category} · {row.variables.length} variables</p><p className="mt-3 line-clamp-3 whitespace-pre-wrap text-xs leading-5 text-[#4b5563] dark:text-[#bbc2cd]">{row.body}</p></button>)}{!templates.length && <p className="col-span-full py-8 text-center text-sm text-[#6b7280]">No saved message templates.</p>}</div></div>}
          {tab === 'permissions' && <div className="grid gap-5"><div className={`${panel} p-5`}><h2 className="font-semibold">Authorize a Telegram user</h2><p className="mt-1 text-xs text-[#6b7280]">Commands are rejected until the sender has an enabled bot-level permission record.</p><div className="mt-4 grid gap-3 sm:grid-cols-[1fr_160px_auto]"><label className={label}>Telegram numeric user ID<input className={input} inputMode="numeric" value={permissionDraft.telegram_user_id} onChange={e=>setPermissionDraft({...permissionDraft,telegram_user_id:e.target.value})}/></label><label className={label}>Role<select className={input} value={permissionDraft.role} onChange={e=>setPermissionDraft({...permissionDraft,role:e.target.value})}><option value="viewer">Viewer</option><option value="operator">Operator</option><option value="publisher">Publisher</option><option value="admin">Admin</option></select></label><Button appearance="light" variant="secondary" className="self-end" disabled={!selectedBot || !permissionDraft.telegram_user_id || !!busy} onClick={savePermission} icon={<ShieldCheck size={16}/>}>Authorize</Button></div><div className="mt-4 flex flex-wrap gap-2">{['projects.read','workflows.read','workflows.run','workflows.cancel','workflows.retry','templates.read','files.read','system.read','publish.approve'].map(value=><label key={value} className="flex items-center gap-2 rounded-lg bg-[#f4f5f7] dark:bg-[#1d222c] px-3 py-2 text-xs"><input type="checkbox" checked={permissionDraft.permissions.includes(value)} onChange={e=>setPermissionDraft({...permissionDraft,permissions:e.target.checked?[...permissionDraft.permissions,value]:permissionDraft.permissions.filter(item=>item!==value)})}/>{value}</label>)}</div></div><div className={`${panel} divide-y divide-[#e5e7eb] dark:divide-[#374151]`}>{permissions.map(row=><div key={row.id} className="flex items-center gap-3 p-4"><UserCheck size={17} className="text-violet-600"/><div className="min-w-0 flex-1"><strong className="text-sm">{row.telegram_user_id}</strong><p className="mt-1 truncate text-xs text-[#6b7280]">{row.role} · {row.permissions.join(', ') || 'role defaults only'}</p></div><button aria-label={`Remove Telegram user ${row.telegram_user_id}`} disabled={!!busy} onClick={()=>deletePermission(row.id)} className="rounded-lg p-2 text-red-600 hover:bg-red-50 dark:hover:bg-red-950/40"><Trash2 size={16}/></button></div>)}{!permissions.length&&<p className="p-8 text-center text-sm text-[#6b7280]">No Telegram users are authorized.</p>}</div></div>}
          {tab === 'activity' && <div className={`${panel} overflow-hidden`}><div className="border-b border-[#e5e7eb] dark:border-[#374151] p-5"><h2 className="font-semibold">Activity history</h2><p className="mt-1 text-xs text-[#6b7280]">Security-sensitive Telegram administration events.</p></div><div className="divide-y divide-[#e5e7eb] dark:divide-[#374151]">{activity.map(row => <div key={row.id} className="flex items-center gap-3 p-4"><CheckCircle2 size={16} className={row.status === 'completed' ? 'text-emerald-500' : 'text-red-500'}/><div className="min-w-0 flex-1"><strong className="text-sm">{row.action.replaceAll('.',' ')}</strong><p className="text-xs text-[#6b7280]">{new Date(row.created_at).toLocaleString()}</p></div><span className="text-xs capitalize text-[#6b7280]">{row.status}</span></div>)}{!activity.length && <p className="p-8 text-center text-sm text-[#6b7280]">No Telegram activity recorded.</p>}</div></div>}
        </section>
      </div>
    </main>
    {editingCommand !== null && <Modal title={editingCommand ? 'Edit Telegram command' : 'Create Telegram command'} onClose={()=>setEditingCommand(null)}><div className="grid gap-4">
      <div className="grid gap-3 sm:grid-cols-2"><label className={label}>Command<input className={input} value={commandDraft.command} onChange={e=>setCommandDraft({...commandDraft,command:e.target.value})} placeholder="movie"/></label><label className={label}>Action<select className={input} value={commandDraft.action_type} onChange={e=>setCommandDraft({...commandDraft,action_type:e.target.value})}><option value="retrieve_information">Retrieve information</option><option value="run_workflow">Run workflow</option><option value="open_menu">Open menu</option><option value="send_saved_message">Send saved message</option><option value="internal_operation">Internal operation</option><option value="assistant_tool">Assistant tool</option><option value="interactive_conversation">Interactive conversation</option></select></label></div>
      <label className={label}>Description<input className={input} value={commandDraft.description} onChange={e=>setCommandDraft({...commandDraft,description:e.target.value})}/></label>
      {commandDraft.action_type === 'run_workflow' && <label className={label}>Workflow<select className={input} value={commandDraft.target_workflow_id} onChange={e=>setCommandDraft({...commandDraft,target_workflow_id:e.target.value})}><option value="">Select workflow</option>{workflows.map(row=><option key={row.id} value={row.id}>{row.name}</option>)}</select></label>}
      {commandDraft.action_type === 'send_saved_message' && <label className={label}>Template<select className={input} value={commandDraft.target_template_id} onChange={e=>setCommandDraft({...commandDraft,target_template_id:e.target.value})}><option value="">Select template</option>{templates.map(row=><option key={row.id} value={row.id}>{row.name}</option>)}</select></label>}
      <div className="grid gap-3 sm:grid-cols-2"><label className={label}>Allowed Telegram user IDs<input className={input} value={commandDraft.allowed_user_ids} onChange={e=>setCommandDraft({...commandDraft,allowed_user_ids:e.target.value})} placeholder="123, 456"/></label><label className={label}>Language code<input className={input} value={commandDraft.language_code} onChange={e=>setCommandDraft({...commandDraft,language_code:e.target.value})} placeholder="en"/></label></div>
      <CodeEditor value={commandDraft.default_parameters} onChange={value=>setCommandDraft({...commandDraft,default_parameters:value})} language="json" label="Default parameters" height={180}/>
      <CodeEditor value={commandDraft.input_mapping} onChange={value=>setCommandDraft({...commandDraft,input_mapping:value})} language="json" label="Input mapping (incoming field → runtime field)" height={150}/>
      {editingCommand > 0 && <div className="grid gap-3 rounded-xl border border-[#e3e6eb] p-4 dark:border-[#374151]"><label className={label}>Preview Telegram message<textarea className={`${input} min-h-24 py-2`} value={previewMessage} onChange={e=>setPreviewMessage(e.target.value)}/></label><div><Button appearance="light" variant="ghost" icon={busy === 'preview-command' ? <LoaderCircle className="animate-spin" size={16}/> : <Eye size={16}/>} disabled={!!busy || !previewMessage.trim()} onClick={previewCommand}>Preview mapped inputs</Button></div>{commandPreview && <pre className="max-h-64 overflow-auto rounded-lg bg-[#111827] p-3 text-xs text-[#d1fae5]">{JSON.stringify(commandPreview, null, 2)}</pre>}</div>}
      <div className="flex items-center gap-5"><label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={commandDraft.enabled} onChange={e=>setCommandDraft({...commandDraft,enabled:e.target.checked})}/>Enabled</label><label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={commandDraft.confirmation_required} onChange={e=>setCommandDraft({...commandDraft,confirmation_required:e.target.checked})}/>Require confirmation</label></div>
      <div className="flex justify-end gap-2"><Button appearance="light" variant="ghost" onClick={()=>setEditingCommand(null)}>Cancel</Button><Button appearance="light" variant="secondary" icon={busy === 'save-command' ? <LoaderCircle className="animate-spin" size={16}/> : <Save size={16}/>} disabled={!!busy} onClick={saveCommand}>Save and sync</Button></div>
    </div></Modal>}
    {editingMenu !== null && <Modal title={editingMenu ? 'Edit Telegram menu' : 'Create Telegram menu'} onClose={()=>setEditingMenu(null)}><div className="grid gap-4">
      <div className="grid gap-3 sm:grid-cols-2"><label className={label}>Menu name<input className={input} value={menuDraft.name} onChange={e=>setMenuDraft({...menuDraft,name:e.target.value})}/></label><label className={label}>Keyboard type<select className={input} value={menuDraft.keyboard_type} onChange={e=>setMenuDraft({...menuDraft,keyboard_type:e.target.value as 'inline'|'reply'})}><option value="inline">Inline keyboard</option><option value="reply">Reply keyboard</option></select></label></div>
      <label className={label}>Message<textarea className={`${input} min-h-20 py-2`} value={menuDraft.message} onChange={e=>setMenuDraft({...menuDraft,message:e.target.value})}/></label>
      <div className="grid gap-3 sm:grid-cols-2"><label className={label}>Parent menu<select className={input} value={menuDraft.parent_id} onChange={e=>setMenuDraft({...menuDraft,parent_id:e.target.value})}><option value="">No parent</option>{menus.filter(row=>row.id!==editingMenu&&row.bot_id===selectedBot).map(row=><option key={row.id} value={row.id}>{row.name}</option>)}</select></label><label className={label}>Buttons per page<input type="number" min="1" max="100" className={input} value={menuDraft.page_size} onChange={e=>setMenuDraft({...menuDraft,page_size:e.target.value})}/></label></div>
      <div className="rounded-xl bg-[#f5f6f8] p-4 dark:bg-[#171b24]"><p className="text-xs font-semibold">Visual layout preview</p><div className="mt-3 grid gap-2">{Array.from(new Set(menuItemsPreview.map(item=>item.row))).sort((a,b)=>a-b).map(row=><div key={row} className="flex gap-2">{menuItemsPreview.filter(item=>item.row===row).sort((a,b)=>a.column-b.column).map((item,index)=><span key={index} className="flex-1 rounded-lg border border-violet-200 bg-white px-2 py-2 text-center text-xs text-violet-700 dark:border-violet-800 dark:bg-[#222834] dark:text-violet-200">{item.label}<small className="block text-[9px] text-[#8a93a1]">{item.action}</small></span>)}</div>)}</div></div>
      <CodeEditor value={menuDraft.items} onChange={value=>setMenuDraft({...menuDraft,items:value})} language="json" label="Buttons (visual rows/columns and actions)" height={260}/>
      <CodeEditor value={menuDraft.advanced} onChange={value=>setMenuDraft({...menuDraft,advanced:value})} language="json" label="Advanced JSON configuration" height={120}/>
      <div className="flex items-center gap-5"><label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={menuDraft.enabled} onChange={e=>setMenuDraft({...menuDraft,enabled:e.target.checked})}/>Enabled</label><label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={menuDraft.favorite} onChange={e=>setMenuDraft({...menuDraft,favorite:e.target.checked})}/>Favorite/default</label></div>
      {menuPreview&&<pre className="max-h-56 overflow-auto rounded-lg bg-[#111827] p-3 text-xs text-[#d1fae5]">{JSON.stringify(menuPreview,null,2)}</pre>}
      <div className="flex justify-end gap-2">{editingMenu>0&&<Button appearance="light" variant="ghost" icon={<Eye size={16}/>} disabled={!!busy} onClick={previewMenu}>Native preview</Button>}<Button appearance="light" variant="ghost" onClick={()=>setEditingMenu(null)}>Close</Button><Button appearance="light" variant="secondary" icon={<Save size={16}/>} disabled={!!busy} onClick={saveMenu}>Save menu</Button></div>
    </div></Modal>}
    {editingTemplate !== null && <Modal title={editingTemplate ? 'Edit saved message' : 'Create saved message'} onClose={()=>setEditingTemplate(null)}><div className="grid gap-4"><div className="grid gap-3 sm:grid-cols-2"><label className={label}>Name<input className={input} value={templateDraft.name} onChange={e=>setTemplateDraft({...templateDraft,name:e.target.value})}/></label><label className={label}>Category<input className={input} value={templateDraft.category} onChange={e=>setTemplateDraft({...templateDraft,category:e.target.value})}/></label></div><CodeEditor value={templateDraft.body} onChange={value=>setTemplateDraft({...templateDraft,body:value})} language="text" label="Message body" height={220}/><label className={label}>Variables (comma separated)<input className={input} value={templateDraft.variables} onChange={e=>setTemplateDraft({...templateDraft,variables:e.target.value})}/></label><CodeEditor value={templateDraft.defaults} onChange={value=>setTemplateDraft({...templateDraft,defaults:value})} language="json" label="Default values" height={150}/><div className="flex justify-end gap-2"><Button appearance="light" variant="ghost" onClick={()=>setEditingTemplate(null)}>Cancel</Button><Button appearance="light" variant="secondary" icon={<Send size={16}/>} disabled={!!busy} onClick={saveTemplate}>Save template</Button></div></div></Modal>}
  </div>
}
