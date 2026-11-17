import { useState, type FormEvent } from 'react'
import type { Project } from '../../../types'
import type { ProjectDraft } from '../../../types/home'
import { Modal } from '../../ui/Modal'
import { Alert, Field, SelectField } from '../../ui/Field'
import { Button } from '../../ui/Button'

export function ProjectModal({ project, busy, error, onClose, onSave }: { project?: Project; busy: boolean; error?: unknown; onClose: () => void; onSave: (draft: ProjectDraft) => Promise<void> }) {
  const [name, setName] = useState(project?.name ?? 'Untitled project')
  const [size, setSize] = useState(project ? `${project.width}x${project.height}` : '1920x1080')
  const [fps, setFps] = useState(project?.fps ?? 30)
  async function submit(event: FormEvent) { event.preventDefault(); const [width, height] = size.split('x').map(Number); await onSave({ name: name.trim(), width, height, fps }) }
  return <Modal title={project ? 'Project settings' : 'Create project'} onClose={busy ? () => undefined : onClose}><form className="grid gap-5" onSubmit={event => void submit(event)}>
    <Field label="Project name" value={name} onChange={event => setName(event.target.value)} maxLength={160} required autoFocus />
    <SelectField label="Canvas size" value={size} onChange={event => setSize(event.target.value)}><option value="1920x1080">16:9 · 1920 × 1080</option><option value="1080x1920">9:16 · 1080 × 1920</option><option value="1080x1080">1:1 · 1080 × 1080</option><option value="1080x1350">4:5 · 1080 × 1350</option></SelectField>
    <SelectField label="Frame rate" value={fps} onChange={event => setFps(Number(event.target.value))}><option value={24}>24 FPS</option><option value={30}>30 FPS</option><option value={60}>60 FPS</option></SelectField>
    <Alert error={error} /><div className="flex justify-end gap-3"><Button variant="ghost" onClick={onClose} disabled={busy}>Cancel</Button><Button variant="secondary" type="submit" disabled={busy || !name.trim()}>{busy ? 'Saving…' : project ? 'Save changes' : 'Create project'}</Button></div>
  </form></Modal>
}
