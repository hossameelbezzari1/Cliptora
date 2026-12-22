import { useContext, useId } from 'react'
import {
  Check,
  Clock3,
  LoaderCircle,
  LockKeyhole,
  Plus,
  Zap,
} from 'lucide-react'

import {
  Handle,
  Position,
  type NodeProps,
} from '@xyflow/react'

import type { StudioFlowNode } from '../canvas/WorkflowNodeCard'
import { WorkflowQuickAddContext } from '../canvas/WorkflowNodeContexts'
import type { WorkflowNodeUI } from '../nodeTypes'

function statusIcon(status: StudioFlowNode['data']['status']) {
  if (status === 'done') {
    return <Check size={13} strokeWidth={3} />
  }

  if (status === 'running') {
    return (
      <LoaderCircle
        size={13}
        strokeWidth={2.5}
        className="animate-spin"
      />
    )
  }

  if (status === 'failed') {
    return (
      <span className="text-[15px] font-bold leading-none">
        ×
      </span>
    )
  }

  return <Clock3 size={12} strokeWidth={2.4} />
}

function fieldCount(data: StudioFlowNode['data']) {
  const settings = data.settings as
    | Record<string, unknown>
    | undefined

  return Array.isArray(settings?.fields)
    ? settings.fields.length
    : 3
}

function executionLabel(data: StudioFlowNode['data']) {
  const settings = data.settings as
    | Record<string, unknown>
    | undefined

  const mode = settings?.execution_mode

  if (typeof mode === 'string' && mode.trim()) {
    return mode
      .trim()
      .replace(/_/g, ' ')
      .replace(/\b\w/g, value => value.toUpperCase())
  }

  return 'On submission'
}

function statusLabel(status: StudioFlowNode['data']['status']) {
  switch (status) {
    case 'done':
      return 'Completed'

    case 'running':
      return 'Running'

    case 'waiting':
      return 'Waiting for submission'

    case 'failed':
      return 'Failed'

    default:
      return 'Ready'
  }
}

function statusColor(status: StudioFlowNode['data']['status']) {
  switch (status) {
    case 'done':
      return 'border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-400'

    case 'running':
      return 'border-violet-200 bg-violet-50 text-violet-700 dark:border-violet-800 dark:bg-violet-950/40 dark:text-violet-400'

    case 'failed':
      return 'border-red-200 bg-red-50 text-red-700 dark:border-red-800 dark:bg-red-950/40 dark:text-red-400'

    case 'waiting':
      return 'border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-400'

    default:
      return 'border-neutral-200 bg-neutral-50 text-neutral-600 dark:border-neutral-700 dark:bg-neutral-800 dark:text-neutral-300'
  }
}

