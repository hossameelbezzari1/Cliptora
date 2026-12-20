
import {
  ArrowDownAZ,
  FolderPlus,
  Search,
} from 'lucide-react'
import { useMemo, useState } from 'react'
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
  onClear: () => void
  mutating: string | null
  onCreate: () => void
  onEdit: (project: ProjectSummary) => void
  onDuplicate: (project: ProjectSummary) => void
  onDelete: (project: ProjectSummary) => void
}

export function ProjectsTab(props: Props) {
  const navigate = useNavigate()

  const search = props.query.trim()
  const [sort, setSort] = useState<SortDirection>('recent')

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

  return (
    <section className="min-w-0">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <p role="status" className="text-sm font-semibold text-slate-600 dark:text-slate-300">
          {props.loading ? 'Loading…' : `${filtered.length} ${filtered.length === 1 ? 'project' : 'projects'}`}
        </p>
        <label className="flex min-h-11 items-center gap-2 focus-within:ring-2 focus-within:ring-violet-500 rounded-xl border border-slate-200 bg-white px-3 text-sm dark:border-white/10 dark:bg-white/5">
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
      </div>

      {/* Loading */}
      {props.loading ? (
        <div className="grid grid-cols-1 items-start gap-5 sm:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 6 }).map((_, index) => (
            <div
              key={index}
              className="aspect-[1.35] animate-pulse rounded-2xl bg-slate-200 dark:bg-white/5"
            />
          ))}
        </div>
      ) : filtered.length > 0 ? (

        /* Projects Grid */
        <div className="grid grid-cols-1 items-start gap-5 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">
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
                onClick={props.onClear}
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
