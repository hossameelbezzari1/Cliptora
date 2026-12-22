
import { useEffect, useMemo, useState } from 'react'
import {
  AlertCircle,
  AudioLines,
  CheckCircle2,
  Download,
  RefreshCw,
} from 'lucide-react'
import { api } from '../../../lib/api'

export type WorkflowAudioItem = {
  id: string
  name: string
  filename: string
  category: 'voiceover' | 'extracted'
  format: string
  size_bytes: number
  group_id: string | null
  node_id: string | null
  url?: string
  duration?: number
  text?: string
  status?: string
  mime_type?: string
}

type Filter = 'all' | 'voiceover' | 'extracted'

type Props = {
  projectId?: number
  runId?: number | null
  result?: unknown
  defaultFilter?: Filter
  compact?: boolean
  showFilters?: boolean
}

type ObjectValue = Record<string, unknown>

function asObject(value: unknown): ObjectValue {
  return value !== null &&
    typeof value === 'object' &&
    !Array.isArray(value)
    ? value as ObjectValue
    : {}
}

function asString(value: unknown): string {
  return typeof value === 'string' ? value : ''
}

function asNumber(value: unknown): number {
  const number = Number(value)
  return Number.isFinite(number) && number >= 0
    ? number
    : 0
}

function audioUrl(value: unknown): string {
  const url = asString(value).trim()

  if (url.startsWith('/api/')) return url

  if (/^https?:\/\//i.test(url)) {
    try {
      const parsed = new URL(url)
      return parsed.href
    } catch {
      return ''
    }
  }

  return ''
}

function durationLabel(value: number): string {
  const seconds = asNumber(value)
  const minutes = Math.floor(seconds / 60)
  const remainder = Math.floor(seconds % 60)

  return `${String(minutes).padStart(2, '0')}:${String(remainder).padStart(2, '0')}`
}

function collectAudio(value: unknown): WorkflowAudioItem[] {
  const collected: unknown[] = []
  const visited = new Set<object>()

  function walk(input: unknown, depth = 0) {
    if (!input || typeof input !== 'object' || depth > 6) {
      return
    }

    if (visited.has(input)) return
    visited.add(input)

    if (Array.isArray(input)) {
      for (const entry of input) walk(entry, depth + 1)
      return
    }

    const object = asObject(input)

    for (const key of ['voiceovers', 'audio_files']) {
      const list = object[key]

      if (Array.isArray(list)) {
        collected.push(...list)
      }
    }

    const manifest = asObject(object.clip_manifest)

    if (Array.isArray(manifest.groups)) {
      for (const group of manifest.groups) {
        const record = asObject(group)
        const voice = asObject(record.voiceover)

        if (audioUrl(voice.url)) {
          collected.push({
            ...voice,
            group_id: record.group_id ?? voice.group_id,
            text: voice.text ?? record.narration_text,
          })
        }
      }
    }

    for (const key of [
      'json',
      'data',
      'result',
      'output',
      'value',
      'payload',
    ]) {
      if (object[key] && typeof object[key] === 'object') {
        walk(object[key], depth + 1)
      }
    }

    // Support Universal Items containing audio results.
    if (Array.isArray(object.items)) {
      walk(object.items, depth + 1)
    }
  }

  walk(value)

  const unique = new Map<string, WorkflowAudioItem>()

  for (const raw of collected) {
    const item = asObject(raw)
    const url = audioUrl(item.url)

    if (!url) continue

    const groupId = asString(item.group_id)
    const filename = asString(item.filename) || 'audio.mp3'
    const key = groupId
      ? `group:${groupId}`
      : `url:${url}`

    const parsed: WorkflowAudioItem = {
      id: asString(item.id) || key,
      name: groupId || filename,
      filename,
      category: 'voiceover',
      format: asString(item.format) || 'mp3',
      size_bytes: asNumber(item.size_bytes),
      group_id: groupId || null,
      node_id: asString(item.node_id) || null,
      url,
      duration: asNumber(item.duration),
      text: asString(item.text),
      status: asString(item.status),
      mime_type: asString(item.mime_type) || 'audio/mpeg',
    }

    const previous = unique.get(key)

    if (!previous) {
      unique.set(key, parsed)
    } else {
      unique.set(key, {
        ...previous,
        text: previous.text || parsed.text,
        duration: previous.duration || parsed.duration,
        status: previous.status || parsed.status,
      })
    }
  }

  return Array.from(unique.values())
}

