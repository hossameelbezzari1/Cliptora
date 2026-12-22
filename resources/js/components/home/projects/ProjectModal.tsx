import { useState, type FormEvent } from 'react'
import type { Project } from '../../../types/index'
import type { ProjectDraft, WorkflowSummary } from '../../../types/home'
import { Modal } from '../../ui/Modal'
import { Alert, Field, SelectField } from '../../ui/Field'
import { Button } from '../../ui/Button'

export function ProjectModal({ project, workflows, busy, error, onClose, onSave }: { project?: Project; workflows: WorkflowSummary[]; busy: boolean; error?: unknown; onClose: () => void; onSave: (draft: ProjectDraft) => Promise<void> }) {
  const [name, setName] = useState(project?.name ?? 'Untitled project')
  const [size, setSize] = useState(project ? `${project.width}x${project.height}` : '1920x1080')
  const [fps, setFps] = useState(project?.fps ?? 30)
  const [workflowIds, setWorkflowIds] = useState<number[]>(project ? workflows.filter(item => item.projectIds.includes(project.id)).map(item => item.id) : [])
  const toggle = (id: number) => setWorkflowIds(current => current.includes(id) ? current.filter(value => value !== id) : [...current, id])
  async function submit(event: FormEvent) { event.preventDefault(); if (busy || !name.trim()) return; const [width, height] = size.split('x').map(Number); await onSave({ name: name.trim(), width, height, fps, workflowIds }) }
  return <Modal title={project ? 'Project settings' : 'Create project'} onClose={onClose} busy={busy}><form className="grid grid-cols-1 gap-5" onSubmit={event => void submit(event)}>
    <Field disabled={busy} label="Project name" value={name} onChange={event => setName(event.target.value)} maxLength={160} required autoFocus />
    <SelectField disabled={busy} label="Canvas size" value={size} onChange={event => setSize(event.target.value)}><option value="1920x1080">16:9 · 1920 × 1080</option><option value="1080x1920">9:16 · 1080 × 1920</option><option value="1080x1080">1:1 · 1080 × 1080</option><option value="1080x1350">4:5 · 1080 × 1350</option></SelectField>
    <SelectField disabled={busy} label="Frame rate" value={fps} onChange={event => setFps(Number(event.target.value))}><option value={24}>24 FPS</option><option value={30}>30 FPS</option><option value={60}>60 FPS</option></SelectField>
    <fieldset className="min-w-0" disabled={busy}><legend className="mb-2 text-xs font-semibold text-slate-600 dark:text-slate-300">Workflows used by this project</legend><div className="max-h-44 space-y-2 overflow-y-auto rounded-xl border border-slate-200 p-2 dark:border-white/10">{workflows.length ? workflows.map(workflow => <label key={workflow.id} className="flex cursor-pointer items-center gap-3 rounded-lg px-2 py-2 hover:bg-slate-50 dark:hover:bg-white/5"><input type="checkbox" checked={workflowIds.includes(workflow.id)} onChange={() => toggle(workflow.id)} className="size-4 accent-violet-600" /><span className="truncate text-sm font-semibold">{workflow.name}</span></label>) : <p className="px-2 py-3 text-xs text-slate-500">No workflows yet.</p>}</div></fieldset>
    <Alert error={error} /><div className="flex flex-wrap justify-end gap-2"><Button variant="ghost" onClick={onClose} disabled={busy}>Cancel</Button><Button variant="secondary" type="submit" disabled={busy || !name.trim()}>{busy ? 'Saving…' : project ? 'Save changes' : 'Create project'}</Button></div>
  </form></Modal>
}
