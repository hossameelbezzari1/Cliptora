
import { useRef, useState } from 'react'

import { useParams } from 'react-router-dom'

import { WandSparkles } from 'lucide-react'

import { SmartLibrary } from './SmartLibrary'
import { MediaLibraryTab } from '../menu/MediaLibraryTab'
import { SubtitlesTab } from '../menu/SubtitlesTab'
import { ExportsTab } from './ExportsTab'

import { api } from '../../../lib/api'

import { probeMediaDuration } from '../../../lib/media'

import { useEditor } from '../../../stores/editorStore'

import {
  items,
  type Tab,
} from '../sidebar/ToolRail'

import type { MediaAsset } from '../../../types/index'

export function LibraryPanel({
  active,
}: {
  active: Tab
}) {
  const { id } = useParams()

  const projectId = id ?? 'unknown'

  const [busy, setBusy] = useState(false)

  const [error, setError] =
    useState<unknown>(null)

  const media = useEditor(
    state => state.media,
  )

  const setMedia = useEditor(
    state => state.setMedia,
  )

  const setDuration = useEditor(
    state => state.setMediaDuration,
  )

  const addMediaClip = useEditor(
    state => state.addMediaClip,
  )

  const mediaRef = useRef(media)

  mediaRef.current = media

  // ==================================================
  // Upload media
  // ==================================================

  async function upload(
    files: FileList | null,
  ) {
    if (
      !files ||
      !id ||
      files.length === 0
    ) {
      return
    }

    setBusy(true)
    setError(null)

    try {
      const result = await Promise.all(
        Array.from(files).map(file => {
          const body = new FormData()

          body.append('file', file)

          return api<MediaAsset>(
            `/projects/${id}/media`,
            {
              method: 'POST',
              body,
            },
          )
        }),
      )

      setMedia([
        ...result.reverse(),
        ...mediaRef.current,
      ])
    } catch (error) {
      setError(error)
    } finally {
      setBusy(false)
    }
  }

  // ==================================================
  // Add media to timeline
  // ==================================================

  async function add(asset: MediaAsset) {
    try {
      const result =
        await probeMediaDuration(asset)

      if (!result.measured || result.duration <= 0) {
        throw new Error(`Could not read the duration of “${asset.name}”. The media was not added to the timeline.`)
      }

      setDuration(asset.id, result.duration)

      addMediaClip(
        asset,
        result.duration,
      )

      setError(null)
    } catch (error) {
      setError(error)
    }
  }

  // ==================================================
  // Smart library tabs
  // ==================================================

  if (
    [
      'components',
      'effects',
      'animations',
      'variables',
      'transitions',
    ].includes(active)
  ) {
    return (
      <SmartLibrary active={active}/>
    )
  }

  // ==================================================
  // Subtitles
  // ==================================================

  if (active === 'subtitles') {
    return (
      <SubtitlesTab
        key={projectId}

        projectId={projectId}

        media={media}
      />
    )
  }

  // ==================================================
  // Exports
  // ==================================================

  if (active === 'export') {
    return (
      <ExportsTab
        key={projectId}

        projectId={projectId}
      />
    )
  }

  // ==================================================
  // Media
  // ==================================================

  if (active === 'media') {
    return (
      <MediaLibraryTab
        projectId={projectId}

        media={media}

        onUpload={upload}

        onAdd={add}

        busy={busy}

        error={error}
      />
    )
  }

  // ==================================================
  // Unsupported tabs
  // ==================================================

  return (
    <section
      className="
        flex min-h-0 min-w-0

        flex-1 flex-col

        overflow-y-auto

        p-3

        text-gray-900
        dark:text-white
      "
    >
      <h2 className="text-sm font-bold">
        {
          items.find(
            item => item.id === active,
          )?.label
        }
      </h2>

      <div
        className="
          mt-12 grid

          justify-items-center gap-3

          text-center
        "
      >
        <WandSparkles
          size={27}

          className="
            text-cl-muted
            dark:text-cl-dark-muted
          "
        />

        <p
          className="
            text-xs

            text-cl-muted
            dark:text-cl-dark-muted
          "
        >
          This tool is not implemented yet.
        </p>
      </div>
    </section>
  )
}
