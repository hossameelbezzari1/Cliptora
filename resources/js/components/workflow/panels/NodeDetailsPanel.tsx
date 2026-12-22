
import { useState } from 'react'
import {
  AudioLines,
  ChevronDown,
  ChevronUp,
  Maximize2,
  Minimize2,
  X,
} from 'lucide-react'
import type { WorkflowNode } from '../workflowTypes'
import { WorkflowNodeInspector } from './WorkflowNodeInspector'
import { WorkflowAudioPreview } from '../preview/WorkflowAudioPreview'

type NodeDetailsPanelProps = {
  expanded: boolean
  onToggleExpanded: () => void
  onClose: () => void
  node: WorkflowNode | null
  nodes: WorkflowNode[]
  label?: string
  status?: string
  result?: unknown
  working: boolean
  onSave: (node: WorkflowNode) => void
  onExecute: (id: string) => void
  onOpen?: (id: string) => void
  onEditingChange: (editing: boolean) => void
}

function hasAudioOutput(result: unknown): boolean {
  if (
    !result ||
    typeof result !== 'object' ||
    Array.isArray(result)
  ) return false

  const value = result as Record<string, unknown>

  if (
    Array.isArray(value.voiceovers) &&
    value.voiceovers.length > 0
  ) return true

  if (
    Array.isArray(value.audio_files) &&
    value.audio_files.length > 0
  ) return true

  const json = value.json

  if (
    json &&
    typeof json === 'object' &&
    !Array.isArray(json)
  ) {
    const nested = json as Record<string, unknown>

    if (
      Array.isArray(nested.voiceovers) &&
      nested.voiceovers.length > 0
    ) return true

    if (
      Array.isArray(nested.audio_files) &&
      nested.audio_files.length > 0
    ) return true
  }

  return false
}

export function NodeDetailsPanel({
  expanded,
  onToggleExpanded,
  onClose,
  node,
  nodes,
  label,
  status,
  result,
  working,
  onSave,
  onExecute,
  onOpen,
  onEditingChange,
}: NodeDetailsPanelProps) {
  const [audioOpen, setAudioOpen] = useState(true)

  const showAudio = hasAudioOutput(result)

  return (
    <aside
      aria-label="Node Details panel"
      className="nodrag nopan absolute inset-y-0 right-0 z-[76] flex flex-col border-l border-[#e5e5e7] bg-white shadow-[-8px_0_28px_rgba(0,0,0,0.06)] dark:border-[#374151] dark:bg-cl-dark-panel"
      style={{
        width: expanded
          ? 'min(920px, calc(100% - 90px))'
          : 'min(392px, calc(100% - 90px))',
      }}
      onPointerDown={event => event.stopPropagation()}
    >
      <div className="flex h-14 shrink-0 items-center justify-between border-b border-[#eeeeef] px-4 dark:border-[#374151]">
        <h2 className="text-[16px] font-semibold text-[#252525] dark:text-white">
          Node Details
        </h2>

        <div className="flex items-center gap-1">
          <button
            type="button"
            title={
              expanded
                ? 'Restore Node Details'
                : 'Expand Node Details'
            }
            aria-label={
              expanded
                ? 'Restore Node Details'
                : 'Expand Node Details'
            }
            onClick={onToggleExpanded}
            className="grid size-8 place-items-center rounded-lg text-[#666] hover:bg-[#f5f5f5] dark:text-[#b8bec7] dark:hover:bg-[#303744]"
          >
            {expanded
              ? <Minimize2 size={17} />
              : <Maximize2 size={17} />}
          </button>

          <button
            type="button"
            title="Close Node Details"
            aria-label="Close Node Details"
            onClick={onClose}
            className="grid size-8 place-items-center rounded-lg text-[#666] hover:bg-[#f5f5f5] dark:text-[#b8bec7] dark:hover:bg-[#303744]"
          >
            <X size={19} />
          </button>
        </div>
      </div>

      {showAudio && (
        <div className="shrink-0 border-b border-[#e5e7eb] dark:border-[#374151]">
          <button
            type="button"
            aria-expanded={audioOpen}
            onClick={() => setAudioOpen(value => !value)}
            className="flex w-full items-center gap-2 px-4 py-3 text-left text-[12px] font-semibold text-[#343434] hover:bg-violet-50 dark:text-white dark:hover:bg-violet-950/20"
          >
            <AudioLines
              size={16}
              className="text-violet-600 dark:text-violet-400"
            />
            <span className="flex-1">
              Generated Audio
            </span>
            {audioOpen
              ? <ChevronUp size={16} />
              : <ChevronDown size={16} />}
          </button>

          {audioOpen && (
            <div
              className="h-[min(42vh,400px)] min-h-[180px] overflow-hidden border-t border-[#eeeeef] dark:border-[#374151]"
            >
              <WorkflowAudioPreview
                result={result}
                defaultFilter="voiceover"
                showFilters={false}
                compact={!expanded}
              />
            </div>
          )}
        </div>
      )}

      <div className="flex min-h-0 flex-1 flex-col">
        <WorkflowNodeInspector
          node={node}
          nodes={nodes}
          label={label}
          status={status}
          result={result}
          working={working}
          onSave={onSave}
          onExecute={onExecute}
          onOpen={onOpen}
          onEditingChange={onEditingChange}
        />
      </div>
    </aside>
  )
}
