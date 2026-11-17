
import {
  ArrowRight,
  FolderKanban,
  Plus,
  Upload,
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
import { StatsCards } from './StatsCards'
import { RecentExecutions } from './RecentExecutions'

type Props = {
  stats: HomeStats
  projects: ProjectSummary[]
  workflows: WorkflowSummary[]
  executions: ExecutionSummary[]
  loading: boolean
  onTab: (tab: HomeTab) => void
  onNewProject: () => void
  onNewWorkflow: () => void
}

const sectionClass =
  'h-fit min-h-0 self-start rounded-2xl border border-slate-200 bg-white p-5 dark:border-white/8 dark:bg-white/[.035]'

export function DashboardTab(props: Props) {
  const navigate = useNavigate()

  return (
    <div className="grid auto-rows-min items-start gap-5">

      {/* Statistics */}
      <div className="min-w-0 self-start">
        <StatsCards
          stats={props.stats}
          loading={props.loading}
        />
      </div>

      {/* Dashboard Sections */}
      <div className="grid auto-rows-min items-start gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_22rem]">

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
                      `/projects/${workflow.projectId}/workflows/${workflow.id}`,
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

                  <span className="shrink-0 rounded-full bg-emerald-50 px-2 py-1 text-[10px] font-bold text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300">
                    {workflow.lastRun?.state ?? 'Ready'}
                  </span>
                </button>
              ))}
            </div>
          ) : (
            <Empty
              text="Build your first workflow"
              onClick={props.onNewWorkflow}
            />
          )}
        </section>

        {/* Recent Executions */}
        <div className="h-fit min-h-0 min-w-0 self-start">
          <RecentExecutions
            executions={props.executions}
            loading={props.loading}
          />
        </div>

      </div>

      {/* Call to Action */}
      <section className="grid h-fit auto-rows-min items-start gap-4 self-start rounded-2xl border border-violet-200 bg-violet-50 p-5 dark:border-violet-500/20 dark:bg-violet-500/8 md:grid-cols-[minmax(0,1fr)_auto]">

        <div className="min-w-0">
          <h2 className="font-display text-xl font-extrabold">
            Turn ideas into videos with Workflows
          </h2>

          <p className="mt-1 max-w-2xl text-sm text-slate-600 dark:text-slate-300">
            Automate analysis, editing, narration, audio and
            export while keeping every workflow connected
            to real project data.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={props.onNewProject}
            className="inline-flex min-h-11 items-center gap-2 rounded-xl border border-violet-300 bg-white px-4 text-sm font-bold text-violet-700 dark:border-violet-500/30 dark:bg-white/5 dark:text-violet-200"
          >
            <Plus size={17} />
            New project
          </button>

          <button
            type="button"
            onClick={props.onNewWorkflow}
            className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-violet-600 px-4 text-sm font-bold text-white hover:bg-violet-700"
          >
            <Workflow size={17} />
            Create workflow
          </button>

          <button
            type="button"
            onClick={() => props.onTab('projects')}
            className="inline-flex min-h-11 items-center gap-2 rounded-xl px-3 text-sm font-bold text-slate-600 dark:text-slate-300"
          >
            <Upload size={17} />
            Import media
          </button>
        </div>

      </section>

    </div>
  )
}

function SectionTitle({
  title,
  onView,
}: {
  title: string
  onView: () => void
}) {
  return (
    <div className="mb-2 flex items-center justify-between">
      <h2 className="font-display text-base font-extrabold">
        {title}
      </h2>

      <button
        type="button"
        onClick={onView}
        className="flex items-center gap-1 text-xs font-bold text-violet-600 dark:text-violet-300"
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
