import { AlertCircle, ArrowRight, FolderKanban, LayoutDashboard, Plus, RefreshCw, Workflow } from 'lucide-react'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { DashboardTab } from '../components/home/dashboard/DashboardTab'
import { ExecutionList } from '../components/home/dashboard/RecentExecutions'
import { HomeLayout } from '../components/home/HomeLayout'
import { ProjectModal } from '../components/home/projects/ProjectModal'
import { ProjectsTab } from '../components/home/projects/ProjectsTab'
import { WorkflowModal } from '../components/home/workflows/WorkflowModal'
import { WorkflowsTab } from '../components/home/workflows/WorkflowsTab'
import { Button } from '../components/ui/Button'
import { Alert } from '../components/ui/Field'
import { Tabs } from '../components/ui/Tabs'
import { Modal } from '../components/ui/Modal'
import { Toast, ToastViewport } from '../components/ui/Toast'
import { useHomeData } from '../hooks/useHomeData'
import { matchesWorkflow } from '../lib/homeData'
import type { HomeTab, Notice, ProjectSummary, WorkflowSummary } from '../types/home'

type Dialog =
  | { type: 'project'; item?: ProjectSummary }
  | { type: 'workflow'; item?: WorkflowSummary }
  | { type: 'delete-project'; item: ProjectSummary }
  | { type: 'delete-workflow'; item: WorkflowSummary }
  | { type: 'executions' | 'media' }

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
  const [dialog, setDialog] = useState<Dialog | null>(null)
  const [notice, setNotice] = useState<Notice | null>(null)
  const home = useHomeData()
  const busy = Boolean(home.mutating)
  const search = query.trim().toLowerCase()
  const clearSearch = () => setQuery('')
  const changeTab = (next: HomeTab) => setParams(next === 'dashboard' ? {} : { tab: next })
  const toast = (message: string, variant: Notice['variant'] = 'success') => setNotice({ id: Date.now(), message, variant })
  const show = (next: Dialog | null) => {
    if (busy || (home.loading && next?.type === 'workflow')) return
    home.clearError()
    setDialog(next)
  }
  const close = () => show(null)
  const newProject = () => show({ type: 'project' })
  const newWorkflow = () => show({ type: 'workflow' })
  const showExecutions = () => show({ type: 'executions' })
  const executions = !search ? home.executions : home.executions.filter(item =>
    [item.workflowName, item.projectName, item.state.replaceAll('_', ' ')].join(' ').toLowerCase().includes(search),
  )

  async function mutate(action: () => Promise<unknown>, message: string, variant: Notice['variant'] = 'success') {
    if (busy) return
    try {
      await action()
      setDialog(null)
      toast(message, variant)
    } catch {
      // useHomeData exposes the failure in the active dialog or the workspace alert.
    }
  }

  function confirmDelete() {
    if (dialog?.type === 'delete-project') {
      void mutate(() => home.actions.deleteProject(dialog.item.id), `${dialog.item.name} deleted.`)
    } else if (dialog?.type === 'delete-workflow') {
      void mutate(() => home.actions.deleteWorkflow(dialog.item), `${dialog.item.name} deleted.`)
    }
  }

  return (
    <HomeLayout active={tab} onTab={changeTab} query={query} onQuery={setQuery}
      onExecutions={showExecutions} onMedia={() => show({ type: 'media' })} onTemplates={newWorkflow}>
      <main className="mx-auto w-full max-w-[1500px] px-3 py-5 sm:px-6 sm:py-7 lg:px-8">
        <header className="mb-3 flex flex-wrap items-center justify-between gap-4 sm:mb-4 lg:mb-0">
          <h1 className="font-display text-2xl font-extrabold tracking-tight sm:text-3xl">
            {tab === 'dashboard' ? 'Workspace' : tab === 'projects' ? 'Projects' : 'Workflows'}
          </h1>
          <div className="grid w-full grid-cols-2 gap-2 sm:flex sm:w-auto">
            <button type="button" onClick={newProject} disabled={busy || home.loading}
              className="inline-flex min-h-11 items-center justify-center gap-1 rounded-xl border border-violet-300 bg-white px-1 text-[13px] font-bold text-violet-700 hover:bg-violet-50 sm:gap-2 sm:px-4 sm:text-sm dark:border-violet-400/50 dark:bg-transparent dark:text-violet-200 dark:hover:bg-violet-500/10">
              <Plus size={17} />New project
            </button>
            <button type="button" onClick={newWorkflow} disabled={busy || home.loading}
              className="inline-flex min-h-11 items-center justify-center gap-1 rounded-xl bg-violet-600 px-1 text-[13px] font-bold text-white hover:bg-violet-700 sm:gap-2 sm:px-4 sm:text-sm">
              <Plus size={17} />New workflow
            </button>
          </div>
        </header>
        <Tabs className="lg:hidden" navigation={false} items={homeTabs} value={tab} onChange={changeTab} label="Home views" variant="underline" tone="violet" size="lg"
          itemClassName="max-sm:flex-1 max-sm:px-1 max-sm:text-[13px] max-sm:[&>span:first-child]:hidden" />
        {(home.error || home.loadError) && !dialog && (
          <div role="alert" className="mt-4 flex items-center gap-3 rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700 dark:border-red-500/20 dark:bg-red-500/10 dark:text-red-300">
            <AlertCircle size={18} /><span className="min-w-0 flex-1 break-words">{home.error ?? home.loadError}</span>
            <button onClick={() => void home.refresh()} className="inline-flex items-center gap-1 font-bold"><RefreshCw size={15} />Retry</button>
          </div>
        )}
        <div className="pt-4 sm:pt-6">
          {tab === 'dashboard' && (
            <DashboardTab stats={home.stats} loading={home.loading} searching={Boolean(search)}
              projects={home.projects.filter(item => item.name.toLowerCase().includes(search))}
              workflows={home.workflows.filter(item => matchesWorkflow(item, search))}
              executions={executions} onExecutions={showExecutions}
              onTab={changeTab} onNewProject={newProject} onNewWorkflow={newWorkflow} />
          )}
          {tab === 'projects' && (
            <ProjectsTab projects={home.projects} loading={home.loading} query={query} onClear={clearSearch}
              mutating={home.mutating} onCreate={newProject} onEdit={item => show({ type: 'project', item })}
              onDuplicate={item => void mutate(() => home.actions.duplicateProject(item.id), `${item.name} duplicated.`)}
              onDelete={item => show({ type: 'delete-project', item })} />
          )}
          {tab === 'workflows' && (
            <WorkflowsTab workflows={home.workflows} loading={home.loading} query={query} onClear={clearSearch}
              mutating={home.mutating} onCreate={newWorkflow} onEdit={item => show({ type: 'workflow', item })}
              onDuplicate={item => void mutate(() => home.actions.duplicateWorkflow(item), `${item.name} duplicated.`)}
              onDelete={item => show({ type: 'delete-workflow', item })}
              onRun={item => void mutate(() => home.actions.runWorkflow(item), `${item.name} started.`, 'info')} />
          )}
        </div>
      </main>

      {dialog?.type === 'project' && (
        <ProjectModal project={dialog.item} workflows={home.workflows} busy={busy} error={home.error} onClose={close}
          onSave={draft => mutate(() => home.actions.saveProject(draft, dialog.item?.id), `${draft.name} ${dialog.item ? 'updated' : 'created'}.`)} />
      )}
      {dialog?.type === 'workflow' && (
        <WorkflowModal workflow={dialog.item} projects={home.projects} templates={home.templates}
          busy={busy} error={home.error} onClose={close} onCreateProject={newProject}
          onSave={draft => mutate(() => home.actions.saveWorkflow(draft, dialog.item), `${draft.name} saved.`)} />
      )}
      {dialog?.type === 'executions' && (
        <Modal title="Execution history" onClose={close}>
          <p className="mb-3 text-sm text-slate-600 dark:text-slate-300">Up to 30 recent runs per project.</p>
          {search && <button type="button" className="mb-2 text-sm font-semibold text-violet-700 dark:text-violet-300" onClick={clearSearch}>Clear search</button>}
          <ExecutionList executions={executions} loading={home.loading} searching={Boolean(search)} />
        </Modal>
      )}
      {dialog?.type === 'media' && (
        <Modal title="Project media" onClose={close}>
          <p className="mb-3 text-sm text-slate-600 dark:text-slate-300">Choose a project to browse or import media in the editor.</p>
          {home.projects.map(project => (
            <Link key={project.id} to={`/projects/${project.id}/editor`}
              className="flex items-center gap-3 rounded-xl p-3 text-sm hover:bg-violet-50 dark:hover:bg-white/5">
              <FolderKanban size={18} className="shrink-0 text-violet-600 dark:text-violet-300" />
              <strong className="min-w-0 flex-1 truncate">{project.name}</strong>
              <span>{project.mediaCount} assets</span><ArrowRight size={16} />
            </Link>
          ))}
          {!home.loading && !home.projects.length && <Button variant="secondary" onClick={newProject}>New project</Button>}
        </Modal>
      )}
      {(dialog?.type === 'delete-project' || dialog?.type === 'delete-workflow') && (
        <Modal title={`Delete ${dialog.type === 'delete-project' ? 'project' : 'workflow'}?`} onClose={close} busy={busy}>
          <div className="grid gap-4">
            <p className="break-words text-sm">
              Delete <strong>{dialog.item.name}</strong>?{' '}
              {dialog.type === 'delete-project' ? 'This removes the timeline, media links and workflows linked only to this project.' : 'This removes the workflow from all linked projects.'}
            </p>
            <Alert error={home.error} />
            <div className="flex justify-end gap-3">
              <Button variant="ghost" onClick={close} disabled={busy}>Cancel</Button>
              <Button variant="danger" disabled={busy} onClick={confirmDelete}>{busy ? 'Deleting…' : 'Delete'}</Button>
            </div>
          </div>
        </Modal>
      )}
      <ToastViewport>{notice && <Toast key={notice.id} message={notice.message} variant={notice.variant} onDismiss={() => setNotice(null)} />}</ToastViewport>
    </HomeLayout>
  )
}
