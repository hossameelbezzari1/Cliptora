import type { Project, Track } from '../../types/index'

export const PROJECT_CONFIG_SCHEMA = 'cliptora.project-editor-config.v1'

type ProjectConfig = {
  schema: typeof PROJECT_CONFIG_SCHEMA
  exported_at: string
  project: Pick<Project, 'name' | 'width' | 'height' | 'fps'>
  timeline: { tracks: Track[] }
}

const isRecord = (value: unknown): value is Record<string, unknown> => (
  value !== null && typeof value === 'object' && !Array.isArray(value)
)

const finite = (value: unknown, min: number, max: number): value is number => (
  typeof value === 'number' && Number.isFinite(value) && value >= min && value <= max
)

function requiredString(value: unknown, label: string, maximum: number): asserts value is string {
  if (typeof value !== 'string' || !value.trim() || value.length > maximum) {
    throw new Error(`${label} must be a non-empty string up to ${maximum} characters.`)
  }
}

export function projectConfigPayload(project: Project, tracks: Track[]): ProjectConfig {
  return {
    schema: PROJECT_CONFIG_SCHEMA,
    exported_at: new Date().toISOString(),
    project: {
      name: project.name,
      width: project.width,
      height: project.height,
      fps: project.fps,
    },
    timeline: { tracks: structuredClone(tracks) },
  }
}

export function parseProjectConfig(value: unknown): Track[] {
  if (!isRecord(value)) throw new Error('Project config JSON must be an object.')
  if ('schema' in value && value.schema !== PROJECT_CONFIG_SCHEMA) {
    throw new Error('Unsupported Project config schema.')
  }
  const timeline = 'timeline' in value ? value.timeline : value
  if (!isRecord(timeline) || !Array.isArray(timeline.tracks)) {
    throw new Error('Project config must contain timeline.tracks.')
  }
  if (timeline.tracks.length > 100) throw new Error('Project config cannot contain more than 100 tracks.')

  const trackIds = new Set<string>()
  const clipIds = new Set<string>()
  let clipCount = 0
  const trackTypes = new Set(['mixed', 'video', 'audio', 'text'])
  const clipTypes = new Set(['video', 'image', 'audio', 'text'])

  for (const [trackIndex, rawTrack] of timeline.tracks.entries()) {
    if (!isRecord(rawTrack)) throw new Error(`Track ${trackIndex + 1} must be an object.`)
    requiredString(rawTrack.client_id, `Track ${trackIndex + 1} ID`, 64)
    requiredString(rawTrack.name, `Track ${trackIndex + 1} name`, 100)
    if (trackIds.has(rawTrack.client_id)) throw new Error(`Duplicate track ID: ${rawTrack.client_id}`)
    trackIds.add(rawTrack.client_id)
    if (!trackTypes.has(String(rawTrack.type))) throw new Error(`Track ${trackIndex + 1} has an invalid type.`)
    if (!Number.isInteger(rawTrack.position) || Number(rawTrack.position) < 0 || Number(rawTrack.position) > 250) {
      throw new Error(`Track ${trackIndex + 1} has an invalid position.`)
    }
    if (!Array.isArray(rawTrack.clips) || rawTrack.clips.length > 500) {
      throw new Error(`Track ${trackIndex + 1} must contain at most 500 clips.`)
    }

    for (const [clipIndex, rawClip] of rawTrack.clips.entries()) {
      clipCount += 1
      if (clipCount > 500) throw new Error('Project config cannot contain more than 500 clips.')
      const label = `Clip ${clipIndex + 1} in track ${trackIndex + 1}`
      if (!isRecord(rawClip)) throw new Error(`${label} must be an object.`)
      requiredString(rawClip.client_id, `${label} ID`, 64)
      requiredString(rawClip.name, `${label} name`, 160)
      if (clipIds.has(rawClip.client_id)) throw new Error(`Duplicate clip ID: ${rawClip.client_id}`)
      clipIds.add(rawClip.client_id)
      if (!clipTypes.has(String(rawClip.type))) throw new Error(`${label} has an invalid type.`)
      if (!finite(rawClip.start, 0, 14400) || !finite(rawClip.duration, 0.000001, 14400) || rawClip.start + rawClip.duration > 14400) {
        throw new Error(`${label} is outside the supported timeline range.`)
      }
      if (!finite(rawClip.source_offset ?? 0, 0, 14400)) throw new Error(`${label} has an invalid source offset.`)
      if (rawClip.media_id !== null && rawClip.media_id !== undefined && (!Number.isInteger(rawClip.media_id) || Number(rawClip.media_id) < 1)) {
        throw new Error(`${label} has an invalid media reference.`)
      }
      if (rawClip.type === 'text' && rawClip.media_id != null) throw new Error(`${label} is text and cannot reference media.`)
      if (rawClip.type !== 'text' && rawClip.media_id == null) throw new Error(`${label} requires a media reference.`)
      if (!isRecord(rawClip.props ?? {})) throw new Error(`${label} props must be an object.`)
    }
  }

  return structuredClone(timeline.tracks as Track[])
}
