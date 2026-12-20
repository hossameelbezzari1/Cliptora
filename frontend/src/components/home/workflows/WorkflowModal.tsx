import { useState, type FormEvent } from 'react'
import type { ProjectSummary, WorkflowDraft, WorkflowSummary } from '../../../types/home'
import type { WorkflowTemplate } from '../../workflow/workflowTypes'
import { Modal } from '../../ui/Modal'
import { Alert, Field, SelectField } from '../../ui/Field'
import { Button } from '../../ui/Button'

type Props = {
  workflow?: WorkflowSummary
  projects: ProjectSummary[]
  templates: WorkflowTemplate[]
  busy: boolean
  error?: unknown
  onClose: () => void
  onCreateProject: () => void
  onSave: (draft: WorkflowDraft) => Promise<void>
}

export function WorkflowModal({ workflow, projects, templates, busy, error, onClose, onCreateProject, onSave }: Props) {
  const [name, setName] = useState(workflow?.name ?? 'Untitled workflow')
  const [projectIds, setProjectIds] = useState<number[]>(workflow?.projectIds ?? (projects[0] ? [projects[0].id] : []))
  const [templateKey, setTemplateKey] = useState('')
  const template = templates.find(item => item.key === templateKey)
  const valid = name.trim().length >= 2 && projectIds.length > 0

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy || !valid) return
    await onSave({ name: name.trim(), projectIds, nodes: workflow?.nodes ?? template?.nodes ?? [] })
  }

  return (
    <Modal title={workflow ? 'Workflow details' : 'Create workflow'} busy={busy} onClose={onClose}>
      {!projects.length ? (
        <div className="grid gap-4">
          <p className="text-sm">Create a project to store your first workflow.</p>
          <Button variant="secondary" onClick={onCreateProject}>Create project</Button>
        </div>
      ) : (
        <form onSubmit={submit} className="grid grid-cols-1 gap-5">
          <Field label="Workflow name" value={name} onChange={event => setName(event.target.value)}
            minLength={2} maxLength={160} disabled={busy} required autoFocus />
          {!workflow && templates.length > 0 && (
            <SelectField label="Start from" value={templateKey} disabled={busy}
              hint={template?.description} onChange={event => {
                const key = event.target.value
                setTemplateKey(key)
                if (name === (template?.name ?? 'Untitled workflow')) {
                  setName(templates.find(item => item.key === key)?.name ?? 'Untitled workflow')
                }
              }}>
              <option value="">Blank workflow</option>
              {templates.map(item => <option key={item.key} value={item.key}>{item.name}</option>)}
            </SelectField>
          )}
          <fieldset disabled={busy} className="min-w-0">
            <legend className="mb-2 text-xs font-semibold">Linked projects</legend>
            <div className="max-h-44 overflow-y-auto rounded-xl border border-cl-line p-1.5 dark:border-cl-dark-line">
              {projects.map(project => (
                <label key={project.id} className="flex min-h-10 cursor-pointer items-center gap-3 rounded-lg px-2 hover:bg-slate-50 dark:hover:bg-white/5">
                  <input type="checkbox" checked={projectIds.includes(project.id)} className="size-4 shrink-0 accent-violet-600"
                    onChange={() => setProjectIds(ids => ids.includes(project.id) ? ids.filter(id => id !== project.id) : [...ids, project.id])} />
                  <span className="truncate text-sm font-medium">{project.name}</span>
                </label>
              ))}
            </div>
            {!projectIds.length && <p role="status" className="mt-2 text-xs text-red-700 dark:text-red-300">Select at least one project.</p>}
          </fieldset>
          <Alert error={error} />
          <div className="flex flex-wrap justify-end gap-2">
            <Button variant="ghost" onClick={onClose} disabled={busy}>Cancel</Button>
            <Button variant="secondary" type="submit" disabled={busy || !valid}>
              {busy ? 'Saving…' : workflow ? 'Save changes' : 'Create workflow'}
            </Button>
          </div>
        </form>
      )}
    </Modal>
  )
}
