import { useMemo, useState, type FormEvent } from 'react'
import type { WorkflowTemplate } from '../../../components/workflow/workflowTypes'
import type { ProjectSummary, WorkflowDraft, WorkflowSummary } from '../../../types/home'
import { Modal } from '../../ui/Modal'
import { Alert, Field, SelectField } from '../../ui/Field'
import { Button } from '../../ui/Button'

type Props = { workflow?: WorkflowSummary; projects: ProjectSummary[]; templates: WorkflowTemplate[]; busy: boolean; error?: unknown; onClose: () => void; onSave: (draft: WorkflowDraft) => Promise<void> }
export function WorkflowModal({ workflow, projects, templates, busy, error, onClose, onSave }: Props) {
  const [name, setName] = useState(workflow?.name ?? 'Untitled workflow')
  const [templateKey, setTemplateKey] = useState('blank')
  const [projectIds, setProjectIds] = useState<number[]>(workflow ? [workflow.projectId] : projects[0] ? [projects[0].id] : [])
  const template = useMemo(() => templates.find(item => item.key === templateKey), [templateKey, templates])
  const toggle = (id: number) => setProjectIds(current => current.includes(id) ? current.filter(value => value !== id) : [...current, id])
  async function submit(event: FormEvent) { event.preventDefault(); await onSave({ name: name.trim(), projectIds, nodes: workflow?.nodes ?? template?.nodes ?? [] }) }
  return <Modal title={workflow ? 'Workflow details' : 'Create workflow'} onClose={busy ? () => undefined : onClose}><form onSubmit={event => void submit(event)} className="grid gap-5">
    <Field label="Workflow name" value={name} onChange={event => setName(event.target.value)} maxLength={160} required autoFocus />
    {!workflow && <SelectField label="Starting point" value={templateKey} onChange={event => setTemplateKey(event.target.value)}><option value="blank">Blank workflow</option>{templates.map(item => <option key={item.key} value={item.key}>{item.name}</option>)}</SelectField>}
    <fieldset><legend className="mb-2 text-xs font-semibold text-slate-600 dark:text-slate-300">Available in projects</legend><p className="mb-3 text-[11px] leading-4 text-slate-500 dark:text-slate-400">Select multiple projects to reuse this workflow. CLIPTORA creates a project-safe definition for each selected workspace.</p><div className="max-h-44 space-y-2 overflow-y-auto rounded-xl border border-slate-200 p-2 dark:border-white/10">{projects.map(project => <label key={project.id} className="flex cursor-pointer items-center gap-3 rounded-lg px-2 py-2 hover:bg-slate-50 dark:hover:bg-white/5"><input type="checkbox" checked={projectIds.includes(project.id)} disabled={Boolean(workflow && project.id === workflow.projectId)} onChange={() => toggle(project.id)} className="size-4 accent-violet-600" /><span className="min-w-0"><strong className="block truncate text-sm">{project.name}</strong><small className="text-[10px] text-slate-500 dark:text-slate-400">{project.mediaCount} media assets</small></span></label>)}</div></fieldset>
    <Alert error={error} />
    {!projects.length && <Alert error="Create a project before creating a workflow." />}
    <div className="flex justify-end gap-3"><Button variant="ghost" onClick={onClose} disabled={busy}>Cancel</Button><Button variant="secondary" type="submit" disabled={busy || !name.trim() || !projectIds.length}>{busy ? 'Saving…' : workflow ? 'Save & reuse' : 'Create workflow'}</Button></div>
  </form></Modal>
}
