
import {
  ArrowDownAZ,
  Plus,
  Search,
  Workflow,
  X,
} from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import type {
  SortDirection,
  WorkflowSummary,
} from '../../../types/home'
import { WorkflowCard } from './WorkflowCard'

type Props = {
  workflows: WorkflowSummary[]
  loading: boolean
  query: string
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

  const searchRef = useRef<HTMLInputElement>(null)

  const [search, setSearch] = useState(props.query)
  const [sort, setSort] = useState<SortDirection>('recent')
  const [status, setStatus] = useState('all')

  // The global search can update this local field.
  // Local typing never forces a parent state update.
  useEffect(() => {
    setSearch(props.query)
  }, [props.query])

  const items = useMemo(() => {
    const normalized = search.trim().toLowerCase()

    return props.workflows
      .filter(item => {
        const searchable = [
          item.name,
          item.projectName,
          item.triggerType,
        ]
          .join(' ')
          .toLowerCase()

        return searchable.includes(normalized)
      })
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

  const clearSearch = () => {
    setSearch('')
    searchRef.current?.focus()
  }

  const hasFilters =
    search.trim().length > 0 ||
    status !== 'all'

  const clearFilters = () => {
    setSearch('')
    setStatus('all')
    searchRef.current?.focus()
  }

  return (
    <section className="min-w-0">

      {/* Search, Status, Sorting and Create */}
      <div className="mb-5 flex flex-wrap items-center gap-3">

        {/* Search */}
        <div className="flex min-h-11 min-w-[min(100%,18rem)] flex-1 items-center gap-2 rounded-xl border border-slate-200 bg-white px-3 transition-colors focus-within:border-violet-400 focus-within:ring-2 focus-within:ring-violet-500/10 dark:border-white/10 dark:bg-white/5">

          <Search
            size={17}
            className="shrink-0 text-slate-400"
          />

          <input
            ref={searchRef}
            type="search"
            aria-label="Search workflows"
            autoComplete="off"
            spellCheck={false}
            value={search}
            onChange={event =>
              setSearch(event.target.value)
            }
            placeholder="Search workflows..."
            className="h-10 min-w-0 flex-1 bg-transparent text-sm text-slate-900 outline-none placeholder:text-slate-400 dark:text-white [&::-webkit-search-cancel-button]:hidden"
          />

          {search.length > 0 && (
            <button
              type="button"
              onClick={clearSearch}
              aria-label="Clear workflow search"
              title="Clear search"
              className="grid size-7 shrink-0 place-items-center rounded-lg text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-white/10 dark:hover:text-white"
            >
              <X size={15} />
            </button>
          )}
        </div>

        {/* Execution Status */}
        <select
          aria-label="Filter workflows by status"
          value={status}
          onChange={event =>
            setStatus(event.target.value)
          }
          className="min-h-11 rounded-xl border border-slate-200 bg-white px-3 text-sm font-semibold text-slate-700 outline-none focus:border-violet-400 dark:border-white/10 dark:bg-[#17151f] dark:text-slate-200"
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
        <label className="flex min-h-11 items-center gap-2 rounded-xl border border-slate-200 bg-white px-3 dark:border-white/10 dark:bg-white/5">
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
            className="bg-transparent text-sm font-semibold text-slate-700 outline-none dark:text-slate-200"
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

        {/* Create Workflow */}
        <button
          type="button"
          onClick={props.onCreate}
          className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-violet-600 px-4 text-sm font-bold text-white transition-colors hover:bg-violet-700"
        >
          <Plus size={18} />
          New workflow
        </button>

      </div>

      {/* Loading */}
      {props.loading ? (
        <div className="grid items-start gap-5 sm:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 6 }).map((_, index) => (
            <div
              key={index}
              className="h-56 animate-pulse rounded-2xl bg-slate-200 dark:bg-white/5"
            />
          ))}
        </div>
      ) : items.length > 0 ? (

        /* Workflow Cards */
        <div className="grid items-start gap-5 sm:grid-cols-2 xl:grid-cols-3">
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
                  `/projects/${workflow.projectId}/workflows/${workflow.id}`,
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