function FormPaper({
  data,
  selected,
}: Pick<NodeProps<StudioFlowNode>, 'data' | 'selected'>) {

  // Unique SVG IDs for every node.
  const id = `form-${useId().replace(/[^a-zA-Z0-9_-]/g, '')}`

  const outline = selected
    ? '#8b5cf6'
    : data.status === 'done'
      ? '#10b981'
      : data.status === 'failed'
        ? '#ef4444'
        : data.status === 'running'
          ? '#8b5cf6'
          : data.status === 'waiting'
            ? '#f59e0b'
            : '#b6bfca'

  return (
    <div
      className={[
        'pointer-events-none relative',
        'flex h-[144px] w-[204px]',
        'items-center justify-center',
        'transition-transform duration-200',
        'group-hover/form:-translate-y-1',
      ].join(' ')}
    >
      <svg
        viewBox="0 0 204 144"
        className="h-full w-full overflow-visible"
        fill="none"
        aria-hidden="true"
      >
        <defs>
          {/* Back document */}

          <linearGradient
            id={`${id}-back`}
            x1="0"
            y1="0"
            x2="1"
            y2="1"
          >
            <stop offset="0%" stopColor="#dbeafe" />
            <stop offset="55%" stopColor="#a9ccf2" />
            <stop offset="100%" stopColor="#79a8da" />
          </linearGradient>

          {/* Front document */}

          <linearGradient
            id={`${id}-paper`}
            x1="0"
            y1="0"
            x2="1"
            y2="1"
          >
            <stop offset="0%" stopColor="#ffffff" />
            <stop offset="65%" stopColor="#f8fafc" />
            <stop offset="100%" stopColor="#e4e8ed" />
          </linearGradient>

          {/* Paper fold */}

          <linearGradient
            id={`${id}-fold`}
            x1="0"
            y1="0"
            x2="1"
            y2="1"
          >
            <stop offset="0%" stopColor="#ffffff" />
            <stop offset="100%" stopColor="#bfc8d3" />
          </linearGradient>

          {/* Input fields */}

          <linearGradient
            id={`${id}-input`}
            x1="0"
            y1="0"
            x2="0"
            y2="1"
          >
            <stop offset="0%" stopColor="#dbeafe" />
            <stop offset="100%" stopColor="#bdd6ef" />
          </linearGradient>

          {/* Submit button */}

          <linearGradient
            id={`${id}-button`}
            x1="0"
            y1="0"
            x2="0"
            y2="1"
          >
            {data.status === 'done' ? (
              <>
                <stop offset="0%" stopColor="#34d399" />
                <stop offset="100%" stopColor="#059669" />
              </>
            ) : (
              <>
                <stop offset="0%" stopColor="#ffb547" />
                <stop offset="55%" stopColor="#fb923c" />
                <stop offset="100%" stopColor="#ea760c" />
              </>
            )}
          </linearGradient>

          {/* Subtle icon shadows */}

          <filter
            id={`${id}-shadow`}
            x="-25%"
            y="-25%"
            width="150%"
            height="165%"
          >
            <feDropShadow
              dx="0"
              dy="3"
              stdDeviation="3"
              floodColor="#334155"
              floodOpacity="0.18"
            />
          </filter>

          <filter
            id={`${id}-button-shadow`}
            x="-20%"
            y="-30%"
            width="140%"
            height="170%"
          >
            <feDropShadow
              dx="0"
              dy="2"
              stdDeviation="1.2"
              floodColor="#64748b"
              floodOpacity="0.2"
            />
          </filter>
        </defs>

        {/* ======================================
            BACK FORM SHEET
        ====================================== */}

        <g transform="rotate(-11 74 70)">
          <rect
            x="29"
            y="12"
            width="105"
            height="120"
            rx="13"
            fill={`url(#${id}-back)`}
            stroke="#91b7df"
            strokeWidth="1.2"
            filter={`url(#${id}-shadow)`}
          />

          <rect
            x="31.5"
            y="14.5"
            width="100"
            height="115"
            rx="11"
            stroke="#eaf4ff"
            strokeOpacity="0.6"
          />

          <rect
            x="43"
            y="35"
            width="72"
            height="8"
            rx="4"
            fill="#7ba6d1"
            fillOpacity="0.75"
          />

          <rect
            x="43"
            y="51"
            width="56"
            height="8"
            rx="4"
            fill="#7ba6d1"
            fillOpacity="0.75"
          />

          <rect
            x="43"
            y="67"
            width="65"
            height="8"
            rx="4"
            fill="#7ba6d1"
            fillOpacity="0.75"
          />
        </g>

        {/* ======================================
            FRONT FORM SHEET
        ====================================== */}

        <g transform="rotate(4 122 79)">

          {/* Main document silhouette */}

          <path
            d="
              M79 13
              H147
              L175 40
              V122
              Q175 135 162 135
              H79
              Q66 135 66 122
              V26
              Q66 13 79 13
              Z
            "
            fill={`url(#${id}-paper)`}
            stroke={outline}
            strokeWidth={selected || data.status === 'done' ? 2.2 : 1.3}
            filter={`url(#${id}-shadow)`}
          />

          {/* Inner paper highlight */}

          <path
            d="
              M79 16
              H145
              L172 42
              V122
              Q172 132 162 132
              H79
              Q69 132 69 122
              V27
              Q69 16 79 16
            "
            stroke="#ffffff"
            strokeOpacity="0.85"
            strokeWidth="1"
          />

          {/* Folded corner */}

          <path
            d="
              M147 13
              V30
              Q147 40 157 40
              H175
              Z
            "
            fill={`url(#${id}-fold)`}
            stroke="#c6ced8"
            strokeWidth="0.8"
            strokeLinejoin="round"
          />

          {/* Fold highlight */}

          <path
            d="M149 17V30Q149 37 157 37H170"
            stroke="#ffffff"
            strokeOpacity="0.8"
            strokeLinecap="round"
          />

          {/* ======================================
              FORM INPUT 01
          ====================================== */}

          <rect
            x="80"
            y="49"
            width="81"
            height="17"
            rx="5"
            fill={`url(#${id}-input)`}
            stroke="#7496bd"
            strokeWidth="1.8"
          />

          <rect
            x="86"
            y="54"
            width="46"
            height="5"
            rx="2.5"
            fill="#9dbbdd"
            fillOpacity="0.7"
          />

          {/* ======================================
              FORM INPUT 02
          ====================================== */}

          <rect
            x="80"
            y="74"
            width="81"
            height="17"
            rx="5"
            fill={`url(#${id}-input)`}
            stroke="#7496bd"
            strokeWidth="1.8"
          />

          <rect
            x="86"
            y="79"
            width="35"
            height="5"
            rx="2.5"
            fill="#9dbbdd"
            fillOpacity="0.7"
          />

          {/* ======================================
              SUBMIT BUTTON
          ====================================== */}

          <g filter={`url(#${id}-button-shadow)`}>
            <rect
              x="80"
              y="100"
              width="81"
              height="23"
              rx="7"
              fill={`url(#${id}-button)`}
              stroke={
                data.status === 'done'
                  ? '#059669'
                  : '#e98017'
              }
              strokeWidth="0.8"
            />

            <path
              d="M86 102H155"
              stroke="#ffffff"
              strokeOpacity="0.35"
              strokeLinecap="round"
            />
          </g>

          {/* Submit / Completed symbol */}

          {data.status === 'done' ? (
            <path
              d="M111 110L118 117L130 105"
              stroke="#ffffff"
              strokeWidth="3"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          ) : (
            <path
              d="
                M108 111.5H132
                M124 104L132 111.5L124 119
              "
              stroke="#ffffff"
              strokeWidth="2.8"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          )}

        </g>
      </svg>
    </div>
  )
}

