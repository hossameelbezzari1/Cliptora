
import {
  ArrowRight,
  FolderKanban,
  Workflow,
} from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import type {
  ExecutionSummary,
  ProjectSummary,
  WorkflowSummary,
  HomeStats,
  HomeTab,
} from '../../../types/home'
import { fileUrl } from '../../../lib/api'
import { RunStatus } from '../RunStatus'
import { StatsCards } from './StatsCards'
import { RecentExecutions } from './RecentExecutions'

type Props = {
  stats: HomeStats
  projects: ProjectSummary[]
  workflows: WorkflowSummary[]
  executions: ExecutionSummary[]
  loading: boolean
  onTab: (tab: HomeTab) => void
  searching: boolean
  onExecutions: () => void
  onNewProject: () => void
  onNewWorkflow: () => void
}

const sectionClass =
  'min-w-0 rounded-2xl border border-slate-200 bg-white p-4 sm:p-5 dark:border-white/8 dark:bg-white/[.035]'

export function DashboardTab(props: Props) {
  const navigate = useNavigate()

  return (
    <div className="grid min-w-0 grid-cols-1 gap-5">

      {/* Statistics */}
      <div className="min-w-0 self-start">
        <StatsCards
          stats={props.stats}
          loading={props.loading}
        />
      </div>

      {/* Dashboard Sections */}
      <div className="grid min-w-0 grid-cols-1 gap-4 md:grid-cols-2 2xl:grid-cols-3">

        {/* Recent Projects */}
        <section className={sectionClass}>
          <SectionTitle
            title="Recent projects"
            onView={() => props.onTab('projects')}
          />

          {props.loading ? (
            <Rows />
          ) : props.projects.length ? (
            <div className="divide-y divide-slate-100 dark:divide-white/8">
              {props.projects.slice(0, 3).map(project => (
                <button
                  key={project.id}
                  type="button"
                  className="flex w-full items-center gap-3 py-3 text-left transition-colors hover:text-violet-600 dark:hover:text-violet-300"
                  onClick={() =>
                    navigate(`/projects/${project.id}/editor`)
                  }
                >
                  <span className="grid size-14 shrink-0 place-items-center overflow-hidden rounded-xl bg-violet-50 text-violet-600 dark:bg-violet-500/10">
                    {project.thumbnail?.kind === 'image' ? (
                      <img
                        className="size-full object-cover"
                        src={fileUrl(project.thumbnail.id)}
                        alt=""
                      />
                    ) : project.thumbnail?.kind === 'video' ? (
                      <video
                        className="size-full object-cover"
                        src={fileUrl(project.thumbnail.id)}
                        muted
                        preload="metadata"
                      />
                    ) : (
                      <FolderKanban size={21} />
                    )}
                  </span>

                  <span className="min-w-0 flex-1">
                    <strong className="block truncate text-sm">
                      {project.name}
                    </strong>

                    <span className="text-xs text-slate-500 dark:text-slate-400">
                      {project.mediaCount} assets
                      {' · '}
                      {project.workflowCount} workflows
                    </span>
                  </span>

                  <ArrowRight
                    size={16}
                    className="shrink-0 text-slate-400"
                  />
                </button>
              ))}
            </div>
          ) : props.searching ? (
            <NoMatch label="projects" />
          ) : (
            <Empty
              text="Create your first project"
              onClick={props.onNewProject}
            />
          )}
        </section>

        {/* Recent Workflows */}
        <section className={sectionClass}>
          <SectionTitle
            title="Recent workflows"
            onView={() => props.onTab('workflows')}
          />

          {props.loading ? (
            <Rows />
          ) : props.workflows.length ? (
            <div className="divide-y divide-slate-100 dark:divide-white/8">
              {props.workflows.slice(0, 3).map(workflow => (
                <button
                  key={`${workflow.projectId}-${workflow.id}`}
                  type="button"
                  className="flex w-full items-center gap-3 py-3 text-left transition-colors hover:text-violet-600 dark:hover:text-violet-300"
                  onClick={() =>
                    navigate(
                      `/workflows/${workflow.id}`,
                      { state: { from: '/dashboard' } },
                    )
                  }
                >
                  <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-violet-100 text-violet-700 dark:bg-violet-500/15 dark:text-violet-300">
                    <Workflow size={20} />
                  </span>

                  <span className="min-w-0 flex-1">
                    <strong className="block truncate text-sm">
                      {workflow.name}
                    </strong>

                    <span className="block truncate text-xs text-slate-500 dark:text-slate-400">
                      {workflow.nodes.length} nodes
                      {' · '}
                      {workflow.projectName}
                    </span>
                  </span>

                  <RunStatus state={workflow.lastRun?.state} />
                </button>
              ))}
            </div>
          ) : props.searching ? (
            <NoMatch label="workflows" />
          ) : (
            <Empty
              text="Build your first workflow"
              onClick={props.onNewWorkflow}
            />
          )}
        </section>

        {/* Recent Executions */}
        <div className="min-w-0 md:col-span-2 2xl:col-span-1">
          <RecentExecutions
            executions={props.executions}
            searching={props.searching}
            onView={props.onExecutions}
            loading={props.loading}
          />
        </div>

      </div>

    </div>
  )
}

function NoMatch({ label }: { label: string }) {
  return <p className="py-8 text-center text-sm text-slate-600 dark:text-slate-400">No matching {label}</p>
}

function SectionTitle({
  title,
  onView,
}: {
  title: string
  onView: () => void
}) {
  return (
    <div className="mb-2 flex flex-wrap items-center justify-between gap-1">
      <h2 className="font-display text-base font-extrabold">
        {title}
      </h2>

      <button
        type="button"
        onClick={onView}
        aria-label={`View all ${title.toLowerCase()}`}
        className="flex items-center gap-1 text-xs font-bold text-violet-700 dark:text-violet-300"
      >
        View all
        <ArrowRight size={14} />
      </button>
    </div>
  )
}

function Rows() {
  return (
    <div className="grid auto-rows-min gap-2">
      {Array.from({ length: 3 }).map((_, index) => (
        <div
          key={index}
          className="h-16 animate-pulse rounded-xl bg-slate-100 dark:bg-white/5"
        />
      ))}
    </div>
  )
}

function Empty({
  text,
  onClick,
}: {
  text: string
  onClick: () => void
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="grid h-auto w-full place-items-center rounded-xl border border-dashed border-slate-200 px-4 py-8 text-center text-sm font-semibold text-slate-500 transition-colors hover:border-violet-300 hover:text-violet-600 dark:border-white/10 dark:text-slate-400"
    >
      <span>
        {text}
        <small className="mt-1 block font-normal">
          Get started in a few clicks.
        </small>
      </span>
    </button>
  )
}
