import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react'

import {
  AlertCircle,
  CheckCircle2,
  Clock3,
  Link2,
  Play,
  Plus,
  RefreshCw,
  Trash2,
  LoaderCircle,
  XCircle,
  Youtube,
  Globe,
  Braces,
  TerminalSquare,
  X,
} from 'lucide-react'

import { api } from '../../../lib/api'
import { useEditor } from '../../../stores/editorStore'

import { JsonEditor } from '../../ui/JsonEditor'

import {
  Group,
  CheckField,
  inputStyle,
  mutedStyle,
  fieldStyle,
  secondaryButton,
  inspectorIconButton,
} from './InspectorFields'

// ==================================================
// Types
// ==================================================

type CommandKind =
  | 'http_json'
  | 'json_extract'
  | 'selenium_youtube_comments'

type Trigger =
  | 'manual'
  | 'on_start'
  | 'on_end'
  | 'on_repeat'

type Command = {
  id: number
  name: string
  kind: CommandKind
  config: Record<string, unknown>
}

type Binding = {
  id: number
  project_id: number
  clip_id: string
  command_id: number
  trigger: Trigger
  enabled: boolean
  inputs: Record<string, unknown>
  output_mapping: Record<string, string>
}

type Run = {
  id: number
  binding_id: number

  state:
    | 'queued'
    | 'running'
    | 'completed'
    | 'failed'

  output: unknown
  error: string | null
}

// ==================================================
// Command examples
// ==================================================

const examples = {
  selenium_youtube_comments: {
    name: 'YouTube Comments Scraper',
    label: 'YouTube Comments',

    icon: Youtube,

    config: {
      max_comments: 20,
    },

    inputs: {
      video_url:
        'https://www.youtube.com/watch?v=VIDEO_ID',
    },

    mapping: {
      'comments.0.text': 'youtube_comment',
    },

    description:
      'Use a dedicated authorized local Chrome profile. Login, CAPTCHA bypass and unsafe .pkl loading are not performed.',
  },

  http_json: {
    name: 'Fetch JSON API',
    label: 'HTTPS JSON API',

    icon: Globe,

    config: {
      method: 'GET',
      url: 'https://api.example.com/example',
    },

    inputs: {},

    mapping: {},

    description:
      'Request an HTTPS JSON API on the backend allowlist (CLIPTORA_COMMAND_ALLOWED_HOSTS).',
  },

  json_extract: {
    name: 'Extract JSON Field',
    label: 'JSON Extract',

    icon: Braces,

    config: {
      path: 'comments.0.text',
    },

    inputs: {
      data: {
        comments: [
          {
            author: 'Example',
            text: 'Sample comment',
          },
        ],
      },
    },

    mapping: {},

    description:
      'Extract a single field from JSON without executing arbitrary code.',
  },
}

const initialKind: CommandKind =
  'selenium_youtube_comments'

const triggerOptions: {
  value: Trigger
  label: string
}[] = [
  {
    value: 'manual',
    label: 'Manual',
  },
  {
    value: 'on_start',
    label: 'On clip start',
  },
  {
    value: 'on_end',
    label: 'On clip end',
  },
  {
    value: 'on_repeat',
    label: 'On repeat',
  },
]

// ==================================================
// Shared styles
// ==================================================

const inlineField = `
  flex min-w-0 items-center gap-2
  text-[11px]
  text-gray-600
  dark:text-gray-400
`

const primaryButton = `
  inline-flex h-8 w-full min-w-0
  items-center justify-center gap-1.5
  rounded-md
  bg-violet-600
  px-2.5
  text-[11px] font-medium
  text-white
  transition-colors
  hover:bg-violet-700
  disabled:cursor-not-allowed
  disabled:opacity-40
`

// ==================================================
// Helpers
// ==================================================

function showJson(value: unknown): string {
  return JSON.stringify(value, null, 2) ?? ''
}

