import { FormTriggerSettings } from '../editor/form/FormTriggerSettings'
import { useContext } from 'react'
import { Check, Clock3, LoaderCircle, LockKeyhole, Plus, Zap } from 'lucide-react'
import { Handle, Position, type NodeProps } from '@xyflow/react'

import type { StudioFlowNode } from '../WorkflowNodeCard'
import { WorkflowQuickAddContext } from '../WorkflowNodeContexts'
import type { WorkflowNodeUI } from '../nodeTypes'

function statusIcon(status: StudioFlowNode['data']['status']) {
  if (status === 'done') return <Check size={13} strokeWidth={3} />
  if (status === 'running') return <LoaderCircle size={13} strokeWidth={2.5} className="animate-spin" />
  if (status === 'failed') return <span className="text-[15px] font-bold leading-none">×</span>
  return <Clock3 size={12} strokeWidth={2.4} />
}

function fieldCount(data: StudioFlowNode['data']) {
  const settings = data.settings as Record<string, unknown> | undefined
  const fields = settings?.fields
  return Array.isArray(fields) ? fields.length : 3
}

function executionLabel(data: StudioFlowNode['data']) {
  const settings = data.settings as Record<string, unknown> | undefined
  const mode = settings?.execution_mode
  if (typeof mode === 'string' && mode.trim()) {
    return mode.trim().replace(/_/g, ' ').replace(/\b\w/g, value => value.toUpperCase())
  }
  return 'On submission'
}

