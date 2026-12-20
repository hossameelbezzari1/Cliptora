
import { useEffect, useState } from 'react'
import {
  Activity,
  AlertCircle,
  CheckCircle2,
  Clock3,
  LoaderCircle,
} from 'lucide-react'

type RunLike = {
  id?: number
  state?: string
  current_node?: string | null
  results?: Record<string, unknown> | null
  error?: string | null
} | null

type Props = {
  run?: RunLike
  nodeId: string
  label?: string
  variant?: 'compact' | 'detailed'
  showCompleted?: boolean
  className?: string
}

type Metric = {
  label: string
  value: string
}

function asNumber(value: unknown): number | null {
  return typeof value === 'number' && Number.isFinite(value)
    ? value
    : null
}

function asRecord(value: unknown): Record<string, unknown> {
  return value !== null &&
    typeof value === 'object' &&
    !Array.isArray(value)
    ? value as Record<string, unknown>
    : {}
}

function formatTime(seconds: number): string {
  const value = Math.max(0, Math.floor(seconds))
  const hours = Math.floor(value / 3600)
  const minutes = Math.floor((value % 3600) / 60)
  const remainder = value % 60

  return hours
    ? `${hours}:${String(minutes).padStart(2, '0')}:${String(remainder).padStart(2, '0')}`
    : `${String(minutes).padStart(2, '0')}:${String(remainder).padStart(2, '0')}`
}

function clockFrom(value: unknown): number | null {
  if (typeof value !== 'string' || !value.trim()) return null
  const timestamp = Date.parse(value)
  return Number.isFinite(timestamp) ? timestamp : null
}

function formatNumber(value: number): string {
  return value.toLocaleString(undefined, {
    maximumFractionDigits: 0,
  })
}

function formatTokenSpeed(speed: number): string {
  if (speed === 0) return '0.0 tok/s'
  if (speed < 0.1) return `${speed.toFixed(2)} tok/s`
  if (speed < 10) return `${speed.toFixed(1)} tok/s`
  return `${speed.toFixed(0)} tok/s`
}

function generatedTokens(
  node: Record<string, unknown>,
  message: string,
): number | null {
  const direct =
    asNumber(node.generated_tokens) ??
    asNumber(node.completion_tokens)

  if (direct !== null) return direct

  const match = message.match(
    /(?:^|\|)\s*([\d,]+)\s+tokens?\b/i,
  )

  if (!match) return null

  const value = Number(match[1].replace(/,/g, ''))
  return Number.isFinite(value) ? value : null
}

function currentChunk(
  node: Record<string, unknown>,
  message: string,
): number | null {
  const direct = asNumber(node.current_chunk)
  if (direct !== null) return direct

  const match = message.match(/\bchunk\s+(\d+)\s*\/\s*\d+/i)
  return match ? Number(match[1]) : null
}

function isQwen(
  node: Record<string, unknown>,
  nodeId: string,
  label: string,
): boolean {
  const type = String(node.type ?? '').toLowerCase()

  return (
    type === 'ai.qwen_local' ||
    type.startsWith('ai.qwen_') ||
    (!type && (
      /\bqwen\b/i.test(label) ||
      /\bqwen\b/i.test(nodeId)
    ))
  )
}

