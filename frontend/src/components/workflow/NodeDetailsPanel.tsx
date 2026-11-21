import { Maximize2, Minimize2, X } from 'lucide-react'
import type { WorkflowNode } from './workflowTypes'
import { WorkflowNodeInspector } from './WorkflowNodeInspector'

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

export function NodeDetailsPanel({
  expanded, onToggleExpanded, onClose, node, nodes, label, status,
  result, working, onSave, onExecute, onOpen, onEditingChange,
}: NodeDetailsPanelProps) {
  return (
    <aside
      aria-label="Node Details panel"
      className="nodrag nopan absolute inset-y-0 right-0 z-[76] flex flex-col border-l border-[#e5e5e7] bg-white shadow-[-8px_0_28px_rgba(0,0,0,0.06)] dark:border-[#374151] dark:bg-cl-dark-panel"
      style={{ width: expanded ? 'min(920px, calc(100% - 90px))' : 'min(392px, calc(100% - 90px))' }}
      onPointerDown={event => event.stopPropagation()}
    >
      <div className="flex h-14 shrink-0 items-center justify-between border-b border-[#eeeeef] px-4 dark:border-[#374151]">
        <h2 className="text-[16px] font-semibold text-[#252525] dark:text-white">Node Details</h2>
        <div className="flex items-center gap-1">
          <button type="button" title={expanded ? 'Restore Node Details' : 'Expand Node Details'}
            aria-label={expanded ? 'Restore Node Details' : 'Expand Node Details'}
            onClick={onToggleExpanded}
            className="grid size-8 place-items-center rounded-lg text-[#666] hover:bg-[#f5f5f5] dark:text-[#b8bec7] dark:hover:bg-[#303744]">
            {expanded ? <Minimize2 size={17}/> : <Maximize2 size={17}/>}
          </button>
          <button type="button" title="Close Node Details" aria-label="Close Node Details"
            onClick={onClose}
            className="grid size-8 place-items-center rounded-lg text-[#666] hover:bg-[#f5f5f5] dark:text-[#b8bec7] dark:hover:bg-[#303744]">
            <X size={19}/>
          </button>
        </div>
      </div>
      <div className="flex min-h-0 flex-1 flex-col">
        <WorkflowNodeInspector node={node} nodes={nodes} label={label} status={status}
          result={result} working={working} onSave={onSave} onExecute={onExecute}
          onOpen={onOpen} onEditingChange={onEditingChange}/>
      </div>
    </aside>
  )
}
