
import {
  ArrowDownAZ,
  Search,
  Workflow,
} from 'lucide-react'
import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import type {
  SortDirection,
  WorkflowSummary,
} from '../../../types/home'
import { matchesWorkflow } from '../../../lib/homeData'
import { WorkflowCard } from './WorkflowCard'
import { Skeleton } from '../../ui/Skeleton'

type Props = {
  workflows: WorkflowSummary[]
  loading: boolean
  query: string
  onClear: () => void
  mutating: string | null
  onCreate: () => void
  onEdit: (item: WorkflowSummary) => void
  onDuplicate: (item: WorkflowSummary) => void
  onDelete: (item: WorkflowSummary) => void
  onRun: (item: WorkflowSummary) => void
}

const getDate = (value?: string | null) => {
  const date = Date.parse(value ?? '')
  return Number.isFinite(date) ? date : 0
}

export function WorkflowsTab(props: Props) {
  const navigate = useNavigate()

  const search = props.query.trim()
  const [sort, setSort] = useState<SortDirection>('recent')
  const [status, setStatus] = useState('all')

  const items = useMemo(() => {
    return props.workflows
      .filter(item => matchesWorkflow(item, search))
      .filter(item => {
        if (status === 'all') return true

        const currentStatus =
          item.lastRun?.state ?? 'ready'

        return currentStatus === status
      })
      .sort((a, b) => {
        if (sort === 'name') {
          return a.name.localeCompare(b.name)
        }

        if (sort === 'oldest') {
          return (
            getDate(a.updated_at) -
            getDate(b.updated_at)
          )
        }

        return (
          getDate(b.updated_at) -
          getDate(a.updated_at)
        )
      })
  }, [props.workflows, search, sort, status])

  const hasFilters = Boolean(search) || status !== 'all'
  const clearFilters = () => {
    props.onClear()
    setStatus('all')
  }

  return (
    <section className="min-w-0">
      <div className="mb-4 flex flex-wrap items-center gap-2 sm:gap-3">
        <p role="status" className="mr-auto hidden text-sm font-semibold text-slate-600 sm:block dark:text-slate-300">
          {props.loading ? 'Loading…' : `${items.length} ${items.length === 1 ? 'workflow' : 'workflows'}`}
        </p>
        <select
          aria-label="Filter workflows by status"
          value={status}
          onChange={event =>
            setStatus(event.target.value)
          }
          className="min-h-11 min-w-0 flex-1 sm:flex-none rounded-xl border border-slate-200 bg-white px-3 text-sm font-semibold text-slate-700 outline-none focus:border-violet-400 dark:border-white/10 dark:bg-[#17151f] dark:text-slate-200"
        >
          <option value="all">
            All statuses
          </option>
          <option value="ready">
            Ready
          </option>
          <option value="queued">
            Queued
          </option>
          <option value="running">
            Running
          </option>
          <option value="waiting_input">Waiting for input</option>
          <option value="cancelling">
            Cancelling
          </option>
          <option value="completed">
            Completed
          </option>
          <option value="failed">
            Failed
          </option>
          <option value="cancelled">
            Cancelled
          </option>
        </select>

        {/* Sorting */}
        <label className="flex min-w-0 flex-1 sm:flex-none min-h-11 items-center gap-2 focus-within:ring-2 focus-within:ring-violet-500 rounded-xl border border-slate-200 bg-white px-3 dark:border-white/10 dark:bg-white/5">
          <ArrowDownAZ
            size={17}
            className="shrink-0 text-slate-400"
          />

          <span className="sr-only">
            Sort workflows
          </span>

          <select
            value={sort}
            onChange={event =>
              setSort(event.target.value as SortDirection)
            }
            className="min-w-0 bg-transparent text-sm font-semibold text-slate-700 outline-none dark:text-slate-200"
          >
            <option value="recent">
              Recent
            </option>
            <option value="oldest">
              Oldest
            </option>
            <option value="name">
              Name
            </option>
          </select>
        </label>

      </div>

      {/* Loading */}
      {props.loading ? (
        <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 6 }).map((_, index) => (
            <Skeleton
              key={index}
              variant="card"
              animation="shimmer"
              className="rounded-2xl bg-white dark:bg-white/[.03]"
            />
          ))}
        </div>
      ) : items.length > 0 ? (

        /* Workflow Cards */
        <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 xl:grid-cols-3">
          {items.map(workflow => (
            <WorkflowCard
              key={`${workflow.projectId}-${workflow.id}`}
              workflow={workflow}
              busy={
                props.mutating ===
                `workflow:${workflow.id}`
              }
              running={
                props.mutating ===
                `run:${workflow.id}`
              }
              onOpen={() =>
                navigate(
                  `/workflows/${workflow.id}`,
                  { state: { from: '/dashboard?tab=workflows' } },
                )
              }
              onRun={() =>
                props.onRun(workflow)
              }
              onEdit={() =>
                props.onEdit(workflow)
              }
              onDuplicate={() =>
                props.onDuplicate(workflow)
              }
              onDelete={() =>
                props.onDelete(workflow)
              }
            />
          ))}
        </div>
      ) : (

        /* Empty State */
        <div className="grid min-h-96 place-items-center rounded-3xl border border-dashed border-slate-300 px-5 text-center dark:border-white/12">
          <div>

            <span className="mx-auto grid size-14 place-items-center rounded-2xl bg-violet-100 text-violet-700 dark:bg-violet-500/15 dark:text-violet-300">
              {hasFilters ? (
                <Search size={25} />
              ) : (
                <Workflow size={25} />
              )}
            </span>

            <h2 className="mt-4 font-display text-xl font-extrabold">
              {hasFilters
                ? 'No matching workflows'
                : 'Automate your first workflow'}
            </h2>

            <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
              {hasFilters
                ? 'Try another search or status.'
                : 'Build once, then reuse it across your projects.'}
            </p>

            {hasFilters ? (
              <button
                type="button"
                onClick={clearFilters}
                className="mt-5 rounded-xl border border-violet-200 px-4 py-2.5 text-sm font-bold text-violet-700 hover:bg-violet-50 dark:border-violet-500/30 dark:text-violet-300"
              >
                Clear filters
              </button>
            ) : (
              <button
                type="button"
                onClick={props.onCreate}
                className="mt-5 rounded-xl bg-violet-600 px-4 py-2.5 text-sm font-bold text-white hover:bg-violet-700"
              >
                Create workflow
              </button>
            )}

          </div>
        </div>
      )}
    </section>
  )
}