function safeJson(
  raw: string,
): Record<string, unknown> {
  const value: unknown = JSON.parse(raw)

  if (
    !value ||
    typeof value !== 'object' ||
    Array.isArray(value)
  ) {
    throw new Error(
      'Enter a JSON object, e.g. {"key": "value"}',
    )
  }

  return value as Record<string, unknown>
}

function getCommandLabel(kind: CommandKind) {
  return examples[kind]?.label ?? kind
}

function getTriggerLabel(trigger: Trigger) {
  return triggerOptions.find(
    item => item.value === trigger,
  )?.label ?? trigger
}

function getErrorMessage(
  error: unknown,
  fallback: string,
) {
  return error instanceof Error
    ? error.message
    : fallback
}

// ==================================================
// Execution status
// ==================================================

function RunStatus({
  run,
}: {
  run: Run
}) {
  const running = run.state === 'running'
  const completed = run.state === 'completed'
  const failed = run.state === 'failed'

  const Icon = completed
    ? CheckCircle2
    : failed
      ? XCircle
      : running
        ? LoaderCircle
        : Clock3

  const color = completed
    ? 'text-emerald-600 dark:text-emerald-400'
    : failed
      ? 'text-rose-600 dark:text-rose-400'
      : 'text-violet-600 dark:text-violet-300'

  return (
    <span
      className="
        inline-flex min-w-0
        items-center gap-1
        text-[10px]
      "
    >
      <Icon
        size={12}
        className={`
          shrink-0
          ${color}
          ${running ? 'animate-spin' : ''}
        `}
      />

      <span className={color}>
        {run.state}
      </span>

      <span className="text-gray-400 tabular-nums">
        #{run.id}
      </span>
    </span>
  )
}

// ==================================================
// Attached command
// ==================================================

function AttachedCommand({
  binding,
  definition,
  latest,
  busy,
  isRunning,
  onEnabled,
  onRun,
  onRemove,
}: {
  binding: Binding
  definition?: Command
  latest?: Run
  busy: boolean
  isRunning: boolean
  onEnabled: (enabled: boolean) => void
  onRun: () => void
  onRemove: () => void
}) {
  const [showOutput, setShowOutput] =
    useState(false)

  const Icon = definition
    ? examples[definition.kind]?.icon ??
      TerminalSquare
    : TerminalSquare

  return (
    <div
      className="
        min-w-0 overflow-hidden
        rounded-lg
        border border-gray-300/60
        dark:border-white/[0.08]
      "
    >

      {/* Command header */}

      <div
        className="
          flex min-w-0 items-center gap-2
          px-2 py-2
        "
      >

        <div
          className="
            flex h-8 w-8 shrink-0
            items-center justify-center
            rounded-md
            bg-violet-500/10
            text-violet-600
            dark:text-violet-300
          "
        >
          <Icon size={16}/>
        </div>

        <div className="min-w-0 flex-1">

          <p
            title={
              definition?.name ??
              'Missing saved command'
            }
            className="
              truncate
              text-[11px] font-semibold
              text-gray-800
              dark:text-gray-100
            "
          >
            {definition?.name ??
              'Missing saved command'}
          </p>

          <p
            className="
              mt-0.5 truncate
              text-[10px]
              text-gray-500
              dark:text-gray-400
            "
          >
            {
              definition
                ? getCommandLabel(definition.kind)
                : 'Unknown command'
            }

            {' · '}

            {getTriggerLabel(binding.trigger)}
          </p>

        </div>

        {/* Run */}

        <button
          type="button"
          title="Run command"
          aria-label="Run command"
          disabled={
            busy ||
            !binding.enabled ||
            !definition ||
            isRunning
          }
          onClick={onRun}
          className={`
            ${secondaryButton}
            !w-7 !px-0 shrink-0
            hover:!text-emerald-600
          `}
        >
          <Play size={13}/>
        </button>

        {/* Detach */}

        <button
          type="button"
          title="Detach command from clip"
          aria-label="Detach command from clip"
          disabled={busy}
          onClick={onRemove}
          className={`
            ${secondaryButton}
            !w-7 !px-0 shrink-0
            hover:!text-rose-500
          `}
        >
          <Trash2 size={13}/>
        </button>

      </div>

      {/* Command status */}

      <div
        className="
          flex min-w-0 flex-wrap
          items-center gap-x-2 gap-y-0.5

          border-t border-gray-300/40
          dark:border-white/[0.06]

          px-2 py-0.5
        "
      >

        <div className="w-[82px] shrink-0">
          <CheckField
            label="Enabled"
            checked={binding.enabled}
            disabled={busy}
            onChange={onEnabled}
          />
        </div>

        {latest && (
          <>
            <span
              className="
                h-4 w-px shrink-0
                bg-gray-300/60
                dark:bg-white/10
              "
            />

            <RunStatus run={latest}/>
          </>
        )}

        {latest?.state === 'completed' && (
          <button
            type="button"
            aria-expanded={showOutput}
            onClick={() =>
              setShowOutput(previous => !previous)
            }
            className="
              ml-auto
              text-[10px]
              text-gray-500
              dark:text-gray-400
              hover:text-violet-600
              dark:hover:text-violet-300
            "
          >
            {
              showOutput
                ? 'Hide output'
                : 'View JSON output'
            }
          </button>
        )}

      </div>

      {/* Error */}

      {latest?.error && (
        <p
          role="alert"
          className="
            mx-2 mb-2
            break-words
            rounded-md
            bg-rose-500/[0.06]
            px-2 py-1.5
            text-[10px] leading-4
            text-rose-600
            dark:text-rose-400
          "
        >
          {latest.error}
        </p>
      )}

      {/* Output JSON */}

      {latest?.state === 'completed' &&
        showOutput && (
          <div
            className="
              min-w-0
              border-t border-gray-300/40
              dark:border-white/[0.06]
              p-2
            "
          >
            <JsonEditor
              label="Execution output"
              value={showJson(latest.output)}
              onChange={() => {}}
              rows={6}
              readOnly
            />
          </div>
        )}

    </div>
  )
}

