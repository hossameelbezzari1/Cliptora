import { useState, type FormEvent } from 'react'
import type { ProjectSummary, WorkflowDraft, WorkflowSummary } from '../../../types/home'
import { Modal } from '../../ui/Modal'
import { Alert, Field } from '../../ui/Field'
import { Button } from '../../ui/Button'

type Props = { workflow?: WorkflowSummary; projects: ProjectSummary[]; busy: boolean; error?: unknown; onClose: () => void; onSave: (draft: WorkflowDraft) => Promise<void> }
export function WorkflowModal({ workflow, projects, busy, error, onClose, onSave }: Props) {
  const [name, setName] = useState(workflow?.name ?? 'Untitled workflow')
  const projectIds = workflow?.projectIds.length ? workflow.projectIds : projects[0] ? [projects[0].id] : []
  async function submit(event: FormEvent) { event.preventDefault(); await onSave({ name: name.trim(), projectIds, nodes: workflow?.nodes ?? [] }) }
  return <Modal title={workflow ? 'Workflow details' : 'Create workflow'} onClose={busy ? () => undefined : onClose}><form onSubmit={event => void submit(event)} className="grid gap-5">
    <Field label="Workflow name" value={name} onChange={event => setName(event.target.value)} maxLength={160} required autoFocus />
    <Alert error={error} />
    {!projects.length && <Alert error="Create a project before creating a workflow." />}
    <div className="flex justify-end gap-3"><Button variant="ghost" onClick={onClose} disabled={busy}>Cancel</Button><Button variant="secondary" type="submit" disabled={busy || !name.trim() || !projectIds.length}>{busy ? 'Saving…' : workflow ? 'Save & reuse' : 'Create workflow'}</Button></div>
  </form></Modal>
}
