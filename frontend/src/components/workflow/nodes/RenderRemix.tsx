import { Download, ExternalLink, Film } from 'lucide-react'
import type { WorkflowNodeOutputProps, WorkflowNodeUI } from '../nodeTypes'

type Dict = Record<string, unknown>

const object = (value: unknown): Dict =>
  value !== null && typeof value === 'object' && !Array.isArray(value)
    ? value as Dict
    : {}

function RenderRemixOutput({ value, projectId, runId }: WorkflowNodeOutputProps) {
  const result = object(value)
  const render = object(result.render)
  const ready = render.status === 'completed' && typeof render.filename === 'string'
  const duration = typeof render.duration === 'number' ? render.duration : null
  const groups = typeof render.voiceover_groups === 'number' ? render.voiceover_groups : null
  const base = projectId && runId
    ? `/api/v1/workflows/${projectId}/runs/${runId}/video`
    : null

  if (!ready || !base) {
    return <div className="grid min-h-[260px] place-content-center px-6 text-center text-sm text-[#666] dark:text-[#b8bec7]">
      <Film className="mx-auto mb-3" size={30} />
      <p className="font-semibold text-[#333] dark:text-white">Rendered video is not available</p>
      <p className="mt-2 text-xs">Run this workflow and select its completed execution.</p>
    </div>
  }

  return <div className="space-y-4 p-3 text-[#333] dark:text-[#f3f4f6]">
    <div className="overflow-hidden rounded-xl border border-[#dedee3] bg-black shadow-sm dark:border-[#414753]">
      <video
        src={`${base}?download=false`}
        controls
        playsInline
        preload="metadata"
        className="aspect-video h-auto w-full bg-black object-contain"
      />
    </div>

    <div className="rounded-xl border border-[#e3e3e6] bg-white p-3 text-xs dark:border-[#414753] dark:bg-cl-dark-panel">
      <div className="flex items-center justify-between gap-3">
        <span className="font-semibold">{String(render.filename)}</span>
        <span className="rounded-full bg-emerald-50 px-2 py-1 font-medium text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300">Ready</span>
      </div>
      <p className="mt-2 text-[#777] dark:text-[#b8bec7]">
        {duration !== null ? `${duration.toFixed(2)} seconds` : 'Final MP4'}
        {groups !== null ? ` · ${groups} voice-over groups` : ''}
      </p>
    </div>

    <div className="grid grid-cols-2 gap-2">
      <a
        href={`${base}?download=false`}
        target="_blank"
        rel="noreferrer"
        className="inline-flex items-center justify-center gap-2 rounded-lg border border-[#d8d8dc] bg-white px-3 py-2.5 text-xs font-semibold hover:bg-[#f5f5f6] dark:border-[#414753] dark:bg-cl-dark-panel dark:hover:bg-[#263040]"
      >
        <ExternalLink size={15} /> Open video
      </a>
      <a
        href={`${base}?download=true`}
        download={`cliptora_run_${runId}.mp4`}
        className="inline-flex items-center justify-center gap-2 rounded-lg bg-violet-600 px-3 py-2.5 text-xs font-semibold text-white hover:bg-violet-700"
      >
        <Download size={15} /> Download MP4
      </a>
    </div>
  </div>
}

const plugin: WorkflowNodeUI = {
  type: 'video.remix_render',
  Output: RenderRemixOutput,
}

export default plugin
