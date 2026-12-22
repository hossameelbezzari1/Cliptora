
import { useRef, useState } from 'react'

import {
  AlertCircle,
  CheckCircle2,
  Download,
  FileJson,
  RotateCcw,
  Upload,
} from 'lucide-react'

import { useEditor } from '../../../stores/editorStore'
import type { Project } from '../../../types/index'

import { Drawer } from '../../ui/Drawer'
import { CodeEditor } from '../../ui/CodeEditor'

import {
  parseProjectConfig,
  projectConfigPayload,
} from '../projectConfig'

const actionButton = `
  inline-flex shrink-0 items-center
  justify-center gap-2
  rounded-lg border
  border-gray-200 dark:border-white/10
  bg-white dark:bg-white/[0.035]
  px-3 py-2
  text-[11px] font-medium
  text-gray-700 dark:text-gray-300
  hover:bg-gray-100 dark:hover:bg-white/10
  hover:text-gray-900 dark:hover:text-white
  transition-colors
  disabled:cursor-not-allowed
  disabled:opacity-40
`

export function ProjectConfigActions({
  project,
}: {
  project: Project
}) {
  const [open, setOpen] = useState(false)

  const [draft, setDraft] = useState('')
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  const fileRef = useRef<HTMLInputElement>(null)

  const currentConfigCode = () =>
    JSON.stringify(
      projectConfigPayload(
        project,
        useEditor.getState().tracks,
      ),
      null,
      2,
    )

  // Open drawer
  const openDrawer = () => {
    setDraft(currentConfigCode())
    setMessage('')
    setError('')
    setOpen(true)
  }

  // Close drawer
  const closeDrawer = () => {
    setOpen(false)
    setMessage('')
    setError('')
  }

  // Update JSON
  const updateDraft = (value: string) => {
    setDraft(value)
    setMessage('')
    setError('')
  }

  // JSON syntax validation
  const isValidJson = (() => {
    try {
      JSON.parse(draft)
      return true
    } catch {
      return false
    }
  })()

  // Reset to current project
  const resetConfig = () => {
    setDraft(currentConfigCode())
    setError('')
    setMessage('JSON restored to current project.')
  }

  // Validate media references
  const validateMediaReferences = (
    nextTracks: ReturnType<typeof parseProjectConfig>,
  ) => {
    const media = useEditor.getState().media

    const mediaIds = new Set(
      media.map(item => item.id),
    )

    const missingMedia = [
      ...new Set(
        nextTracks
          .flatMap(track => track.clips)
          .map(clip => clip.media_id)
          .filter(
            (id): id is number =>
              id !== null && !mediaIds.has(id),
          ),
      ),
    ]

    if (missingMedia.length) {
      throw new Error(
        `This project is missing media referenced by the config: ${missingMedia.slice(0, 8).join(', ')
        }${missingMedia.length > 8 ? '…' : ''}`,
      )
    }
  }

  // Export current project configuration
  const exportConfig = () => {
    try {
      const content = currentConfigCode()

      const blob = new Blob(
        [content],
        {
          type: 'application/json;charset=utf-8',
        },
      )

      const url = URL.createObjectURL(blob)

      const name =
        project.name
          .replace(/[^a-z0-9_-]+/gi, '-')
          .replace(/^-|-$/g, '') || 'project'

      const link = document.createElement('a')

      link.href = url
      link.download = `${name}-config.json`

      document.body.appendChild(link)

      link.click()
      link.remove()

      window.setTimeout(() => {
        URL.revokeObjectURL(url)
      }, 1000)

      setError('')
      setMessage('Project config exported.')
    } catch (reason) {
      setMessage('')

      setError(
        reason instanceof Error
          ? reason.message
          : 'Could not export project config.',
      )
    }
  }

  // Import configuration
  const importConfig = async (file: File) => {
    try {
      if (file.size > 5_000_000) {
        throw new Error(
          'Project config file must be 5 MB or smaller.',
        )
      }

      const content = await file.text()

      let formatted = content

      try {
        formatted = JSON.stringify(
          JSON.parse(content),
          null,
          2,
        )
      } catch {
        // Keep invalid JSON editable.
      }

      setDraft(formatted)
      setError('')
      setMessage(
        'Config loaded. Review the JSON before applying.',
      )
    } catch (reason) {
      setMessage('')

      setError(
        reason instanceof Error
          ? reason.message
          : 'Could not read project config.',
      )
    }
  }

  // Apply configuration
  const applyCode = () => {
    try {
      const nextTracks = parseProjectConfig(
        JSON.parse(draft),
      )

      validateMediaReferences(nextTracks)

      const clips = nextTracks.reduce(
        (total, track) =>
          total + track.clips.length,
        0,
      )

      const confirmed = window.confirm(
        `Replace the current timeline with ${nextTracks.length
        } tracks and ${clips
        } clips? You can Undo before saving.`,
      )

      if (!confirmed) return

      const editor = useEditor.getState()

      editor.changeTracks(() => nextTracks)

      editor.setPlayhead(0)
      editor.selectClip(null)

      editor.selectTrack(
        nextTracks.at(-1)?.client_id ?? null,
      )

      setError('')
      setMessage(
        'JSON config applied. Review the timeline.',
      )

      setDraft(currentConfigCode())
    } catch (reason) {
      setMessage('')

      setError(
        reason instanceof SyntaxError
          ? `Invalid JSON: ${reason.message}`
          : reason instanceof Error
            ? reason.message
            : 'Could not apply project config.',
      )
    }
  }

  return (
    <>
      {/* Toolbar trigger */}

      <button
        type="button"
        title="Project configuration"
        aria-label="Project configuration"
        aria-expanded={open}
        aria-haspopup="dialog"
        onClick={openDrawer}
        className="
          flex shrink-0 items-center gap-1.5
          rounded-md px-2 py-1.5
          text-[11px] font-medium
          text-gray-700 dark:text-gray-300
          hover:bg-cl-panel-2
          dark:hover:bg-cl-dark-panel-2
          hover:text-gray-900
          dark:hover:text-white
          transition-colors
        "
      >
        <FileJson size={16} />

        <span className="hidden xl:inline">
          Config
        </span>
      </button>

      {/* Project config drawer */}

      <Drawer
        open={open}
        onClose={closeDrawer}
        title="Project configuration"
        description={project.name}
        icon={<FileJson size={20} />}
        side="right"
        size="xl"
        zIndex={1000}
        footer={
          <div
            className="
              flex flex-wrap items-center
              justify-between gap-2
            "
          >
            {/* Validation status */}

            <div
              className="
                flex min-w-0 items-center
                gap-1.5 text-[11px]
              "
            >
              {isValidJson ? (
                <>
                  <CheckCircle2
                    size={14}
                    className="text-emerald-500"
                  />

                  <span
                    className="
                      text-emerald-600
                      dark:text-emerald-400
                    "
                  >
                    Valid JSON
                  </span>
                </>
              ) : (
                <>
                  <AlertCircle
                    size={14}
                    className="text-rose-500"
                  />

                  <span
                    className="
                      text-rose-600
                      dark:text-rose-400
                    "
                  >
                    Invalid JSON
                  </span>
                </>
              )}
            </div>

            {/* Footer buttons */}

            <div
              className="
                ml-auto flex items-center gap-2
              "
            >
              <button
                type="button"
                onClick={closeDrawer}
                className={actionButton}
              >
                Cancel
              </button>

              <button
                type="button"
                disabled={!isValidJson}
                onClick={applyCode}
                className="
                  inline-flex items-center
                  justify-center gap-2
                  rounded-lg
                  bg-violet-600
                  px-4 py-2
                  text-[11px] font-semibold
                  text-white
                  hover:bg-violet-700
                  transition-colors
                  disabled:cursor-not-allowed
                  disabled:opacity-40
                "
              >
                <CheckCircle2 size={14} />

                Apply JSON
              </button>
            </div>
          </div>
        }
      >
        <div className="min-w-0 space-y-4">

          {/* File input */}

          <input
            ref={fileRef}
            type="file"
            hidden
            accept=".json,application/json"
            onChange={event => {
              const file = event.target.files?.[0]

              if (file) {
                void importConfig(file)
              }

              event.target.value = ''
            }}
          />

          {/* Project information */}

          <div
            className="
              rounded-xl border
              border-gray-200
              dark:border-white/10
              bg-gray-50/80
              dark:bg-white/[0.025]
              p-3
            "
          >
            <div
              className="
                flex items-center gap-3
              "
            >
              <div
                className="
                  grid size-10 shrink-0
                  place-items-center rounded-xl
                  border border-gray-200
                  dark:border-white/10
                  bg-white dark:bg-white/5
                  text-gray-500
                  dark:text-gray-300
                "
              >
                <FileJson size={20} />
              </div>

              <div className="min-w-0 flex-1">
                <p
                  className="
                    truncate text-xs
                    font-semibold
                    text-gray-900
                    dark:text-white
                  "
                >
                  {project.name}
                </p>

                <p
                  className="
                    mt-1 text-[11px]
                    text-gray-500
                    dark:text-gray-400
                  "
                >
                  {project.width} × {project.height}
                  {' · '}
                  Project configuration
                </p>
              </div>
            </div>
          </div>

          {/* Configuration actions */}

          <div
            className="
              flex flex-wrap items-center gap-2
            "
          >
            <button
              type="button"
              onClick={() => fileRef.current?.click()}
              className={actionButton}
              title="Import JSON configuration"
            >
              <Upload size={15} />

              Import
            </button>

            <button
              type="button"
              onClick={exportConfig}
              className={actionButton}
              title="Export current project configuration"
            >
              <Download size={15} />

              Export
            </button>

            <button
              type="button"
              onClick={resetConfig}
              className={actionButton}
              title="Reset to current project"
            >
              <RotateCcw size={14} />

              Reset
            </button>
          </div>

          <CodeEditor
            language="json"
            value={draft}
            onChange={updateDraft}
            rows={28}
            maxHeight={700}
            showCopy
            showFormat
            showWordWrap
            showExpand
            showValidation
          />

          {/* Feedback */}

          {(message || error) && (
            <div
              role={error ? 'alert' : 'status'}
              className={`
                flex items-start gap-2
                rounded-lg border p-3
                text-[11px] leading-5
                ${error
                  ? `
                      border-rose-200
                      bg-rose-50
                      text-rose-700
                      dark:border-rose-500/20
                      dark:bg-rose-500/10
                      dark:text-rose-300
                    `
                  : `
                      border-emerald-200
                      bg-emerald-50
                      text-emerald-700
                      dark:border-emerald-500/20
                      dark:bg-emerald-500/10
                      dark:text-emerald-300
                    `
                }
              `}
            >
              {error ? (
                <AlertCircle
                  size={15}
                  className="mt-0.5 shrink-0"
                />
              ) : (
                <CheckCircle2
                  size={15}
                  className="mt-0.5 shrink-0"
                />
              )}

              <span className="min-w-0 break-words">
                {error || message}
              </span>
            </div>
          )}

          {/* Information */}

          <div
            className="
              rounded-xl
              border border-dashed
              border-gray-200
              dark:border-white/10
              px-3 py-2.5
              text-[11px] leading-5
              text-gray-500
              dark:text-gray-400
            "
          >
            Project configuration includes timeline,
            tracks, clips, effects and animation
            settings.

            <br />

            Media files are not included.
            All referenced media must exist in
            the current project.
          </div>
        </div>
      </Drawer>
    </>
  )
}
