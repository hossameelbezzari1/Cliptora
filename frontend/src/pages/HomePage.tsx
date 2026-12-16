import { AlertCircle, FolderKanban, LayoutDashboard, Plus, RefreshCw, Workflow } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { DashboardTab } from '../components/home/dashboard/DashboardTab'
import { HomeLayout } from '../components/home/HomeLayout'
import { ProjectModal } from '../components/home/projects/ProjectModal'
import { ProjectsTab } from '../components/home/projects/ProjectsTab'
import { WorkflowModal } from '../components/home/workflows/WorkflowModal'
import { WorkflowsTab } from '../components/home/workflows/WorkflowsTab'
import { Button } from '../components/ui/Button'
import { Tabs } from '../components/ui/Tabs'
import { Modal } from '../components/ui/Modal'
import { Toast, ToastViewport } from '../components/ui/Toast'
import { useHomeData } from '../hooks/useHomeData'
import type { HomeTab, Notice, ProjectSummary, WorkflowSummary } from '../types/home'

type Dialog = { type: 'project'; item?: ProjectSummary } | { type: 'workflow'; item?: WorkflowSummary } | { type: 'delete-project'; item: ProjectSummary } | { type: 'delete-workflow'; item: WorkflowSummary } | null

const homeTabs = [
  { value: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { value: 'projects', label: 'Projects', icon: FolderKanban },
  { value: 'workflows', label: 'Workflows', icon: Workflow },
] as const

export function HomePage() {
  const [params, setParams] = useSearchParams()
  const value = params.get('tab')
  const tab: HomeTab = value === 'projects' || value === 'workflows' ? value : 'dashboard'
  const [query, setQuery] = useState('')
  const [dialog, setDialog] = useState<Dialog>(null)
  const [notice, setNotice] = useState<Notice | null>(null)
  const home = useHomeData()
  const changeTab = (next: HomeTab) => setParams(next === 'dashboard' ? {} : { tab: next })
  const toast = (message: string, variant: Notice['variant'] = 'success') => setNotice({ id: Date.now(), message, variant })
  const visibleExecutions = useMemo(() => query ? home.executions.filter(item => `${item.workflowName} ${item.projectName} ${item.state}`.toLowerCase().includes(query.toLowerCase())) : home.executions, [home.executions, query])

  async function duplicateProject(project: ProjectSummary) { try { await home.actions.duplicateProject(project.id); toast(`${project.name} duplicated.`) } catch { /* shown globally */ } }
  async function duplicateWorkflow(workflow: WorkflowSummary) { try { await home.actions.duplicateWorkflow(workflow); toast(`${workflow.name} duplicated.`) } catch { /* shown globally */ } }
  async function runWorkflow(workflow: WorkflowSummary) { try { await home.actions.runWorkflow(workflow); toast(`${workflow.name} started.`, 'info') } catch { toast(home.error ?? 'Workflow could not start.', 'error') } }
  async function confirmDelete() {
    if (!dialog) return
    try {
      if (dialog.type === 'delete-project') { await home.actions.deleteProject(dialog.item.id); toast(`${dialog.item.name} deleted.`) }
      if (dialog.type === 'delete-workflow') { await home.actions.deleteWorkflow(dialog.item); toast(`${dialog.item.name} deleted.`) }
      setDialog(null)
    } catch { /* modal retains the API error */ }
  }

  return <HomeLayout active={tab} onTab={changeTab} query={query} onQuery={setQuery}>
    <main className="mx-auto w-full max-w-[1500px] px-4 py-6 sm:px-6 lg:px-8">
      <header className="mb-5 flex flex-wrap items-end justify-between gap-4"><div><h1 className="font-display text-3xl font-extrabold tracking-tight sm:text-4xl">Workspace</h1><p className="mt-1 text-sm text-slate-600 dark:text-slate-300">Manage video projects and automation workflows in one place.</p></div><div className="flex flex-wrap gap-2"><button onClick={() => setDialog({ type: 'project' })} className="inline-flex min-h-11 items-center gap-2 rounded-xl border border-violet-500 bg-white px-4 text-sm font-bold text-violet-700 hover:bg-violet-50 dark:bg-transparent dark:text-violet-200 dark:hover:bg-violet-500/10"><Plus size={18} />New project</button><button onClick={() => setDialog({ type: 'workflow' })} className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-violet-600 px-4 text-sm font-bold text-white hover:bg-violet-700"><Plus size={18} />New workflow</button></div></header>
      <Tabs items={homeTabs} value={tab} onChange={changeTab} label="Home views" variant="underline" tone="violet" size="lg" className="border-b border-slate-200 dark:border-white/10" />
      {home.error && <div role="alert" className="my-4 flex flex-wrap items-center gap-3 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-500/20 dark:bg-red-500/10 dark:text-red-300"><AlertCircle size={18} /><span className="min-w-0 flex-1">{home.error}</span><button onClick={() => void home.refresh()} className="inline-flex items-center gap-1 font-bold"><RefreshCw size={15} />Retry</button></div>}
      <div className="pt-6">
        {tab === 'dashboard' && <DashboardTab stats={home.stats} projects={home.projects.filter(item => item.name.toLowerCase().includes(query.toLowerCase()))} workflows={home.workflows.filter(item => `${item.name} ${item.projectName}`.toLowerCase().includes(query.toLowerCase()))} executions={visibleExecutions} loading={home.loading} onTab={changeTab} onNewProject={() => setDialog({ type: 'project' })} onNewWorkflow={() => setDialog({ type: 'workflow' })} />}
        {tab === 'projects' && <ProjectsTab projects={home.projects} loading={home.loading} query={query} mutating={home.mutating} onCreate={() => setDialog({ type: 'project' })} onEdit={item => setDialog({ type: 'project', item })} onDuplicate={item => void duplicateProject(item)} onDelete={item => setDialog({ type: 'delete-project', item })} />}
        {tab === 'workflows' && <WorkflowsTab workflows={home.workflows} loading={home.loading} query={query} mutating={home.mutating} onCreate={() => setDialog({ type: 'workflow' })} onEdit={item => setDialog({ type: 'workflow', item })} onDuplicate={item => void duplicateWorkflow(item)} onDelete={item => setDialog({ type: 'delete-workflow', item })} onRun={item => void runWorkflow(item)} />}
      </div>
    </main>
    {dialog?.type === 'project' && <ProjectModal project={dialog.item} workflows={home.workflows} busy={home.mutating === `project:${dialog.item?.id ?? 'new'}`} error={home.error} onClose={() => setDialog(null)} onSave={async draft => { const created = await home.actions.saveProject(draft, dialog.item?.id); setDialog(null); toast(`${created.name} ${dialog.item ? 'updated' : 'created'}.`) }} />}
    {dialog?.type === 'workflow' && <WorkflowModal workflow={dialog.item} projects={home.projects} busy={home.mutating === `workflow:${dialog.item?.id ?? 'new'}`} error={home.error} onClose={() => setDialog(null)} onSave={async draft => { const saved = await home.actions.saveWorkflow(draft, dialog.item); setDialog(null); toast(`${saved.length > 1 ? `${saved.length} reusable workflows` : saved[0]?.name ?? 'Workflow'} saved.`) }} />}
    {(dialog?.type === 'delete-project' || dialog?.type === 'delete-workflow') && <Modal title={`Delete ${dialog.type === 'delete-project' ? 'project' : 'workflow'}?`} onClose={() => setDialog(null)}><div><div className="mb-5 flex gap-3 rounded-xl bg-red-50 p-4 text-red-800 dark:bg-red-500/10 dark:text-red-200"><AlertCircle className="shrink-0" size={20} /><p className="text-sm">Delete <strong>{dialog.item.name}</strong>? {dialog.type === 'delete-project' ? 'Its timeline, media links, and project workflows will also be removed.' : 'Saved runs remain in execution history.'}</p></div><div className="flex justify-end gap-3"><Button variant="ghost" onClick={() => setDialog(null)} disabled={Boolean(home.mutating)}>Cancel</Button><Button variant="danger" disabled={Boolean(home.mutating)} onClick={() => void confirmDelete()}>{home.mutating ? 'Deleting…' : 'Delete'}</Button></div></div></Modal>}
    <ToastViewport>{notice && <Toast key={notice.id} message={notice.message} variant={notice.variant} onDismiss={() => setNotice(null)} />}</ToastViewport>
  </HomeLayout>
}
