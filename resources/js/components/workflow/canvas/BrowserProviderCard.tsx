import { useContext } from 'react'
import {
  AppWindow,
  Check,
  Database,
  ListChecks,
  LoaderCircle,
  PanelsTopLeft,
  Plus,
  ShieldCheck,
  X,
} from 'lucide-react'
import { Handle, Position, type NodeProps } from '@xyflow/react'

import { WorkflowQuickAddContext, type StudioFlowNode } from './WorkflowNodeCard'

const ports = [
  { id: 'browser-session', label: 'Session', icon: Database, key: 'session', left: '15%' },
  { id: 'browser-tabs', label: 'Tabs', icon: PanelsTopLeft, key: 'tabs', left: '38%' },
  { id: 'browser-commands', label: 'Commands', icon: ListChecks, key: 'commands', left: '62%' },
  { id: 'browser-recovery', label: 'Recovery', icon: ShieldCheck, key: 'recovery', left: '85%' },
] as const

export function BrowserProviderCard({ id, data, selected }: NodeProps<StudioFlowNode>) {
  const quickAdd = useContext(WorkflowQuickAddContext)
  const details = data.browserProvider
  const statusTone = data.status === 'failed'
    ? 'text-red-600'
    : data.status === 'running'
      ? 'text-blue-600'
      : 'text-emerald-600'

  return (
    <div className="group/browser-provider relative h-[246px] w-[430px] cursor-grab select-none overflow-visible text-left active:cursor-grabbing">
      <div className={`relative h-[158px] rounded-[30px] border-[9px] border-[#b9a8ff] bg-white px-8 py-6 shadow-[0_4px_16px_rgba(73,63,121,0.10)] dark:bg-cl-dark-panel ${selected ? 'ring-[6px] ring-violet-200/70 dark:ring-violet-900/50' : ''}`}>
        <Handle id="input" type="target" position={Position.Left} className="!z-30 !size-[22px] !border-[4px] !border-[#9ca9bb] !bg-white dark:!bg-cl-dark-panel" style={{ left: -16 }} />

        <div className="flex items-center gap-5">
          <span className="grid size-[70px] shrink-0 place-items-center text-[#44536a] dark:text-[#d9e1ee]">
            <AppWindow size={62} strokeWidth={1.8} aria-hidden="true" />
          </span>
          <div className="min-w-0 flex-1">
            <strong className="block truncate text-[27px] font-bold tracking-[-0.025em] text-[#1f2c42] dark:text-white">{data.label}</strong>
            <span className="mt-1 block truncate text-[17px] text-[#64748b] dark:text-[#b5bfce]">{details?.providerLabel ?? data.subtitle}</span>
            <span className={`mt-2 flex items-center gap-2 text-[16px] font-medium ${statusTone}`}>
              {data.status === 'running' ? <LoaderCircle size={16} className="animate-spin" /> : data.status === 'failed' ? <X size={17} strokeWidth={3} /> : <Check size={17} strokeWidth={3} />}
              {details?.status ?? (data.status === 'failed' ? 'Needs attention' : data.status === 'running' ? 'Running' : 'Ready')}
            </span>
          </div>
        </div>

        <Handle id="main" type="source" position={Position.Right} className="!z-30 !size-[22px] !border-[4px] !border-[#9ca9bb] !bg-white dark:!bg-cl-dark-panel" style={{ right: -16 }} />
        {quickAdd && <button type="button" className="nodrag nopan absolute left-[calc(100%+34px)] top-[55px] z-30 grid size-8 place-items-center rounded-lg bg-[#ececef] text-[#394150] hover:bg-[#dcdae3] dark:bg-[#343946] dark:text-white" title="Add next node" aria-label="Add next node" onPointerDown={event => event.stopPropagation()} onClick={event => { event.stopPropagation(); quickAdd(id, 'main', event) }}><Plus size={20} /></button>}
      </div>

      {ports.map(port => {
        const Icon = port.icon
        const summary = details?.[port.key] ?? 'Not configured'
        return <div key={port.id} className="absolute top-[149px] flex w-[112px] -translate-x-1/2 flex-col items-center text-center" style={{ left: port.left }}>
          <Handle id={port.id} type="target" position={Position.Bottom} className="!absolute !z-30 !size-[17px] !rounded-[2px] !border-0 !bg-[#8d7ac7]" style={{ left: '50%', top: -8, bottom: 'auto', transform: 'translateX(-50%) rotate(45deg)' }} title={port.label} />
          <Icon size={18} className="mt-6 text-[#7766b3] dark:text-[#b9a8ff]" aria-hidden="true" />
          <span className="mt-1 text-[13px] font-semibold text-[#5f6f86] dark:text-[#d2d8e2]">{port.label}</span>
          <span className="mt-1 max-w-[112px] truncate text-[11px] text-[#94a3b8] dark:text-[#9fa9b8]" title={summary}>{summary}</span>
        </div>
      })}
    </div>
  )
}