function FormPaper({ data, selected }: Pick<NodeProps<StudioFlowNode>, 'data' | 'selected'>) {
  const stateClass = data.status === 'done'
    ? 'border-emerald-400 ring-emerald-200/60 dark:border-emerald-400 dark:ring-emerald-900/40'
    : data.status === 'failed'
      ? 'border-red-400 ring-red-200/60 dark:border-red-400 dark:ring-red-900/40'
      : data.status === 'waiting'
        ? 'border-amber-400 ring-amber-200/50 dark:border-amber-400 dark:ring-amber-900/40'
        : data.status === 'running'
          ? 'border-violet-400 ring-violet-200/50 dark:border-violet-400 dark:ring-violet-900/40 motion-safe:animate-[form-trigger-pulse_2.2s_ease-in-out_infinite]'
          : 'border-[#e7d9bd] dark:border-[#6b5b45]'

  return (
    <div
      className={`relative h-[144px] w-[204px] overflow-hidden rounded-[17px] border-[2px] bg-[#fffdf8] shadow-[0_8px_20px_rgba(112,78,28,0.18),inset_0_1px_0_rgba(255,255,255,0.9)] transition-all duration-200 group-hover/form:-translate-y-1 group-hover/form:shadow-[0_12px_26px_rgba(112,78,28,0.24)] dark:bg-[#292a2d] dark:shadow-[0_8px_20px_rgba(0,0,0,0.32)] ${stateClass} ${selected ? 'ring-[5px] ring-violet-300/70 dark:ring-violet-800/70' : 'ring-0'}`}
    >
      <svg viewBox="0 0 204 144" className="pointer-events-none absolute inset-0 h-full w-full" aria-hidden="true">
        <defs>
          <linearGradient id="form-paper-header" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#ffe889" />
            <stop offset="0.58" stopColor="#f9c94f" />
            <stop offset="1" stopColor="#efa52e" />
          </linearGradient>
          <linearGradient id="form-paper-fold" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#fff7dc" />
            <stop offset="1" stopColor="#e9d49f" />
          </linearGradient>
          <linearGradient id="form-paper-button" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#ffb64c" />
            <stop offset="1" stopColor="#ee762d" />
          </linearGradient>
          <filter id="form-paper-soft-shadow" x="-20%" y="-20%" width="140%" height="150%">
            <feDropShadow dx="0" dy="2" stdDeviation="2" floodColor="#9b6b24" floodOpacity="0.18" />
          </filter>
        </defs>
        <path d="M0 17C0 7.6 7.6 0 17 0h170c9.4 0 17 7.6 17 17v20H0V17Z" fill="url(#form-paper-header)" />
        <path d="M0 38h204" stroke="#d89023" strokeOpacity="0.28" />
        <path d="M14 56h175M14 72h175M14 88h175M14 104h175" stroke="#d9c9a7" strokeOpacity="0.46" strokeWidth="1" />
        <path d="M164 144h40v-40Z" fill="url(#form-paper-fold)" />
        <path d="M164 144v-40h40" fill="none" stroke="#d5bb7e" strokeOpacity="0.7" />
        <path d="M139 116h44c3.3 0 6 2.7 6 6v8h-50v-14Z" fill="url(#form-paper-button)" filter="url(#form-paper-soft-shadow)" />
        <path d="m159 123 6 4 8-8" fill="none" stroke="#fff" strokeWidth="2.3" strokeLinecap="round" strokeLinejoin="round" />
      </svg>

      <div className="pointer-events-none absolute left-[14px] top-[9px] flex items-center gap-2 text-[#6c4b13]">
        <span className="grid size-[19px] place-items-center rounded-[6px] bg-white/45 shadow-[inset_0_1px_2px_#fff8]">
          <span className="h-[2px] w-[10px] rounded-full bg-[#7a5316]" />
        </span>
        <span className="text-[11px] font-extrabold tracking-[0.08em]">FORM</span>
      </div>

      <div className="pointer-events-none absolute left-[29px] top-[49px] flex items-center gap-[7px]">
        <span className="grid size-[16px] place-items-center rounded-full bg-[#4a91e8] text-white shadow-sm">
          <svg viewBox="0 0 16 16" className="size-[11px]" fill="none"><circle cx="8" cy="5" r="2.2" fill="currentColor" /><path d="M3.8 13c.4-2.2 1.8-3.3 4.2-3.3s3.8 1.1 4.2 3.3" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" /></svg>
        </span>
        <span className="h-[6px] w-[76px] rounded-full bg-[#b8c9e0] dark:bg-[#65738a]" />
      </div>
      <div className="pointer-events-none absolute left-[29px] top-[65px] flex items-center gap-[7px]">
        <span className="grid size-[16px] place-items-center rounded-[5px] bg-[#4a91e8] text-white shadow-sm">
          <svg viewBox="0 0 16 16" className="size-[11px]" fill="none"><path d="M2.5 4.5 8 8.5l5.5-4" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" /><rect x="2.2" y="3" width="11.6" height="10" rx="2" stroke="currentColor" strokeWidth="1.4" /></svg>
        </span>
        <span className="h-[6px] w-[92px] rounded-full bg-[#b8c9e0] dark:bg-[#65738a]" />
      </div>
      <div className="pointer-events-none absolute left-[29px] top-[81px] flex items-center gap-[7px]">
        <span className="size-[16px] rounded-[5px] bg-[#4a91e8] shadow-sm" />
        <span className="h-[6px] w-[63px] rounded-full bg-[#b8c9e0] dark:bg-[#65738a]" />
        <span className="ml-1 border-x-[4px] border-t-[5px] border-x-transparent border-t-[#4a91e8]" />
      </div>

      <svg viewBox="0 0 58 125" className="pointer-events-none absolute -left-[5px] top-[30px] h-[115px] w-[52px] origin-bottom-left transition-transform duration-300 group-hover/form:rotate-[-6deg]" aria-hidden="true">
        <defs><linearGradient id="form-pen-body" x1="0" y1="0" x2="1" y2="1"><stop stopColor="#fff" /><stop offset="0.5" stopColor="#d8e0e9" /><stop offset="1" stopColor="#8b98a8" /></linearGradient></defs>
        <path d="M27 5 47 15 19 96 5 91Z" fill="url(#form-pen-body)" stroke="#8995a4" strokeWidth="1.5" />
        <path d="m5 91 14 5-10 19-7 3 1-8Z" fill="#d8dee6" stroke="#7e8997" strokeWidth="1.3" />
        <path d="m35 10 9 4-4 13-9-4Z" fill="#f2b829" stroke="#cf8f0e" strokeWidth="1.2" />
        <path d="M31 8c7 2 11 5 15 10" stroke="#fff" strokeWidth="2" strokeLinecap="round" strokeOpacity="0.9" />
      </svg>
    </div>
  )
}

