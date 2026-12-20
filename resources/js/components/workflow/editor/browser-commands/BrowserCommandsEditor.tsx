import { useRef, useState } from 'react'

import {
  ArrowDown,
  ArrowUp,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  ChevronsDownUp,
  ChevronsUpDown,
  CircleAlert,
  Clock3,
  Copy,
  Download,
  FileCode2,
  Globe,
  GripVertical,
  Keyboard,
  ListChecks,
  LoaderCircle,
  MousePointer2,
  Play,
  Plus,
  Power,
  RefreshCw,
  Search,
  Square,
  Trash2,
  Upload,
  XCircle,
} from 'lucide-react'

type Target = {
  strategy: string
  value: string
  exact?: boolean
  role?: string
  dialog?: string
  dialog_exact?: boolean
  [key: string]: unknown
}

export type BrowserAction = {
  command: string
  target?: string | Target
  value?: string
  url?: string
  timeout_ms?: number
  optional?: boolean
  state?: string
  [key: string]: unknown
}

export type CommandResult = {
  key?: string
  command: string
  status: string
  elapsed_seconds?: number
  element_status?: string
  error?: string
  value?: unknown
}

type Props = {
  actions: BrowserAction[]
  onChange: (actions: BrowserAction[]) => void
  browserName: string
  browserUrl?: string
  connected: boolean
  canExecute: boolean
  onStart: () => Promise<unknown>
  onClose: () => Promise<unknown>
  onExecute: (index: number) => Promise<CommandResult>
}

type Field = {
  key: string
  label: string
  type?: 'number' | 'text' | 'select'
  options?: string[]
  fallback?: string | number
}

const COMMANDS: Record<string, {
  label: string
  category: string
  target?: boolean
  fields?: Field[]
}> = {
  navigate: {
    label: 'Navigate',
    category: 'Navigation',
    fields: [{ key: 'url', label: 'URL' }],
  },

  back: {
    label: 'Go back',
    category: 'Navigation',
  },

  forward: {
    label: 'Go forward',
    category: 'Navigation',
  },

  reload: {
    label: 'Reload page',
    category: 'Navigation',
  },

  click: {
    label: 'Click',
    category: 'Elements',
    target: true,
  },

  double_click: {
    label: 'Double click',
    category: 'Elements',
    target: true,
  },

  hover: {
    label: 'Hover',
    category: 'Elements',
    target: true,
  },

  fill: {
    label: 'Fill input',
    category: 'Elements',
    target: true,
    fields: [{ key: 'value', label: 'Text / Expression' }],
  },

  type: {
    label: 'Type text',
    category: 'Keyboard',
    target: true,
    fields: [{ key: 'value', label: 'Text / Expression' }],
  },

  press: {
    label: 'Press key',
    category: 'Keyboard',
    target: true,
    fields: [
      { key: 'value', label: 'Key', fallback: 'Enter' },
    ],
  },

  wait: {
    label: 'Wait',
    category: 'Utilities',
    target: true,
    fields: [{
      key: 'state',
      label: 'Wait state',
      type: 'select',
      fallback: 'visible',
      options: [
        'visible',
        'hidden',
        'attached',
        'detached',
      ],
    }],
  },

  select: {
    label: 'Select option',
    category: 'Elements',
    target: true,
    fields: [{ key: 'value', label: 'Option value' }],
  },

  check: {
    label: 'Check',
    category: 'Elements',
    target: true,
  },

  uncheck: {
    label: 'Uncheck',
    category: 'Elements',
    target: true,
  },

  extract_text: {
    label: 'Extract text',
    category: 'Elements',
    target: true,
    fields: [{ key: 'key', label: 'Output key' }],
  },

  mouse_move: {
    label: 'Mouse move',
    category: 'Mouse',
    target: true,
    fields: [
      { key: 'x', label: 'X', type: 'number' },
      { key: 'y', label: 'Y', type: 'number' },
    ],
  },

  mouse_drag: {
    label: 'Mouse drag',
    category: 'Mouse',
    fields: [
      { key: 'start_x', label: 'Start X', type: 'number' },
      { key: 'start_y', label: 'Start Y', type: 'number' },
      { key: 'end_x', label: 'End X', type: 'number' },
      { key: 'end_y', label: 'End Y', type: 'number' },
    ],
  },

  scroll: {
    label: 'Scroll',
    category: 'Mouse',
    fields: [{
      key: 'pixels',
      label: 'Pixels',
      type: 'number',
      fallback: 600,
    }],
  },

  screenshot: {
    label: 'Screenshot',
    category: 'Page',
    target: true,
  },

  select_file: {
    label: 'Select file',
    category: 'Media',
    target: true,
    fields: [{
      key: 'value',
      label: 'File path / Expression',
    }],
  },

  upload_media: {
    label: 'Upload media',
    category: 'Media',
    target: true,
    fields: [{
      key: 'value',
      label: 'Media path / Expression',
    }],
  },

  download: {
    label: 'Download',
    category: 'Media',
    target: true,
    fields: [
      { key: 'url', label: 'Download URL' },
      { key: 'filename', label: 'Filename' },
    ],
  },

  new_tab: {
    label: 'New tab',
    category: 'Tabs',
    fields: [{ key: 'url', label: 'URL' }],
  },

  switch_tab: {
    label: 'Switch tab',
    category: 'Tabs',
    fields: [{
      key: 'tab',
      label: 'Tab index',
      type: 'number',
      fallback: 0,
    }],
  },
}