export function NodeProgress({
  run,
  nodeId,
  label = 'Node execution',
  variant = 'detailed',
  showCompleted = false,
  className = '',
}: Props) {
  const [now, setNow] = useState(() => Date.now())
  const node = asRecord(run?.results?.[nodeId])

  const state = String(node.state ?? '')
  const isCurrent = run?.current_node === nodeId

  const failed =
    state === 'failed' ||
    (run?.state === 'failed' &&
      isCurrent &&
      state !== 'completed')

  const running =
    !failed &&
    (state === 'running' ||
      (run?.state === 'running' &&
        isCurrent &&
        !['completed', 'skipped', 'cancelled'].includes(state)))

  const queued =
    !running &&
    !failed &&
    run?.state === 'queued' &&
    !state

  const completed =
    state === 'completed' &&
    showCompleted

  const visible = Boolean(
    running || queued || failed || completed,
  )

  useEffect(() => {
    if (!running) return

    const timer = window.setInterval(
      () => setNow(Date.now()),
      1000,
    )

    return () => window.clearInterval(timer)
  }, [running])

  if (!visible) return null

  const qwen = isQwen(node, nodeId, label)

  const processedSeconds = asNumber(node.processed_seconds)
  const totalSeconds = asNumber(node.total_seconds)
  const processed = asNumber(node.processed)
  const total = asNumber(node.total)
  const words = asNumber(node.words_processed)
  const segments = asNumber(node.segments_processed)
  const frames = asNumber(node.frames_processed)
  const requests = asNumber(node.requests_processed)

  const derivedProgress =
    totalSeconds !== null &&
    totalSeconds > 0 &&
    processedSeconds !== null
      ? processedSeconds / totalSeconds * 100
      : total !== null &&
        total > 0 &&
        processed !== null
        ? processed / total * 100
        : null

  const reportedProgress = asNumber(node.progress)

  const value = completed
    ? 100
    : reportedProgress ?? derivedProgress

  const progressValue = value === null
    ? null
    : Math.max(0, Math.min(100, value))

  const percent = progressValue === null
    ? null
    : Math.round(progressValue)

  const rawStage = String(
    node.stage || (queued ? 'queued' : 'processing'),
  )

  const stage = rawStage
    .replace(/[_-]/g, ' ')
    .replace(/\b\w/g, letter => letter.toUpperCase())

  const message =
    typeof node.message === 'string'
      ? node.message
      : ''

  const error =
    typeof node.error === 'string'
      ? node.error
      : run?.error ?? ''

  const started = clockFrom(node.started_at)
  const finished = clockFrom(node.finished_at)

  const elapsed = started === null
    ? asNumber(node.elapsed_seconds)
    : Math.max(
        0,
        ((running ? now : finished ?? now) - started) / 1000,
      )

  const etaSeconds = asNumber(node.eta_seconds) ?? (
    elapsed !== null &&
    progressValue !== null &&
    progressValue > 0 &&
    progressValue < 100
      ? elapsed * (100 - progressValue) / progressValue
      : null
  )

  const speed = asNumber(node.speed)
  const unit = typeof node.unit === 'string'
    ? node.unit
    : 'items'

  const tokens = qwen
    ? generatedTokens(node, message)
    : null

  const chunk = qwen
    ? currentChunk(node, message)
    : null

  const highlights =
    asNumber(node.highlights_found) ??
    asNumber(node.highlights_count)

  const StatusIcon = failed
    ? AlertCircle
    : completed
      ? CheckCircle2
      : queued
        ? Clock3
        : LoaderCircle

  const colorClass = failed
    ? 'text-red-600 dark:text-red-300'
    : completed
      ? 'text-emerald-600 dark:text-emerald-300'
      : 'text-[#7c3aed] dark:text-[#c8acf7]'

  if (variant === 'compact') {
    return (
      <div
        className={`nodrag nopan w-full min-w-0 text-left ${className}`}
        role="status"
        aria-label={`${label} progress`}
      >
        <div className="flex items-center justify-between gap-1 text-[10px] leading-4">
          <span className="inline-flex min-w-0 items-center gap-1 truncate text-[#777] dark:text-[#b8bec7]">
            <StatusIcon
              size={12}
              className={`${colorClass} shrink-0 ${running ? 'animate-spin' : ''}`}
            />
            <span className="truncate">
              {failed ? 'Failed' : completed ? 'Completed' : stage}
            </span>
          </span>

          <strong className="shrink-0 tabular-nums text-[#444] dark:text-[#b8bec7]">
            {percent === null ? '—' : `${percent}%`}
          </strong>
        </div>

        <div
          className="mt-1 h-[4px] overflow-hidden rounded-full bg-[#e7e7eb] dark:bg-[#1f2937]"
          role="progressbar"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={percent ?? undefined}
        >
          {percent !== null ? (
            <div
              className={`h-full rounded-full transition-[width] duration-500 ${
                failed
                  ? 'bg-red-500'
                  : completed
                    ? 'bg-emerald-500'
                    : 'bg-[#8b5cf6]'
              }`}
              style={{ width: `${percent}%` }}
            />
          ) : (
            <div className="h-full w-1/3 animate-pulse rounded-full bg-[#a78bfa]" />
          )}
        </div>

        {(elapsed !== null ||
          (!failed && etaSeconds !== null) ||
          speed !== null ||
          (qwen && tokens !== null)) && (
          <div className="mt-1 flex flex-wrap items-center gap-x-2 text-[10px] tabular-nums text-[#888] dark:text-[#b8bec7]">
            {elapsed !== null && (
              <span>{formatTime(elapsed)} elapsed</span>
            )}

            {!failed && etaSeconds !== null && (
              <span>{formatTime(etaSeconds)} ETA</span>
            )}

            {qwen && tokens !== null && (
              <span>{formatNumber(tokens)} tokens</span>
            )}

            {speed !== null && (
              <span>
                {qwen
                  ? formatTokenSpeed(speed)
                  : `${speed.toFixed(2)}× realtime`}
              </span>
            )}
          </div>
        )}
      </div>
    )
  }

  const metrics: Metric[] = []

  if (qwen) {
    metrics.push({
      label: 'Chunks Processed',
      value:
        processed !== null && total !== null && total > 0
          ? `${formatNumber(processed)} / ${formatNumber(total)}`
          : '—',
    })

    metrics.push({
      label: 'Current Chunk',
      value:
        chunk !== null
          ? total !== null && total > 0
            ? `${formatNumber(chunk)} / ${formatNumber(total)}`
            : formatNumber(chunk)
          : '—',
    })

    metrics.push({
      label: 'Generated Tokens',
      value:
        tokens !== null
          ? formatNumber(tokens)
          : '—',
    })

    metrics.push({
      label: 'Generation Speed',
      value:
        speed !== null
          ? formatTokenSpeed(speed)
          : '—',
    })

    metrics.push({
      label: 'Real Elapsed Time',
      value:
        elapsed !== null
          ? formatTime(elapsed)
          : '—',
    })

    metrics.push({
      label: 'Estimated Remaining',
      value:
        !failed && etaSeconds !== null
          ? formatTime(etaSeconds)
          : '—',
    })

    metrics.push({
      label: 'Highlights Found',
      value:
        highlights !== null
          ? formatNumber(highlights)
          : '—',
    })

    metrics.push({
      label: 'Execution Stage',
      value: failed
        ? 'Failed'
        : completed
          ? 'Completed'
          : stage,
    })

    const promptTokens = asNumber(node.prompt_tokens)
    const totalTokens = asNumber(node.total_tokens)

    if (promptTokens !== null) {
      metrics.push({
        label: 'Prompt Tokens',
        value: formatNumber(promptTokens),
      })
    }

    if (totalTokens !== null) {
      metrics.push({
        label: 'Total Tokens',
        value: formatNumber(totalTokens),
      })
    }
  } else {
    // Original metrics preserved for other nodes.

    if (
      processedSeconds !== null &&
      totalSeconds !== null &&
      totalSeconds > 0
    ) {
      metrics.push({
        label: 'Audio processed',
        value: `${formatTime(processedSeconds)} / ${formatTime(totalSeconds)}`,
      })
    }

    if (
      processed !== null &&
      total !== null &&
      total > 0
    ) {
      metrics.push({
        label: `${unit} processed`,
        value: `${processed.toLocaleString()} / ${total.toLocaleString()}`,
      })
    }

    if (words !== null) {
      metrics.push({
        label: 'Words recognized',
        value: words.toLocaleString(),
      })
    }

    if (segments !== null) {
      metrics.push({
        label: 'Segments',
        value: segments.toLocaleString(),
      })
    }

    if (frames !== null) {
      metrics.push({
        label: 'Frames',
        value: frames.toLocaleString(),
      })
    }

    if (requests !== null) {
      metrics.push({
        label: 'Requests',
        value: requests.toLocaleString(),
      })
    }

    if (elapsed !== null) {
      metrics.push({
        label: 'Real elapsed time',
        value: formatTime(elapsed),
      })
    }

    if (!failed && etaSeconds !== null) {
      metrics.push({
        label: 'Estimated remaining',
        value: formatTime(etaSeconds),
      })
    }

    if (speed !== null) {
      metrics.push({
        label: 'Encoding speed',
        value: `${speed.toFixed(2)}× realtime`,
      })
    }
  }

  return (
    <section
      className={`rounded-xl border border-[#e7e7eb] bg-white p-4 text-[#292929] dark:border-[#374151] dark:bg-cl-dark-panel dark:text-[#f3f4f6] ${className}`}
      role="status"
      aria-live="polite"
      aria-label={`${label} progress`}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 items-center gap-2">
          <StatusIcon
            size={18}
            className={`shrink-0 ${colorClass} ${running ? 'animate-spin' : ''}`}
          />

          <div className="min-w-0">
            <p className="truncate text-[13px] font-semibold">
              {label}
            </p>

            <p className="mt-0.5 text-[11px] text-[#777] dark:text-[#b8bec7]">
              {failed
                ? 'Execution failed'
                : completed
                  ? 'Completed'
                  : stage}
            </p>
          </div>
        </div>

        <span
          className={`shrink-0 text-[20px] font-semibold tabular-nums ${
            failed
              ? 'text-red-600 dark:text-red-300'
              : 'text-[#292929] dark:text-[#f3f4f6]'
          }`}
        >
          {failed
            ? 'Failed'
            : percent === null
              ? '—'
              : `${percent}%`}
        </span>
      </div>

      <div
        className="mt-3 h-[7px] overflow-hidden rounded-full bg-[#ececf0] dark:bg-[#1f2937]"
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={percent ?? undefined}
        aria-valuetext={
          percent === null ? stage : `${percent}%`
        }
      >
        {percent !== null ? (
          <div
            className={`h-full rounded-full transition-[width] duration-500 ${
              failed
                ? 'bg-red-500'
                : completed
                  ? 'bg-emerald-500'
                  : 'bg-[#8b5cf6]'
            }`}
            style={{ width: `${percent}%` }}
          />
        ) : (
          <div className="h-full w-1/3 animate-pulse rounded-full bg-[#a78bfa]" />
        )}
      </div>

      {metrics.length > 0 && (
        <div className="mt-3 grid grid-cols-2 gap-x-3 gap-y-2">
          {metrics.map(item => (
            <div key={item.label} className="min-w-0">
              <p className="truncate text-[10px] text-[#888] dark:text-[#b8bec7]">
                {item.label}
              </p>

              <p className="mt-0.5 break-words text-[12px] font-medium tabular-nums text-[#444] dark:text-[#b8bec7]">
                {item.value}
              </p>
            </div>
          ))}
        </div>
      )}

      {/* Qwen information is displayed as metrics.
          Keep normal activity messages for other nodes. */}
      {message && !failed && !qwen && (
        <p className="mt-3 flex items-start gap-1.5 text-[11px] leading-5 text-[#777] dark:text-[#b8bec7]">
          <Activity
            size={13}
            className="mt-0.5 shrink-0"
          />
          {message}
        </p>
      )}

      {failed && error && (
        <p className="mt-3 break-words text-[11px] leading-5 text-red-700 dark:text-red-300">
          {error}
        </p>
      )}

      {queued && (
        <p className="mt-2 text-[11px] text-[#777] dark:text-[#b8bec7]">
          Waiting for execution to start...
        </p>
      )}
    </section>
  )
}

export default NodeProgress