export function WorkflowAudioPreview({
  projectId,
  runId,
  result,
  defaultFilter = 'all',
  compact = false,
  showFilters = true,
}: Props) {
  const [apiItems, setApiItems] = useState<WorkflowAudioItem[]>([])
  const [filter, setFilter] = useState<Filter>(defaultFilter)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [refreshKey, setRefreshKey] = useState(0)

  const outputItems = useMemo(
    () => collectAudio(result),
    [result],
  )

  const hasResult = result !== undefined && result !== null

  useEffect(() => {
    setFilter(defaultFilter)
  }, [defaultFilter, runId])

  useEffect(() => {
    setError('')
    setApiItems([])

    if (
      typeof projectId !== 'number' ||
      typeof runId !== 'number'
    ) {
      setLoading(false)
      return
    }

    let active = true

    async function load() {
      setLoading(true)

      try {
        const response = await api<WorkflowAudioItem[]>(
          `/workflows/${projectId}/runs/${runId}/audios`,
        )

        if (!active) return

        const next = Array.isArray(response)
          ? response.map(item => ({
              ...item,
              url: audioUrl(item.url) ||
                `/api/v1/workflows/${projectId}/runs/${runId}/audios/${encodeURIComponent(item.id)}`,
            }))
          : []

        setApiItems(next)
      } catch (exception) {
        if (active) {
          setError(
            exception instanceof Error
              ? exception.message
              : 'Unable to load audio files',
          )
        }
      } finally {
        if (active) setLoading(false)
      }
    }

    void load()

    return () => {
      active = false
    }
  }, [
    projectId,
    runId,
    refreshKey,
  ])

  const items = useMemo(() => {
    if (!outputItems.length) return apiItems
    if (!apiItems.length) return outputItems

    const inventoryByFilename = new Map(
      apiItems.map(item => [item.filename.toLowerCase(), item]),
    )

    return outputItems.map(item => {
      const inventory = inventoryByFilename.get(
        item.filename.toLowerCase(),
      )

      if (!inventory) return item

      return {
        ...item,
        id: inventory.id,
        url: inventory.url,
        size_bytes: inventory.size_bytes,
        format: inventory.format,
        mime_type: inventory.mime_type,
        node_id: inventory.node_id || item.node_id,
      }
    })
  }, [apiItems, outputItems])

  const visible = useMemo(
    () => items.filter(
      item => filter === 'all' || item.category === filter,
    ),
    [items, filter],
  )

  return (
    <section
      aria-label="Workflow audio previews"
      className="flex h-full min-h-0 min-w-0 flex-col bg-white text-[#262626] dark:bg-[#20232b] dark:text-[#f3f4f6]"
    >
      <div className="flex shrink-0 items-center gap-2 border-b border-[#ededed] px-3 py-2 dark:border-[#374151]">
        <AudioLines
          size={16}
          className="text-violet-600"
        />

        <strong className="min-w-0 flex-1 truncate text-[12px]">
          Audio Previews
        </strong>

        <span className="rounded-full bg-violet-50 px-2 py-0.5 text-[10px] font-semibold text-violet-700 dark:bg-violet-950/40 dark:text-violet-300">
          {visible.length}
        </span>

        {typeof runId === 'number' && (
          <button
            type="button"
            title="Refresh audio"
            aria-label="Refresh audio"
            onClick={() => setRefreshKey(key => key + 1)}
            className="ml-auto grid size-7 place-items-center rounded-md hover:bg-gray-100 dark:hover:bg-gray-800"
          >
            <RefreshCw
              size={14}
              className={loading ? 'animate-spin' : ''}
            />
          </button>
        )}
      </div>

      {showFilters && (
        <div className="flex shrink-0 gap-1 border-b border-[#ededed] px-3 py-2 dark:border-[#374151]">
          {([
            ['all', 'All'],
            ['voiceover', 'Voiceovers'],
            ['extracted', 'Extracted'],
          ] as const).map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => setFilter(key)}
              className={`rounded-full px-2 py-1 text-[11px] ${
                filter === key
                  ? 'bg-violet-100 font-semibold text-violet-800 dark:bg-violet-900/40 dark:text-violet-200'
                  : 'text-gray-500 hover:bg-gray-100 dark:hover:bg-gray-800'
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      )}

      {visible.length > 0 && (
        <div className="flex shrink-0 items-center gap-1.5 px-3 py-2 text-[11px] text-emerald-700 dark:text-emerald-400">
          <CheckCircle2 size={14} />
          {visible.length} playable audio files
        </div>
      )}

      {error && (
        <p
          role="alert"
          className="mx-3 my-2 flex items-center gap-2 rounded-lg bg-red-50 p-2 text-[11px] text-red-700 dark:bg-red-950/30 dark:text-red-300"
        >
          <AlertCircle size={14} />
          {error}
        </p>
      )}

      <div
        className={`min-h-0 flex-1 overflow-y-auto px-3 py-2 [scrollbar-width:thin] ${
          compact ? 'space-y-2' : 'space-y-3'
        }`}
      >
        {!visible.length && !error && (
          <p className="py-4 text-center text-[12px] text-gray-500">
            {loading
              ? 'Loading audio previews...'
              : hasResult
                ? 'No audio URLs found in this node output.'
                : 'No audio files available.'}
          </p>
        )}

        {visible.map((item, index) => {
          const url = item.url || ''

          return (
            <article
              key={`${item.id}-${index}`}
              className="min-w-0 rounded-xl border border-gray-200 bg-white p-3 dark:border-gray-700 dark:bg-[#292d37]"
            >
              <div className="flex min-w-0 items-center gap-2">
                <span className="grid size-8 shrink-0 place-items-center rounded-lg bg-violet-50 text-violet-600 dark:bg-violet-950/40 dark:text-violet-300">
                  <AudioLines size={17} />
                </span>

                <div className="min-w-0 flex-1">
                  <p className="truncate text-[12px] font-semibold">
                    {item.group_id || item.name}
                  </p>
                  <p className="truncate text-[10px] text-gray-500 dark:text-gray-400">
                    {item.filename}
                  </p>
                </div>

                {item.duration !== undefined && (
                  <span className="shrink-0 text-[10px] tabular-nums text-gray-500">
                    {durationLabel(item.duration)}
                  </span>
                )}

                {url && (
                  <a
                    href={`${url}${url.includes('?') ? '&' : '?'}download=true`}
                    download={item.filename}
                    title={`Download ${item.filename}`}
                    aria-label={`Download ${item.filename}`}
                    className="grid size-8 shrink-0 place-items-center rounded-md text-gray-500 hover:bg-gray-100 hover:text-violet-700 dark:hover:bg-gray-700"
                  >
                    <Download size={16} />
                  </a>
                )}
              </div>

              {url && (
                <audio
                  key={url}
                  data-cliptora-run-audio
                  controls
                  preload="none"
                  src={url}
                  aria-label={`Play ${item.filename}`}
                  className={`mt-3 block w-full ${
                    compact ? 'h-9' : 'h-10'
                  }`}
                  onPlay={event => {
                    document
                      .querySelectorAll<HTMLAudioElement>(
                        'audio[data-cliptora-run-audio]',
                      )
                      .forEach(player => {
                        if (player !== event.currentTarget) {
                          player.pause()
                        }
                      })
                  }}
                />
              )}

              {item.text && (
                <p
                  dir="rtl"
                  lang="ar"
                  className="mt-2 rounded-lg bg-gray-50 px-3 py-2 text-right text-[12px] leading-6 dark:bg-[#222630]"
                >
                  {item.text}
                </p>
              )}
            </article>
          )
        })}
      </div>
    </section>
  )
}