const inputClass =
  'w-full min-w-0 rounded-lg border border-zinc-200 ' +
  'bg-white px-2.5 py-2 text-xs outline-none ' +
  'focus:border-violet-500 dark:border-zinc-700 ' +
  'dark:bg-zinc-900 dark:text-zinc-100'

const labelClass =
  'mb-1 block text-[10px] font-medium ' +
  'text-zinc-500 dark:text-zinc-400'

const iconButton =
  'grid size-7 shrink-0 place-items-center rounded-md ' +
  'text-zinc-500 hover:bg-zinc-200 disabled:opacity-30 ' +
  'dark:hover:bg-zinc-700'

const buttonClass =
  'inline-flex items-center justify-center gap-1.5 ' +
  'rounded-lg border border-zinc-200 px-2.5 py-2 ' +
  'text-[11px] font-medium hover:bg-zinc-100 ' +
  'disabled:opacity-40 dark:border-zinc-700 ' +
  'dark:hover:bg-zinc-800'

const panelClass =
  'rounded-xl border border-zinc-200 bg-white ' +
  'dark:border-zinc-700 dark:bg-zinc-900'

function targetValue(action: BrowserAction) {
  return typeof action.target === 'string'
    ? action.target
    : action.target?.value || ''
}

function summary(action: BrowserAction) {
  if (action.command === 'navigate') {
    return String(action.url || action.value || '')
  }

  return targetValue(action) ||
    String(action.url || action.value || '')
}

function CommandIcon({ command }: { command: string }) {
  const Icon = command === 'wait'
    ? Clock3
    : command.includes('click') || command.includes('mouse')
      ? MousePointer2
      : ['press', 'type', 'fill'].includes(command)
        ? Keyboard
        : command === 'navigate'
          ? Globe
          : FileCode2

  return <Icon size={15} className="shrink-0 text-violet-500"/>
}

function StatusIcon({ status }: { status?: string }) {
  if (status === 'running') {
    return <LoaderCircle size={15} className="animate-spin text-violet-500"/>
  }

  if (status === 'completed') {
    return <CheckCircle2 size={15} className="text-emerald-500"/>
  }

  if (status === 'failed') {
    return <XCircle size={15} className="text-red-500"/>
  }

  if (status === 'skipped') {
    return <CircleAlert size={15} className="text-amber-500"/>
  }

  return null
}