function FormTriggerCard({
  id,
  data,
  selected,
}: NodeProps<StudioFlowNode>) {

  const quickAdd = useContext(WorkflowQuickAddContext)

  const fields = fieldCount(data)

  const execution = executionLabel(data)

  const triggerColor =
    data.status === 'failed'
      ? 'text-red-500'
      : data.status === 'done'
        ? 'text-emerald-500'
        : data.status === 'waiting'
          ? 'text-amber-500'
          : data.status === 'running'
            ? 'text-violet-500'
            : 'text-neutral-700 dark:text-neutral-200'

  return (
    <div
      className={[
        'group/form relative',
        'flex w-[244px] flex-col items-center',
        'cursor-grab select-none overflow-visible',
        'text-center active:cursor-grabbing',
      ].join(' ')}
    >
      {/* Trigger indicator */}

      <Zap
        size={21}
        strokeWidth={2.4}
        className={[
          'pointer-events-none absolute',
          'left-0 top-[58px]',
          triggerColor,
        ].join(' ')}
        aria-hidden="true"
      />

      {/* Output handle */}

      <Handle
        id="main"
        type="source"
        position={Position.Right}
        className={[
          '!z-30 !size-[17px]',
          '!border-[2px] !border-[#8c98a8]',
          '!bg-white',
          'dark:!border-[#aab4c3]',
          'dark:!bg-cl-dark-panel',
          '!shadow-[0_0_0_3px_#ffffffcc]',
          'dark:!shadow-none',
        ].join(' ')}
        style={{
          right: -8,
          top: 70,
        }}
      />

      {/* Quick add */}

      {quickAdd && (
        <button
          type="button"
          aria-label="Add a node after form trigger"
          title="Add next node"
          onPointerDown={event => event.stopPropagation()}
          onClick={event => {
            event.stopPropagation()
            quickAdd(id, 'main', event)
          }}
          className={[
            'nodrag nopan absolute',
            '-right-[43px] top-[56px] z-40',
            'grid size-[28px] place-items-center',
            'rounded-lg bg-neutral-100 text-neutral-600',
            'opacity-0 shadow-sm transition-opacity',
            'hover:bg-neutral-200',
            'group-hover/form:opacity-100',
            'focus-visible:opacity-100',
            'dark:bg-neutral-800 dark:text-neutral-200',
            'dark:hover:bg-neutral-700',
          ].join(' ')}
        >
          <Plus size={18} strokeWidth={2} />
        </button>
      )}

      {/* Pinned indicator */}

      {data.pinned && (
        <span
          title="Pinned node"
          className={[
            'pointer-events-none absolute',
            'left-[27px] top-[-7px] z-40',
            'grid size-5 place-items-center',
            'rounded-full bg-white text-neutral-500',
            'shadow-sm',
            'dark:bg-cl-dark-panel',
            'dark:text-neutral-300',
          ].join(' ')}
        >
          <LockKeyhole size={12} />
        </span>
      )}

      {/* Illustrated form node */}

      <FormPaper
        data={data}
        selected={selected}
      />

      {/* Node title */}

      <span
        className={[
          'pointer-events-none mt-[9px]',
          'max-w-[244px] truncate',
          'text-[16px] font-semibold leading-tight',
          'text-neutral-800 dark:text-neutral-100',
        ].join(' ')}
      >
        {data.label || 'Form Trigger'}
      </span>

      {/* Node description */}

      <span
        className={[
          'pointer-events-none mt-[5px]',
          'inline-flex items-center gap-1.5',
          'text-[11px] font-medium',
          'text-neutral-500 dark:text-neutral-400',
        ].join(' ')}
      >
        <span>
          {fields} field{fields === 1 ? '' : 's'}
        </span>

        <span className="text-neutral-400">
          ·
        </span>

        <span>
          {execution}
        </span>
      </span>

      {/* Execution status */}

      <span
        className={[
          'pointer-events-none mt-[6px]',
          'inline-flex items-center gap-1',
          'rounded-full border px-2 py-0.5',
          'text-[10px] font-semibold',
          statusColor(data.status),
        ].join(' ')}
      >
        {statusIcon(data.status)}

        {statusLabel(data.status)}
      </span>

      {/* Node note */}

      {data.note && (
        <div
          className={[
            'nodrag mt-2 max-w-[220px]',
            'whitespace-pre-wrap break-words',
            'rounded-md border',
            'border-amber-200 bg-amber-50',
            'px-2 py-1.5 text-left',
            'text-[11px] leading-4 text-amber-900',
            'dark:border-neutral-700',
            'dark:bg-neutral-800',
            'dark:text-neutral-300',
          ].join(' ')}
        >
          {data.note}
        </div>
      )}
    </div>
  )
}

const node: WorkflowNodeUI = {
  type: 'core.form_trigger',
  Card: FormTriggerCard,
}

export default node