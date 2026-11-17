
import {
  ArrowDownAZ,
  FolderPlus,
  Search,
  X,
} from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import type {
  ProjectSummary,
  SortDirection,
} from '../../../types/home'
import { ProjectCard } from './ProjectCard'

type Props = {
  projects: ProjectSummary[]
  loading: boolean
  query: string
  mutating: string | null
  onCreate: () => void
  onEdit: (project: ProjectSummary) => void
  onDuplicate: (project: ProjectSummary) => void
  onDelete: (project: ProjectSummary) => void
}

export function ProjectsTab(props: Props) {
  const navigate = useNavigate()

  const searchRef = useRef<HTMLInputElement>(null)

  const [search, setSearch] = useState(props.query)
  const [sort, setSort] = useState<SortDirection>('recent')

  // Synchronize with the global search only when
  // the global query actually changes.
  useEffect(() => {
    setSearch(props.query)
  }, [props.query])

  // Local typing does not update the parent component.
  // This prevents unnecessary parent renders.
  const filtered = useMemo(() => {
    const normalized = search.trim().toLowerCase()

    return props.projects
      .filter(project =>
        project.name.toLowerCase().includes(normalized),
      )
      .sort((a, b) => {
        if (sort === 'name') {
          return a.name.localeCompare(b.name)
        }

        if (sort === 'oldest') {
          return (
            Date.parse(a.updated_at) -
            Date.parse(b.updated_at)
          )
        }

        return (
          Date.parse(b.updated_at) -
          Date.parse(a.updated_at)
        )
      })
  }, [props.projects, search, sort])

  const clearSearch = () => {
    setSearch('')
    searchRef.current?.focus()
  }

  return (
    <section className="min-w-0">

      {/* Search and Filters */}
      <div className="mb-5 flex flex-wrap items-center gap-3">

        <div className="flex min-h-11 min-w-[min(100%,18rem)] flex-1 items-center gap-2 rounded-xl border border-slate-200 bg-white px-3 transition-colors focus-within:border-violet-400 focus-within:ring-2 focus-within:ring-violet-500/10 dark:border-white/10 dark:bg-white/5">

          <Search
            size={17}
            className="shrink-0 text-slate-400"
          />

          <input
            ref={searchRef}
            type="search"
            aria-label="Search projects"
            autoComplete="off"
            spellCheck={false}
            value={search}
            onChange={event => {
              setSearch(event.target.value)
            }}
            placeholder="Search projects..."
            className="h-10 min-w-0 flex-1 bg-transparent text-sm text-slate-900 outline-none placeholder:text-slate-400 dark:text-white [&::-webkit-search-cancel-button]:hidden"
          />

          {search.length > 0 && (
            <button
              type="button"
              onClick={clearSearch}
              aria-label="Clear project search"
              title="Clear search"
              className="grid size-7 shrink-0 place-items-center rounded-lg text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-white/10 dark:hover:text-white"
            >
              <X size={15} />
            </button>
          )}
        </div>

        {/* Sorting */}
        <label className="flex min-h-11 items-center gap-2 rounded-xl border border-slate-200 bg-white px-3 text-sm dark:border-white/10 dark:bg-white/5">
          <ArrowDownAZ
            size={17}
            className="shrink-0 text-slate-400"
          />

          <span className="sr-only">
            Sort projects
          </span>

          <select
            value={sort}
            onChange={event =>
              setSort(event.target.value as SortDirection)
            }
            className="bg-transparent text-sm font-semibold text-slate-700 outline-none dark:text-slate-200"
          >
            <option value="recent">
              Recently updated
            </option>
            <option value="oldest">
              Oldest updated
            </option>
            <option value="name">
              Name
            </option>
          </select>
        </label>

        {/* Create */}
        <button
          type="button"
          onClick={props.onCreate}
          className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-violet-600 px-4 text-sm font-bold text-white transition-colors hover:bg-violet-700"
        >
          <FolderPlus size={18} />
          New project
        </button>
      </div>

      {/* Loading */}
      {props.loading ? (
        <div className="grid items-start gap-5 sm:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 6 }).map((_, index) => (
            <div
              key={index}
              className="aspect-[1.35] animate-pulse rounded-2xl bg-slate-200 dark:bg-white/5"
            />
          ))}
        </div>
      ) : filtered.length > 0 ? (

        /* Projects Grid */
        <div className="grid items-start gap-5 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">
          {filtered.map(project => (
            <ProjectCard
              key={project.id}
              project={project}
              busy={
                props.mutating === `project:${project.id}`
              }
              onOpen={() =>
                navigate(
                  `/projects/${project.id}/editor`,
                )
              }
              onEdit={() => props.onEdit(project)}
              onDuplicate={() =>
                props.onDuplicate(project)
              }
              onDelete={() =>
                props.onDelete(project)
              }
            />
          ))}
        </div>
      ) : (

        /* Empty State */
        <div className="grid min-h-96 place-items-center rounded-3xl border border-dashed border-slate-300 px-5 text-center dark:border-white/12">
          <div>
            <span className="mx-auto grid size-14 place-items-center rounded-2xl bg-violet-100 text-violet-700 dark:bg-violet-500/15 dark:text-violet-300">
              {search ? (
                <Search size={25} />
              ) : (
                <FolderPlus size={25} />
              )}
            </span>

            <h2 className="mt-4 font-display text-xl font-extrabold">
              {search
                ? 'No matching projects'
                : 'Create your first project'}
            </h2>

            <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
              {search
                ? 'Try a different search.'
                : 'Start in the Timeline Editor with a clean canvas.'}
            </p>

            {search ? (
              <button
                type="button"
                onClick={clearSearch}
                className="mt-5 rounded-xl border border-violet-200 px-4 py-2.5 text-sm font-bold text-violet-700 hover:bg-violet-50 dark:border-violet-500/30 dark:text-violet-300"
              >
                Clear search
              </button>
            ) : (
              <button
                type="button"
                onClick={props.onCreate}
                className="mt-5 rounded-xl bg-violet-600 px-4 py-2.5 text-sm font-bold text-white hover:bg-violet-700"
              >
                New project
              </button>
            )}
          </div>
        </div>
      )}
    </section>
  )
}