function TargetEditor({
  action,
  onChange,
}: {
  action: BrowserAction
  onChange: (action: BrowserAction) => void
}) {
  const target: Target =
    typeof action.target === 'string'
      ? { strategy: 'css', value: action.target }
      : action.target || {
          strategy: 'css',
          value: '',
        }

  function patch(values: Partial<Target>) {
    onChange({
      ...action,
      target: {
        ...target,
        ...values,
      },
    })
  }

  return (
    <div className="space-y-2">

      <label className={labelClass}>
        Target selector
      </label>

      <select
        className={inputClass}
        value={target.strategy}
        onChange={e => patch({
          strategy: e.target.value,
        })}
      >
        {[
          ['css', 'CSS Selector'],
          ['text', 'Text'],
          ['role', 'Role'],
          ['label', 'Label'],
          ['placeholder', 'Placeholder'],
          ['dialog_text', 'Dialog Text'],
        ].map(([value, label]) => (
          <option key={value} value={value}>
            {label}
          </option>
        ))}
      </select>

      {target.strategy === 'role' && (
        <input
          className={inputClass}
          placeholder="Role: button"
          value={target.role || ''}
          onChange={e => patch({
            role: e.target.value,
          })}
        />
      )}

      {target.strategy === 'dialog_text' && (
        <input
          className={inputClass}
          placeholder="Dialog name"
          value={target.dialog || ''}
          onChange={e => patch({
            dialog: e.target.value,
          })}
        />
      )}

      <input
        className={`${inputClass} font-mono`}
        placeholder="#element-id"
        value={target.value}
        onChange={e => patch({
          value: e.target.value,
        })}
      />

      {target.strategy !== 'css' && (
        <label className="flex items-center gap-2 text-xs">
          <input
            type="checkbox"
            className="accent-violet-600"
            checked={target.exact !== false}
            onChange={e => patch({
              exact: e.target.checked,
            })}
          />
          Exact match
        </label>
      )}

      {target.strategy === 'dialog_text' && (
        <label className="flex items-center gap-2 text-xs">
          <input
            type="checkbox"
            className="accent-violet-600"
            checked={target.dialog_exact !== false}
            onChange={e => patch({
              dialog_exact: e.target.checked,
            })}
          />
          Exact dialog name
        </label>
      )}

      {action.target !== undefined && (
        <button
          type="button"
          className="text-[10px] text-zinc-500 hover:text-red-500"
          onClick={() => {
            const next = { ...action }
            delete next.target
            onChange(next)
          }}
        >
          Clear target
        </button>
      )}

    </div>
  )
}

function CommandFields({
  action,
  onChange,
}: {
  action: BrowserAction
  onChange: (action: BrowserAction) => void
}) {
  const definition = COMMANDS[action.command]

  function patch(key: string, value: unknown) {
    onChange({
      ...action,
      [key]: value,
    })
  }

  return (
    <div className="space-y-3">

      <div>
        <label className={labelClass}>Operation</label>

        <select
          className={inputClass}
          value={action.command}
          onChange={e => patch('command', e.target.value)}
        >
          {!definition && (
            <option value={action.command}>
              {action.command}
            </option>
          )}

          {Object.entries(COMMANDS).map(([key, item]) => (
            <option key={key} value={key}>
              {item.label}
            </option>
          ))}
        </select>
      </div>

      {definition?.target && (
        <TargetEditor
          action={action}
          onChange={onChange}
        />
      )}

      {definition?.fields?.map(field => (
        <div key={field.key}>

          <label className={labelClass}>
            {field.label}
          </label>

          {field.type === 'select' ? (
            <select
              className={inputClass}
              value={String(
                action[field.key] ??
                field.fallback ??
                ''
              )}
              onChange={e =>
                patch(field.key, e.target.value)
              }
            >
              {field.options?.map(option => (
                <option key={option} value={option}>
                  {option}
                </option>
              ))}
            </select>
          ) : (
            <input
              className={inputClass}
              type={field.type || 'text'}
              value={String(
                action[field.key] ??
                field.fallback ??
                ''
              )}
              onChange={e => {

                if (field.type === 'number') {
                  const raw = e.target.value

                  if (!raw) {
                    const next = { ...action }
                    delete next[field.key]
                    onChange(next)
                    return
                  }

                  patch(field.key, Number(raw))
                } else {
                  patch(field.key, e.target.value)
                }
              }}
            />
          )}

        </div>
      ))}

      <div>
        <label className={labelClass}>
          Timeout (ms)
        </label>

        <input
          className={inputClass}
          type="number"
          min={100}
          max={600000}
          step={100}
          value={action.timeout_ms ?? 30000}
          onChange={e => patch(
            'timeout_ms',
            Number(e.target.value),
          )}
        />
      </div>

      <label className="flex items-center gap-2 rounded-lg border border-zinc-200 p-2.5 text-xs dark:border-zinc-700">

        <input
          type="checkbox"
          className="accent-violet-600"
          checked={action.optional === true}
          onChange={e => patch(
            'optional',
            e.target.checked,
          )}
        />

        <div>
          <p className="font-medium">
            Optional command
          </p>

          <p className="mt-0.5 text-[10px] text-zinc-500">
            Use existing provider optional handling.
          </p>
        </div>

      </label>

    </div>
  )
}