// ==================================================
// Main entry
// ==================================================

export function ClipCommandsSection({
  clipId,
}: {
  clipId: string
}) {
  const projectId = useEditor(
    state => state.projectId,
  )

  return (
    <ClipCommandsContent
      key={`${projectId ?? 'none'}:${clipId}`}
      clipId={clipId}
    />
  )
}

// ==================================================
// Commands content
// ==================================================

function ClipCommandsContent({
  clipId,
}: {
  clipId: string
}) {
  const projectId = useEditor(
    state => state.projectId,
  )

  const [commands, setCommands] =
    useState<Command[]>([])

  const [bindings, setBindings] =
    useState<Binding[]>([])

  const [runs, setRuns] =
    useState<Run[]>([])

  const [kind, setKind] =
    useState<CommandKind>(initialKind)

  const [name, setName] =
    useState(examples[initialKind].name)

  const [configuration, setConfiguration] =
    useState(
      showJson(examples[initialKind].config),
    )

  const [selectedCommandId, setSelectedCommandId] =
    useState<number | ''>('')

  const [trigger, setTrigger] =
    useState<Trigger>('manual')

  const [inputs, setInputs] =
    useState(
      showJson(examples[initialKind].inputs),
    )

  const [mapping, setMapping] =
    useState(
      showJson(examples[initialKind].mapping),
    )

  const [busy, setBusy] =
    useState(false)

  const [loading, setLoading] =
    useState(true)

  const [refreshing, setRefreshing] =
    useState(false)

  const [error, setError] =
    useState('')

  const [message, setMessage] =
    useState('')

  const actionLock = useRef(false)

  const refreshSequence = useRef(0)

  // ==================================================
  // API URLs
  // ==================================================

  const base = useMemo(
    () =>
      `/commands/bindings?project_id=${projectId}&clip_id=${encodeURIComponent(clipId)}`,

    [projectId, clipId],
  )

  const runsUrl = useMemo(
    () =>
      `/commands/runs?project_id=${projectId}&clip_id=${encodeURIComponent(clipId)}`,

    [projectId, clipId],
  )

  // ==================================================
  // Refresh
  // ==================================================

  const refresh = useCallback(
    async (withFeedback = false) => {
      if (!projectId || !clipId) {
        setLoading(false)
        return
      }

      const sequence =
        ++refreshSequence.current

      if (withFeedback) {
        setRefreshing(true)
        setMessage('')
      }

      try {
        const [
          nextCommands,
          nextBindings,
          nextRuns,
        ] = await Promise.all([
          api<Command[]>('/commands/library'),
          api<Binding[]>(base),
          api<Run[]>(runsUrl),
        ])

        // Ignore stale responses.

        if (
          sequence !== refreshSequence.current
        ) {
          return
        }

        setCommands(nextCommands)
        setBindings(nextBindings)
        setRuns(nextRuns)

        setError('')

        if (withFeedback) {
          setMessage('Commands refreshed')
        }
      } catch (exception) {
        if (
          sequence !== refreshSequence.current
        ) {
          return
        }

        setError(
          getErrorMessage(
            exception,
            'Could not load commands from FastAPI',
          ),
        )
      } finally {
        if (
          sequence === refreshSequence.current
        ) {
          setLoading(false)
          setRefreshing(false)
        }
      }
    },

    [
      projectId,
      clipId,
      base,
      runsUrl,
    ],
  )

  useEffect(() => {
    void refresh()

    return () => {
      refreshSequence.current += 1
    }
  }, [refresh])

  // ==================================================
  // Execution polling
  // ==================================================

  const isRunning = runs.some(
    run =>
      run.state === 'queued' ||
      run.state === 'running',
  )

  useEffect(() => {
    if (!isRunning || busy || refreshing) {
      return
    }

    let stopped = false
    let polling = false

    const poll = window.setInterval(
      async () => {
        if (stopped || polling) return

        polling = true

        try {
          await refresh()
        } finally {
          polling = false
        }
      },

      1500,
    )

    return () => {
      stopped = true
      window.clearInterval(poll)
    }
  }, [
    isRunning,
    busy,
    refreshing,
    refresh,
  ])

  // ==================================================
  // Derived data
  // ==================================================

  const commandsById = useMemo(
    () =>
      new Map(
        commands.map(command => [
          command.id,
          command,
        ]),
      ),

    [commands],
  )

  const selectedCommand =
    selectedCommandId !== ''
      ? commandsById.get(selectedCommandId)
      : undefined

  const latestRuns = useMemo(() => {
    const result = new Map<number, Run>()

    for (const run of runs) {
      const previous =
        result.get(run.binding_id)

      if (
        !previous ||
        run.id > previous.id
      ) {
        result.set(run.binding_id, run)
      }
    }

    return result
  }, [runs])

  const selectedCommandAttached =
    selectedCommandId !== '' &&
    bindings.some(
      binding =>
        binding.command_id === selectedCommandId,
    )

  // ==================================================
  // Select saved command
  // ==================================================

  function selectSavedCommand(
    id: number | '',
  ) {
    setSelectedCommandId(id)

    if (id === '') return

    const command = commandsById.get(id)

    if (!command) return

    const example = examples[command.kind]

    if (example) {
      setInputs(showJson(example.inputs))

      setMapping(showJson(example.mapping))
    }
  }

  // ==================================================
  // Select command kind
  // ==================================================

  function selectKind(next: CommandKind) {
    const example = examples[next]

    setKind(next)
    setName(example.name)
    setConfiguration(showJson(example.config))
  }

  // ==================================================
  // Async action
  // ==================================================

  async function action(
    job: () => Promise<void>,
  ) {
    if (actionLock.current) return

    actionLock.current = true

    // Invalidate requests started before mutation.

    refreshSequence.current += 1

    setBusy(true)
    setRefreshing(false)
    setError('')
    setMessage('')

    try {
      await job()
      await refresh()
    } catch (exception) {
      setError(
        getErrorMessage(
          exception,
          'Request failed',
        ),
      )
    } finally {
      actionLock.current = false
      setBusy(false)
    }
  }

  // ==================================================
  // Save reusable command
  // ==================================================

  function saveCommand() {
    return action(async () => {
      const commandName = name.trim()

      if (!commandName) {
        throw new Error(
          'Enter a command name',
        )
      }

      const created = await api<Command>(
        '/commands/library',
        {
          method: 'POST',

          body: JSON.stringify({
            name: commandName,
            kind,
            config: safeJson(configuration),
          }),
        },
      )

      setSelectedCommandId(created.id)

      setInputs(
        showJson(examples[kind].inputs),
      )

      setMapping(
        showJson(examples[kind].mapping),
      )

      setMessage(
        'Reusable command saved in MySQL',
      )
    })
  }

  // ==================================================
  // Attach command
  // ==================================================

  function addBinding() {
    return action(async () => {
      if (!projectId || !clipId) {
        throw new Error(
          'No project or clip selected',
        )
      }

      if (
        selectedCommandId === '' ||
        !selectedCommand
      ) {
        throw new Error(
          'Choose a saved command first',
        )
      }

      const outputMapping = safeJson(mapping)

      if (
        !Object.values(outputMapping).every(
          value => typeof value === 'string',
        )
      ) {
        throw new Error(
          'Output mapping values must be variable names',
        )
      }

      await api(
        '/commands/bindings',
        {
          method: 'POST',

          body: JSON.stringify({
            project_id: projectId,
            clip_id: clipId,
            command_id: selectedCommandId,
            trigger,
            enabled: true,
            inputs: safeJson(inputs),
            output_mapping: outputMapping,
          }),
        },
      )

      setMessage(
        'Command linked to the selected clip',
      )
    })
  }

  // ==================================================
  // Enable / Disable
  // ==================================================

  function updateBinding(
    id: number,
    enabled: boolean,
  ) {
    return action(async () => {
      await api(
        `/commands/bindings/${id}`,
        {
          method: 'PATCH',

          body: JSON.stringify({
            enabled,
          }),
        },
      )
    })
  }

  // ==================================================
  // Run
  // ==================================================

  function runBinding(binding: Binding) {
    if (!binding.enabled || isRunning) {
      return
    }

    return action(async () => {
      const run = await api<Run>(
        `/commands/bindings/${binding.id}/run`,
        {
          method: 'POST',
        },
      )

      setRuns(previous => [
        run,

        ...previous.filter(
          item => item.id !== run.id,
        ),
      ])

      setMessage(
        `Command submitted (#${run.id})`,
      )
    })
  }

  // ==================================================
  // Detach
  // ==================================================

  function removeBinding(id: number) {
    return action(async () => {
      await api(
        `/commands/bindings/${id}`,
        {
          method: 'DELETE',
        },
      )

      setMessage(
        'Command detached; global definition preserved',
      )
    })
  }

  // ==================================================
  // Delete global command
  // ==================================================

  function removeCommand(id: number) {
    if (
      bindings.some(
        binding => binding.command_id === id,
      )
    ) {
      setError('Detach this command first')
      return
    }

    if (
      !window.confirm(
        'Delete this saved command from your global library?',
      )
    ) {
      return
    }

    return action(async () => {
      await api(
        `/commands/library/${id}`,
        {
          method: 'DELETE',
        },
      )

      if (selectedCommandId === id) {
        setSelectedCommandId('')
      }

      setMessage('Saved command deleted')
    })
  }

  // ==================================================
  // Render
  // ==================================================

  return (
    <section
      data-clip-commands
      className="
        min-w-0
        text-xs
        text-gray-700
        dark:text-gray-200
      "
    >

      {/* ==========================================
          ATTACHED COMMANDS
      ========================================== */}

      <Group
        title={`Attached Commands (${bindings.length})`}
        subtitle="Reusable commands attached to this timeline element."
      >

        {/* Status bar */}

        <div
          className="
            flex h-7 min-w-0
            items-center gap-1.5

            rounded-md

            bg-gray-500/[0.055]
            dark:bg-white/[0.035]

            px-2
          "
        >

          <span
            className="
              min-w-0 flex-1 truncate
              text-[10px]
              text-gray-600
              dark:text-gray-400
            "
          >
            {commands.length} saved commands
          </span>

          {isRunning && (
            <span
              className="
                flex shrink-0 items-center gap-1
                text-[9px]
                text-violet-600
                dark:text-violet-300
              "
            >
              <span
                className="
                  h-1.5 w-1.5 rounded-full
                  bg-violet-500
                  animate-pulse
                "
              />

              Running
            </span>
          )}

          <button
            type="button"
            title="Refresh commands"
            aria-label="Refresh commands"
            disabled={
              busy ||
              refreshing ||
              loading
            }
            onClick={() => void refresh(true)}
            className={inspectorIconButton}
          >
            <RefreshCw
              size={13}
              className={
                refreshing
                  ? 'animate-spin'
                  : ''
              }
            />
          </button>

        </div>

        {/* Loading */}

        {loading && (
          <div
            role="status"
            className="
              flex items-center justify-center
              gap-2 py-4
              text-[11px] text-gray-400
            "
          >
            <LoaderCircle
              size={14}
              className="animate-spin"
            />

            Loading commands...
          </div>
        )}

        {/* Empty */}

        {!loading && !error &&
          bindings.length === 0 && (
            <div
              className="
                flex items-center gap-2
                px-1 py-3
                text-[10px]
                text-gray-400
              "
            >
              <Link2 size={15}/>

              No command attached yet.
            </div>
          )}

        {/* Attached command list */}

        <div className="min-w-0 space-y-1.5">

          {bindings.map(binding => (
            <AttachedCommand
              key={binding.id}
              binding={binding}
              definition={
                commandsById.get(binding.command_id)
              }
              latest={
                latestRuns.get(binding.id)
              }
              busy={busy}
              isRunning={isRunning}
              onEnabled={enabled => {
                void updateBinding(
                  binding.id,
                  enabled,
                )
              }}
              onRun={() => {
                void runBinding(binding)
              }}
              onRemove={() => {
                void removeBinding(binding.id)
              }}
            />
          ))}

        </div>

      </Group>

      {/* ==========================================
          ATTACH COMMAND
      ========================================== */}

      <Group
        title="Attach Command"
        subtitle="Link a reusable command to the selected clip."
      >

        {/* Command */}

        <label className={inlineField}>

          <span className="w-[58px] shrink-0">
            Command
          </span>

          <select
            aria-label="Saved commands"
            value={selectedCommandId}
            disabled={busy || loading}
            onChange={event => {
              selectSavedCommand(
                event.target.value
                  ? Number(event.target.value)
                  : '',
              )
            }}
            className={inputStyle}
          >
            <option value="">
              Choose command...
            </option>

            {commands.map(command => (
              <option
                key={command.id}
                value={command.id}
              >
                {command.name}
              </option>
            ))}
          </select>

        </label>

        {/* Trigger */}

        <label className={inlineField}>

          <span
            className="w-[58px] shrink-0"
            title="Automatic triggers require an authorized external event."
          >
            Trigger
          </span>

          <select
            aria-label="Trigger"
            value={trigger}
            disabled={busy}
            onChange={event =>
              setTrigger(
                event.target.value as Trigger,
              )
            }
            className={inputStyle}
          >
            {triggerOptions.map(option => (
              <option
                key={option.value}
                value={option.value}
              >
                {option.label}
              </option>
            ))}
          </select>

        </label>

        {/* Shared JSON editors */}

        <JsonEditor
          label="Input JSON"
          value={inputs}
          rows={3}
          disabled={busy}
          onChange={setInputs}
        />

        <JsonEditor
          label="Output Mapping"
          description="Result path → Global Variable name"
          value={mapping}
          rows={3}
          disabled={busy}
          onChange={setMapping}
        />

        {/* Attach button */}

        <button
          type="button"
          disabled={
            busy ||
            loading ||
            !selectedCommand ||
            !projectId
          }
          onClick={() => void addBinding()}
          className={primaryButton}
        >

          {busy
            ? <LoaderCircle size={13} className="animate-spin"/>
            : <Link2 size={14}/>
          }

          Link to clip

        </button>

      </Group>

      {/* ==========================================
          COMMAND BUILDER
      ========================================== */}

      <Group
        title="Command Builder"
        subtitle="Create reusable commands stored in MySQL."
        defaultOpen={false}
      >

        <label className={fieldStyle}>

          Command name

          <input
            aria-label="Command name"
            value={name}
            disabled={busy}
            placeholder="Command name"
            onChange={event =>
              setName(event.target.value)
            }
            className={inputStyle}
          />

        </label>

        <label className={inlineField}>

          <span className="w-[58px] shrink-0">
            Type
          </span>

          <select
            aria-label="Command type"
            value={kind}
            disabled={busy}
            onChange={event =>
              selectKind(
                event.target.value as CommandKind,
              )
            }
            className={inputStyle}
          >

            {(
              Object.keys(examples) as CommandKind[]
            ).map(commandKind => (
              <option
                key={commandKind}
                value={commandKind}
              >
                {examples[commandKind].label}
              </option>
            ))}

          </select>

        </label>

        <p className={mutedStyle}>
          {examples[kind].description}
        </p>

        <JsonEditor
          label="Configuration JSON"
          value={configuration}
          rows={4}
          disabled={busy}
          onChange={setConfiguration}
        />

        <button
          type="button"
          disabled={busy || !name.trim()}
          onClick={() => void saveCommand()}
          className={primaryButton}
        >
          <Plus size={14}/>

          Save Command
        </button>

        {/* Delete existing command */}

        {selectedCommand && (
          <button
            type="button"
            title={
              selectedCommandAttached
                ? 'Detach this command first'
                : `Delete ${selectedCommand.name}`
            }
            disabled={
              busy ||
              selectedCommandAttached
            }
            onClick={() =>
              void removeCommand(selectedCommand.id)
            }
            className={`
              ${secondaryButton}
              w-full
              !text-rose-600
              dark:!text-rose-400
            `}
          >
            <Trash2 size={13}/>

            Delete selected command
          </button>
        )}

      </Group>

      {/* ==========================================
          EXECUTION & SECURITY
      ========================================== */}

      <Group
        title="Execution & Security"
        defaultOpen={false}
      >

        <p className={mutedStyle}>
          Automatic triggers run only when an
          authorized caller dispatches an event.
        </p>

        <p className={mutedStyle}>
          Scrubbing Preview does not launch
          Selenium. Credentials remain server-side.
        </p>

      </Group>

      {/* ==========================================
          FEEDBACK
      ========================================== */}

      {(error || message) && (
        <div
          role={error ? 'alert' : 'status'}
          className={`
            mt-2 flex min-w-0
            items-start gap-1.5
            rounded-md
            px-2 py-1.5
            text-[10px] leading-4

            ${
              error
                ? `
                  bg-rose-500/[0.07]
                  text-rose-600
                  dark:text-rose-400
                `
                : `
                  bg-emerald-500/[0.07]
                  text-emerald-600
                  dark:text-emerald-400
                `
            }
          `}
        >

          {error
            ? <AlertCircle size={13} className="mt-0.5 shrink-0"/>
            : <CheckCircle2 size={13} className="mt-0.5 shrink-0"/>
          }

          <span
            className="
              min-w-0 flex-1
              break-words
            "
          >
            {error || message}
          </span>

          <button
            type="button"
            title="Dismiss message"
            aria-label="Dismiss message"
            onClick={() => {
              setError('')
              setMessage('')
            }}
            className="
              shrink-0 opacity-60
              hover:opacity-100
            "
          >
            <X size={12}/>
          </button>

        </div>
      )}

    </section>
  )
}