function FormTriggerCard({ id, data, selected }: NodeProps<StudioFlowNode>) {
  const quickAdd = useContext(WorkflowQuickAddContext)
  const fields = fieldCount(data)
  const execution = executionLabel(data)
  const triggerColor = data.status === 'failed' ? 'text-red-500' : data.status === 'done' ? 'text-emerald-500' : data.status === 'waiting' ? 'text-amber-500' : 'text-[#2b2b2b] dark:text-[#f8fafc]'

  return (
    <div className="group/form relative flex w-[244px] cursor-grab select-none flex-col items-center overflow-visible text-center active:cursor-grabbing">
      <Zap size={21} strokeWidth={2.4} className={`pointer-events-none absolute left-0 top-[58px] ${triggerColor}`} aria-hidden="true" />
      <Handle id="main" type="source" position={Position.Right} className="!z-30 !size-[17px] !border-[2px] !border-[#8c98a8] !bg-white dark:!border-[#aab4c3] dark:!bg-cl-dark-panel !shadow-[0_0_0_3px_#ffffffcc] dark:!shadow-none" style={{ right: -8, top: 70 }} />
      {quickAdd && (
        <button type="button" aria-label="Add a node after form trigger" title="Add next node" onPointerDown={event => event.stopPropagation()} onClick={event => { event.stopPropagation(); quickAdd(id, 'main', event) }} className="nodrag nopan absolute -right-[43px] top-[56px] z-40 grid size-[28px] place-items-center rounded-[8px] bg-[#ededee] text-[#4d4d4d] opacity-0 shadow-sm transition-opacity hover:bg-[#dcdce0] group-hover/form:opacity-100 focus:opacity-100 dark:bg-[#343946] dark:text-[#eee] dark:hover:bg-[#454b59]"><Plus size={18} strokeWidth={2} /></button>
      )}
      {data.pinned && <span title="Pinned node" className="pointer-events-none absolute left-[27px] top-[-7px] z-40 grid size-5 place-items-center rounded-full bg-white text-[#777] shadow-sm dark:bg-cl-dark-panel dark:text-[#c1c6d0]"><LockKeyhole size={12} /></span>}
      <FormPaper data={data} selected={selected} />
      <span className="pointer-events-none mt-[9px] max-w-[244px] truncate text-[16px] font-semibold leading-tight text-[#232323] dark:text-[#f3f4f6]">{data.label || 'Form Trigger'}</span>
      <span className="pointer-events-none mt-[5px] inline-flex items-center gap-1.5 text-[11px] font-medium text-[#80786c] dark:text-[#b9b3a9]">
        <span>{fields} field{fields === 1 ? '' : 's'}</span><span className="text-[#c6a65f]">·</span><span>{execution}</span>
      </span>
      <span className={`pointer-events-none mt-[5px] inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-semibold ${data.status === 'waiting' ? 'border-amber-300 bg-amber-50 text-amber-700 dark:border-amber-700 dark:bg-amber-950/40 dark:text-amber-300' : 'border-[#ead9b3] bg-[#fff9e8] text-[#9b6d1d] dark:border-[#725b2d] dark:bg-[#332b1a] dark:text-[#e6bd60]'}`}>
        {statusIcon(data.status)} {data.status === 'waiting' ? 'Waiting for submission' : data.status === 'running' ? 'Running' : data.status === 'done' ? 'Completed' : data.status === 'failed' ? 'Failed' : 'Ready'}
      </span>
      {data.note && <div className="nodrag mt-2 max-w-[220px] whitespace-pre-wrap break-words rounded-md border border-[#e9e1b9] bg-[#fffbe6] px-2 py-1.5 text-left text-[11px] leading-4 text-[#675c37] dark:border-[#696553] dark:bg-[#1f2937] dark:text-[#bfbbab]">{data.note}</div>}
    </div>
  )
}

const node: WorkflowNodeUI = {
  type: 'core.form_trigger',
  Card: FormTriggerCard,
  Parameters: FormTriggerSettings,
}
export default node