export function BrowserCommandsEditor({
  actions,
  onChange,
  browserName,
  browserUrl,
  connected,
  canExecute,
  onStart,
  onClose,
  onExecute,
}: Props) {

  const [tab, setTab] =
    useState<'commands' | 'settings' | 'logs'>('commands')

  const [expanded, setExpanded] =
    useState<number[]>([])

  const [results, setResults] =
    useState<Record<number, CommandResult>>({})

  const [search, setSearch] = useState('')

  const [filter, setFilter] = useState('all')

  const [picker, setPicker] = useState(false)

  const [pickerSearch, setPickerSearch] = useState('')

  const [busy, setBusy] = useState(false)

  const [running, setRunning] =
    useState<number | null>(null)

  const [error, setError] = useState('')

  const [drag, setDrag] =
    useState<number | null>(null)

  const stopRef = useRef(false)

  const lockRef = useRef(false)

  const fileRef = useRef<HTMLInputElement>(null)

  function commit(next: BrowserAction[]) {

    if (lockRef.current) return

    onChange(next)

    setResults({})
  }

  function toggle(index: number) {

    setExpanded(current =>
      current.includes(index)
        ? current.filter(item => item !== index)
        : [...current, index]
    )
  }

  function update(index: number, action: BrowserAction) {

    commit(actions.map((item, i) =>
      i === index ? action : item
    ))
  }

  function add(command: string) {

    const action: BrowserAction = {
      command,
      timeout_ms: 30000,
      optional: false,
    }

    for (const field of COMMANDS[command]?.fields || []) {
      if (field.fallback !== undefined) {
        action[field.key] = field.fallback
      }
    }

    commit([...actions, action])

    setExpanded([actions.length])

    setPicker(false)

    setPickerSearch('')
  }

  function remove(index: number) {

    commit(actions.filter((_, i) => i !== index))

    setExpanded([])
  }

  function duplicate(index: number) {

    const next = [...actions]

    next.splice(
      index + 1,
      0,
      structuredClone(actions[index]),
    )

    commit(next)

    setExpanded([index + 1])
  }

  function move(from: number, to: number) {

    if (
      from === to ||
      to < 0 ||
      to >= actions.length ||
      busy
    ) return

    const next = [...actions]

    const [action] = next.splice(from, 1)

    next.splice(to, 0, action)

    commit(next)

    setExpanded([])
  }

  async function sessionAction(
    callback: () => Promise<unknown>
  ) {

    if (lockRef.current) return

    lockRef.current = true

    setBusy(true)

    setError('')

    try {

      await callback()

    } catch (exc) {

      setError(
        exc instanceof Error
          ? exc.message
          : String(exc)
      )

    } finally {

      lockRef.current = false

      setBusy(false)
    }
  }

  async function run(
    start = 0,
    end = actions.length - 1,
  ) {

    if (
      lockRef.current ||
      !connected ||
      !canExecute ||
      !actions.length
    ) return

    lockRef.current = true

    stopRef.current = false

    setBusy(true)

    setError('')

    try {

      for (let i = start; i <= end; i++) {

        if (stopRef.current) break

        const action = actions[i]

        if (!action) continue

        setRunning(i)

        const started = performance.now()

        setResults(previous => ({
          ...previous,
          [i]: {
            command: action.command,
            status: 'running',
          },
        }))

        try {

          const result = await onExecute(i)

          setResults(previous => ({
            ...previous,
            [i]: result,
          }))

          if (
            result.status !== 'completed' &&
            result.status !== 'skipped'
          ) break

        } catch (exc) {

          setResults(previous => ({
            ...previous,
            [i]: {
              command: action.command,
              status: 'failed',
              error: exc instanceof Error
                ? exc.message
                : String(exc),
              elapsed_seconds:
                (performance.now() - started) / 1000,
            },
          }))

          break
        }
      }

    } finally {

      setRunning(null)

      setBusy(false)

      lockRef.current = false
    }
  }

  function exportJson() {

    const blob = new Blob(
      [JSON.stringify(actions, null, 2)],
      { type: 'application/json' },
    )

    const url = URL.createObjectURL(blob)

    const anchor = document.createElement('a')

    anchor.href = url

    anchor.download = 'browser-commands.json'

    anchor.click()

    setTimeout(
      () => URL.revokeObjectURL(url),
      1000,
    )
  }

  async function importJson(file: File) {

    if (lockRef.current) return

    try {

      const parsed = JSON.parse(await file.text())

      const next = Array.isArray(parsed)
        ? parsed
        : parsed?.settings?.actions ?? parsed?.actions

      if (
        !Array.isArray(next) ||
        !next.every(item =>
          item &&
          typeof item === 'object' &&
          !Array.isArray(item) &&
          typeof item.command === 'string'
        )
      ) {
        throw new Error('Invalid browser commands JSON')
      }

      commit(next)

      setExpanded([])

      setError('')

    } catch (exc) {

      setError(
        exc instanceof Error
          ? exc.message
          : String(exc)
      )
    }
  }

  const completed = Object.values(results)
    .filter(result => result.status === 'completed').length

  const failed = Object.values(results)
    .filter(result => result.status === 'failed').length

  const skipped = Object.values(results)
    .filter(result => result.status === 'skipped').length

  const progress = actions.length
    ? Math.round(
        (completed + failed + skipped) /
        actions.length * 100
      )
    : 0

  const visibleActions = actions
    .map((action, index) => ({ action, index }))
    .filter(({ action, index }) => {

      const text = [
        action.command,
        summary(action),
      ].join(' ').toLowerCase()

      const status = results[index]?.status || 'pending'

      return text.includes(search.toLowerCase()) &&
        (filter === 'all' || filter === status)
    })

  return (
    <div className="min-w-0 space-y-3 text-zinc-800 dark:text-zinc-100">

      {/* HEADER */}

      <div className="flex items-center gap-3">

        <div className="grid size-10 shrink-0 place-items-center rounded-xl bg-violet-500/10 text-violet-500">
          <ListChecks size={21}/>
        </div>

        <div className="min-w-0 flex-1">

          <h3 className="text-sm font-semibold">
            Browser Commands
          </h3>

          <p className="text-[11px] text-zinc-500">
            {actions.length} commands
          </p>

        </div>

        <button
          type="button"
          title="Export JSON"
          className={iconButton}
          onClick={exportJson}
        >
          <Download size={15}/>
        </button>

      </div>

      {/* TABS */}

      <div className="flex rounded-xl bg-zinc-100 p-1 dark:bg-zinc-800">

        {(['commands', 'settings', 'logs'] as const)
          .map(item => (

          <button
            type="button"
            key={item}
            onClick={() => setTab(item)}
            className={
              'flex-1 rounded-lg py-2 text-xs font-medium capitalize ' +
              (tab === item
                ? 'bg-white shadow-sm dark:bg-zinc-700'
                : 'text-zinc-500')
            }
          >
            {item}
          </button>

        ))}

      </div>

      {/* BROWSER SESSION */}

      <section className={`${panelClass} space-y-3 p-3`}>

        <div className="flex items-center gap-2">

          <Globe size={16} className="text-violet-500"/>

          <span className="min-w-0 flex-1 truncate text-xs font-semibold">
            {browserName}
          </span>

          <span className="flex items-center gap-1.5 text-[10px] text-zinc-500">

            <span className={
              'size-2 rounded-full ' +
              (connected
                ? 'bg-emerald-500'
                : 'bg-zinc-400')
            }/>

            {connected ? 'Connected' : 'Closed'}

          </span>

        </div>

        {browserUrl && (
          <p
            title={browserUrl}
            className="truncate rounded-lg bg-zinc-50 p-2 font-mono text-[10px] text-zinc-500 dark:bg-zinc-800"
          >
            {browserUrl}
          </p>
        )}

        {!canExecute && (
          <p className="text-[10px] text-amber-600">
            A connected Playwright Browser is required
            for developer testing.
          </p>
        )}

        <div className="flex flex-wrap gap-1.5">

          <button
            type="button"
            className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg bg-violet-600 px-3 py-2 text-xs font-semibold text-white hover:bg-violet-700 disabled:opacity-40"
            disabled={
              busy ||
              !connected ||
              !canExecute ||
              !actions.length
            }
            onClick={() => void run()}
          >
            <Play size={13}/>
            Run all
          </button>

          <button
            type="button"
            title="Stop after current command"
            className={buttonClass}
            disabled={running === null}
            onClick={() => {
              stopRef.current = true
            }}
          >
            <Square size={12}/>
          </button>

          <button
            type="button"
            title={connected ? 'Restart browser' : 'Start browser'}
            className={buttonClass}
            disabled={!canExecute || busy}
            onClick={() => void sessionAction(onStart)}
          >
            {connected
              ? <RefreshCw size={13}/>
              : <Play size={13}/>
            }

            {connected ? 'Restart' : 'Start'}

          </button>

          <button
            type="button"
            title="Close browser"
            className={buttonClass}
            disabled={!connected || busy}
            onClick={() => void sessionAction(onClose)}
          >
            <Power size={13}/>
          </button>

        </div>

        {error && (
          <p className="break-words rounded-lg bg-red-500/10 p-2 text-[11px] text-red-500">
            {error}
          </p>
        )}

      </section>

      {tab === 'commands' && (
        <>

          {/* TOOLBAR */}

          <div className="flex gap-2">

            <div className="relative min-w-0 flex-1">

              <Search
                size={14}
                className="absolute left-2.5 top-2.5 text-zinc-400"
              />

              <input
                className={`${inputClass} pl-8`}
                placeholder="Search commands..."
                value={search}
                onChange={e => setSearch(e.target.value)}
              />

            </div>

            <select
              className={`${inputClass} !w-28`}
              value={filter}
              onChange={e => setFilter(e.target.value)}
            >
              <option value="all">All</option>
              <option value="pending">Pending</option>
              <option value="completed">Completed</option>
              <option value="failed">Failed</option>
              <option value="skipped">Skipped</option>
            </select>

          </div>

          <div className="flex items-center gap-1">

            <span className="flex-1 text-xs font-semibold">
              Commands
            </span>

            <button
              type="button"
              className={iconButton}
              title="Expand all"
              onClick={() => setExpanded(
                actions.map((_, index) => index)
              )}
            >
              <ChevronsUpDown size={15}/>
            </button>

            <button
              type="button"
              className={iconButton}
              title="Collapse all"
              onClick={() => setExpanded([])}
            >
              <ChevronsDownUp size={15}/>
            </button>

            <button
              type="button"
              className={iconButton}
              title="Import JSON"
              disabled={busy}
              onClick={() => fileRef.current?.click()}
            >
              <Upload size={15}/>
            </button>

            <input
              ref={fileRef}
              type="file"
              hidden
              accept=".json,application/json"
              onChange={e => {

                const file = e.target.files?.[0]

                if (file) void importJson(file)

                e.target.value = ''
              }}
            />

          </div>

          {/* SINGLE COMMAND LIST */}

          <section className={`${panelClass} overflow-hidden`}>

            {visibleActions.map(({ action, index }) => {

              const result = results[index]

              const open = expanded.includes(index)

              const title =
                COMMANDS[action.command]?.label ||
                action.command

              return (
                <div
                  key={index}
                  className="border-b border-zinc-200 last:border-b-0 dark:border-zinc-700"
                  onDragOver={e => {
                    if (!busy) e.preventDefault()
                  }}
                  onDrop={e => {

                    e.preventDefault()

                    if (drag !== null) move(drag, index)

                    setDrag(null)
                  }}
                >

                  <div className="flex min-w-0 items-center gap-1.5 p-2 hover:bg-zinc-50 dark:hover:bg-zinc-800/50">

                    <span
                      draggable={!busy}
                      className="cursor-grab text-zinc-400"
                      onDragStart={e => {

                        e.dataTransfer.effectAllowed = 'move'

                        e.dataTransfer.setData(
                          'text/plain',
                          String(index),
                        )

                        setDrag(index)
                      }}
                      onDragEnd={() => setDrag(null)}
                    >
                      <GripVertical size={13}/>
                    </span>

                    <span className="w-4 shrink-0 text-[10px] tabular-nums text-zinc-400">
                      {String(index + 1).padStart(2, '0')}
                    </span>

                    <button
                      type="button"
                      className="flex min-w-0 flex-1 items-center gap-2 text-left"
                      onClick={() => toggle(index)}
                    >

                      <CommandIcon command={action.command}/>

                      <div className="min-w-0 flex-1">

                        <div className="flex items-center gap-1">

                          <p className="truncate text-xs font-medium">
                            {title}
                          </p>

                          {action.optional && (
                            <span className="rounded bg-zinc-100 px-1 text-[8px] text-zinc-500 dark:bg-zinc-800">
                              Optional
                            </span>
                          )}

                        </div>

                        <p
                          title={summary(action)}
                          className="truncate font-mono text-[10px] text-zinc-400"
                        >
                          {summary(action)}
                        </p>

                      </div>

                    </button>

                    {result?.elapsed_seconds != null && (
                      <span className="text-[9px] tabular-nums text-zinc-400">
                        {result.elapsed_seconds.toFixed(1)}s
                      </span>
                    )}

                    <StatusIcon status={result?.status}/>

                    <button
                      type="button"
                      title="Run command"
                      className={iconButton}
                      disabled={
                        busy ||
                        !connected ||
                        !canExecute
                      }
                      onClick={() => void run(index, index)}
                    >
                      <Play size={12}/>
                    </button>

                    <button
                      type="button"
                      className={iconButton}
                      aria-expanded={open}
                      onClick={() => toggle(index)}
                    >
                      {open
                        ? <ChevronDown size={14}/>
                        : <ChevronRight size={14}/>
                      }
                    </button>

                  </div>

                  {result?.error && (
                    <p className="mx-2 mb-2 break-words rounded-lg bg-red-500/10 p-2 text-[10px] text-red-500">
                      {result.error}
                    </p>
                  )}

                  {open && (
                    <div className="space-y-3 border-t border-zinc-200 bg-zinc-50/70 p-3 dark:border-zinc-700 dark:bg-zinc-950/40">

                      <fieldset disabled={busy} className="min-w-0">

                        <CommandFields
                          action={action}
                          onChange={next => update(index, next)}
                        />

                      </fieldset>

                      <div className="flex flex-wrap gap-1">

                        <button
                          type="button"
                          className={iconButton}
                          title="Move up"
                          disabled={busy || index === 0}
                          onClick={() => move(index, index - 1)}
                        >
                          <ArrowUp size={14}/>
                        </button>

                        <button
                          type="button"
                          className={iconButton}
                          title="Move down"
                          disabled={
                            busy ||
                            index === actions.length - 1
                          }
                          onClick={() => move(index, index + 1)}
                        >
                          <ArrowDown size={14}/>
                        </button>

                        <button
                          type="button"
                          className={iconButton}
                          title="Duplicate"
                          disabled={busy}
                          onClick={() => duplicate(index)}
                        >
                          <Copy size={14}/>
                        </button>

                        <div className="flex-1"/>

                        <button
                          type="button"
                          className={`${iconButton} hover:!text-red-500`}
                          title="Delete"
                          disabled={busy}
                          onClick={() => remove(index)}
                        >
                          <Trash2 size={14}/>
                        </button>

                      </div>

                      <div className="flex flex-wrap gap-1.5">

                        <button
                          type="button"
                          className={`${buttonClass} flex-1`}
                          disabled={
                            busy ||
                            !connected ||
                            !canExecute
                          }
                          onClick={() => void run(index)}
                        >
                          Run from here
                        </button>

                        <button
                          type="button"
                          className={`${buttonClass} flex-1`}
                          disabled={
                            busy ||
                            !connected ||
                            !canExecute
                          }
                          onClick={() => void run(0, index)}
                        >
                          Run until here
                        </button>

                      </div>

                    </div>
                  )}

                </div>
              )
            })}

            {!visibleActions.length && (
              <p className="py-8 text-center text-xs text-zinc-400">
                No commands found.
              </p>
            )}

          </section>

          {/* COMMAND PICKER */}

          <button
            type="button"
            disabled={busy}
            onClick={() => setPicker(current => !current)}
            className="flex w-full items-center justify-center gap-2 rounded-xl border border-dashed border-violet-400 bg-violet-500/5 py-3 text-xs font-semibold text-violet-500 hover:bg-violet-500/10 disabled:opacity-40"
          >
            <Plus size={15}/>
            Add command
          </button>

          {picker && (
            <section className={`${panelClass} space-y-2 p-2`}>

              <input
                autoFocus
                className={inputClass}
                placeholder="Find command..."
                value={pickerSearch}
                onChange={e => setPickerSearch(e.target.value)}
              />

              <div className="max-h-72 overflow-y-auto [scrollbar-width:thin]">

                {Array.from(
                  new Set(
                    Object.values(COMMANDS)
                      .map(item => item.category)
                  )
                ).map(category => {

                  const items = Object.entries(COMMANDS)
                    .filter(([key, item]) =>
                      item.category === category &&
                      `${key} ${item.label}`
                        .toLowerCase()
                        .includes(pickerSearch.toLowerCase())
                    )

                  if (!items.length) return null

                  return (
                    <div key={category}>

                      <p className="px-2 py-2 text-[10px] font-semibold uppercase tracking-wider text-zinc-400">
                        {category}
                      </p>

                      {items.map(([key, item]) => (

                        <button
                          type="button"
                          key={key}
                          disabled={busy}
                          onClick={() => add(key)}
                          className="flex w-full items-center gap-2 rounded-lg p-2 text-left text-xs hover:bg-zinc-100 dark:hover:bg-zinc-800"
                        >
                          <CommandIcon command={key}/>

                          <span className="flex-1">
                            {item.label}
                          </span>

                          <Plus size={12}/>

                        </button>

                      ))}

                    </div>
                  )
                })}

              </div>

            </section>
          )}

          {/* PROGRESS */}

          <div className="space-y-2">

            <div className="flex justify-between text-[10px] text-zinc-500">

              <span>
                {completed} completed · {failed} failed · {skipped} skipped
              </span>

              <span>{progress}%</span>

            </div>

            <div className="h-1.5 overflow-hidden rounded-full bg-zinc-200 dark:bg-zinc-800">

              <div
                className="h-full rounded-full bg-violet-500 transition-all"
                style={{ width: `${progress}%` }}
              />

            </div>

          </div>

        </>
      )}

      {tab === 'settings' && (
        <section className={`${panelClass} space-y-3 p-3`}>

          <p className="text-xs font-semibold">
            Command settings
          </p>

          <p className="text-[11px] text-zinc-500">
            Timeout, target and optional behavior
            are configured separately for each command.
          </p>

          <button
            type="button"
            className={`${buttonClass} w-full`}
            disabled={busy}
            onClick={() => setResults({})}
          >
            <RefreshCw size={13}/>
            Clear execution results
          </button>

          <button
            type="button"
            className={`${buttonClass} w-full`}
            onClick={exportJson}
          >
            <Download size={13}/>
            Export JSON
          </button>

        </section>
      )}

      {tab === 'logs' && (
        <section className={`${panelClass} overflow-hidden`}>

          {Object.entries(results).map(([index, result]) => (

            <div
              key={index}
              className="space-y-2 border-b border-zinc-200 p-3 last:border-b-0 dark:border-zinc-700"
            >

              <div className="flex items-center gap-2">

                <StatusIcon status={result.status}/>

                <span className="flex-1 text-xs font-medium">
                  {Number(index) + 1}. {result.command}
                </span>

                <span className="text-[10px] capitalize text-zinc-500">
                  {result.status}
                </span>

              </div>

              {result.elapsed_seconds != null && (
                <p className="text-[10px] text-zinc-400">
                  Duration: {result.elapsed_seconds.toFixed(3)}s
                </p>
              )}

              {result.error && (
                <p className="break-words text-[11px] text-red-500">
                  {result.error}
                </p>
              )}

            </div>

          ))}

          {!Object.keys(results).length && (
            <p className="py-8 text-center text-xs text-zinc-400">
              No execution logs.
            </p>
          )}

        </section>
      )}

    </div>
  )
}