import { useEffect, useRef, useState } from 'react'
import type { WorkflowStudioState } from '../useWorkflowStudio'
import { Check, Film, Maximize2, Play, Sparkles } from 'lucide-react'
import { api, fileUrl } from '../../../lib/api'
import { btn } from '../workflowUI'
import { NodeProgress } from '../editor/NodeProgress'
import { WorkflowAudioPreview } from '../preview/WorkflowAudioPreview'
import { WorkflowBrowserPreview } from '../preview/WorkflowBrowserPreview'
import { WorkflowRemixPreview, type RemixPreviewData } from '../preview/WorkflowRemixPreview'

export function WorkflowBottomDeck({ studio }: { studio: WorkflowStudioState }) {
  const { nodes, run, runs, displayedResults, catalog, completedNodes, cancel, previewMedia, applyCutPlan } = studio
  const [tab, setTab] = useState<'execution' | 'logs' | 'results' | 'audio' | 'browser'>('execution')
  const [previewTab, setPreviewTab] = useState<'video' | 'montage' | 'browser'>('video')
  const videoRef = useRef<HTMLVideoElement>(null)
  const activeNode = nodes.find(node => node.id === run?.current_node)
  const executionTitle = (() => {
    switch (run?.state) {
      case 'running': {
        const current = catalog.find(item => item.type === activeNode?.type)?.label ?? run.current_node
        return current ? `Processing ${current}…` : 'Running workflow…'
      }
      case 'queued': return 'Waiting to start'
      case 'waiting_input': return 'Waiting for input'
      case 'cancelling': return 'Cancelling execution…'
      case 'cancelled': return 'Execution cancelled'
      case 'completed': return 'Workflow completed'
      case 'failed': return 'Execution failed'
      default: return 'Ready to run workflow'
    }
  })()
  const results = Object.entries(displayedResults)
  const includesBrowser = nodes.some(node => node.type === 'ai.agent' || node.type.startsWith('browser.'))
  // Workflow run summaries contain counts, not the actual cut_plan/voiceover paths.
  // Read the authorized JSON artifact of the completed Preview Montage node.
  const previewNodeId = [...nodes].reverse().find(node =>
    node.type === 'video.remix_preview'
  )?.id
  const previewRun = previewNodeId
    ? [run, ...runs]
      .filter((item): item is NonNullable<typeof run> => Boolean(item))
      .filter((item, index, items) =>
        items.findIndex(candidate => candidate.id === item.id) === index &&
        item.workflow_id === run?.workflow_id &&
        item.source_id === run?.source_id &&
        item.results?.[previewNodeId]?.state === 'completed',
      )
      .sort((left, right) => right.id - left.id)[0] ?? null
    : null
  const [remixPreview, setRemixPreview] = useState<RemixPreviewData | null>(null)
  const [remixError, setRemixError] = useState('')

  useEffect(() => {
    let active = true
    setRemixPreview(null)
    setRemixError('')
    if (previewRun?.id == null || !previewNodeId) return () => { active = false }
    const fetchPreview = async () => {
      try {
        const artifact = await api<{ preview?: RemixPreviewData }>(
          `/workflows/${studio.projectId}/runs/${previewRun.id}/artifacts/${previewNodeId}`
        )
        if (!active) return
        if (artifact.preview?.mode !== 'browser' || !Array.isArray(artifact.preview.timeline)) {
          setRemixError('This run has no timed montage preview; rerun Preview Montage.')
          return
        }
        setRemixPreview(artifact.preview)
        setPreviewTab('montage')
      } catch (exc) {
        if (active) setRemixError(exc instanceof Error ? exc.message : 'Cannot load montage preview')
      }
    }
    void fetchPreview()
    return () => { active = false }
  }, [previewRun?.id, previewNodeId, studio.projectId])
  useEffect(() => {
    if (run?.id && includesBrowser) setPreviewTab('browser')
  }, [run?.id, includesBrowser])

  return (
    <section className={`flex max-h-[48dvh] shrink-0 overflow-hidden border-t border-[#e5e7eb] dark:border-[#374151] bg-white dark:bg-cl-dark-panel text-[#252525] dark:text-[#f3f4f6] ${previewTab === 'montage' && remixPreview ? 'h-[340px] 2xl:h-[380px]' : 'h-[245px] 2xl:h-[275px]'}`}>
      <div className="flex min-w-0 flex-[1.15] flex-col border-r border-[#e5e7eb] dark:border-[#374151]">
        <div className="flex h-10 shrink-0 items-center justify-between gap-1 overflow-x-auto border-b border-[#ededed] px-2 sm:justify-start sm:gap-3 sm:px-3 dark:border-[#374151] max-sm:[&>button]:px-1">
          {(['execution', 'logs', 'results', 'audio', 'browser'] as const).map(value => (
            <button key={value} type="button" onClick={() => setTab(value)} className={`h-full border-b-2 px-2 text-[11px] font-semibold capitalize ${tab === value ? 'border-violet-200 dark:border-violet-600 text-violet-700 dark:text-violet-300' : 'border-transparent text-[#858585] dark:text-[#b8bec7] hover:text-[#444] dark:hover:text-[#f3f4f6]'}`}>{value}</button>
          ))}
          <span className="ml-auto hidden text-[11px] text-[#858585] sm:block dark:text-[#b8bec7]">{run ? `Run #${run.id}` : 'No active run'}</span>
        </div>

        {tab === 'execution' && (
          <div className="flex min-h-0 flex-1 overflow-hidden">
            <div className="hidden w-[190px] shrink-0 overflow-y-auto border-r border-[#f0f0f0] dark:border-[#374151] p-2 lg:block">
              {nodes.map(node => {
                const result = displayedResults[node.id]
                const current = run?.state === 'running' && run.current_node === node.id
                return (
                  <div key={node.id} className={`mb-1 flex items-center gap-2 rounded-md p-2 text-[11px] ${current ? 'bg-violet-50 dark:bg-violet-950/40 text-violet-700 dark:text-violet-300' : 'text-[#626262] dark:text-[#b8bec7]'}`}>
                    {result?.state === 'completed' ? <Check size={13} className="shrink-0 text-emerald-600 dark:text-emerald-300" /> : current ? <Sparkles size={13} className="shrink-0 animate-pulse text-violet-600 dark:text-violet-300" /> : <span className="size-3 shrink-0 rounded-full border border-[#c9c9c9] dark:border-[#374151]" />}
                    <span className="min-w-0 truncate">{catalog.find(item => item.type === node.type)?.label ?? node.id}</span>
                  </div>
                )
              })}
            </div>
            <div className="flex min-w-0 flex-1 flex-col gap-3 overflow-y-auto p-4 [&>*]:shrink-0">
              <div className="flex items-center gap-3">
                <div className="grid size-14 shrink-0 place-items-center rounded-full border-[6px] border-violet-100 dark:border-violet-900/70 bg-white dark:bg-cl-dark-panel text-sm font-bold text-violet-700 dark:text-violet-300">{run?.progress ?? 0}%</div>
                <div className="min-w-0">
                  <h3 className="truncate text-sm font-semibold text-[#242424] dark:text-[#f3f4f6]">
                    {executionTitle}
                  </h3>
                  <p className="mt-1 text-[11px] text-[#858585] dark:text-[#b8bec7]">{run ? `${completedNodes} of ${nodes.length} nodes completed` : 'Select a source and run the workflow.'}</p>
                </div>
              </div>
              <div className="h-1.5 overflow-hidden rounded-full bg-[#ececec] dark:bg-[#1f2937]"><div className="h-full rounded-full bg-violet-600 transition-[width] duration-300" style={{ width: `${Math.max(0, Math.min(run?.progress ?? 0, 100))}%` }} /></div>
              {activeNode && <NodeProgress run={run} nodeId={activeNode.id} variant="compact" label={catalog.find(item => item.type === activeNode.type)?.label ?? activeNode.id} />}
              <div className="flex flex-wrap justify-end gap-2">
                <button type="button" className={btn} disabled={!run || !['queued', 'running', 'waiting_input'].includes(run.state)} onClick={() => void cancel()}>Cancel</button>
                <button type="button" className={btn} onClick={() => setTab('logs')}>View details</button>
              </div>
            </div>
          </div>
        )}

        {tab === 'logs' && (
          <div className="min-h-0 flex-1 overflow-auto p-3 text-[11px] text-[#666] dark:text-[#b8bec7]">
            {run ? <div className="space-y-2">
              <p className="font-medium text-[#333] dark:text-[#f3f4f6]">Run #{run.id} · {run.state}</p>
              {run.error && <pre className="whitespace-pre-wrap break-words rounded-lg border border-red-200 dark:border-red-900/70 bg-red-50 dark:bg-red-950/40 p-2 text-red-700 dark:text-red-300">{run.error}</pre>}
              {activeNode && <NodeProgress run={run} nodeId={activeNode.id} label={catalog.find(item => item.type === activeNode.type)?.label ?? activeNode.id} showCompleted />}
              {results.map(([id, result]) => <div key={id} className="flex items-center justify-between gap-2 rounded-md border border-[#e8e8e8] dark:border-[#374151] px-3 py-2"><span className="truncate font-mono">{id}</span><span className="shrink-0 capitalize">{result.state}</span></div>)}
            </div> : <p>Run the workflow to see execution results and errors.</p>}
          </div>
        )}

        {tab === 'audio' && <WorkflowAudioPreview projectId={studio.projectId} runId={run?.id} />}
        {tab === 'browser' && <WorkflowBrowserPreview projectId={studio.projectId} runId={run?.id} runState={run?.state} currentNode={run?.current_node} /> }

        {tab === 'results' && (
          <div className="min-h-0 flex-1 overflow-y-auto p-3">
            {results.length ? results.map(([id, result]) => <div key={id} className="mb-2 rounded-lg border border-[#e8e8e8] dark:border-[#374151] bg-[#fafafa] dark:bg-[#1f2937] p-3 text-[11px]"><p className="font-mono font-semibold text-[#333] dark:text-[#f3f4f6]">{id}</p><pre className="mt-2 max-h-32 overflow-auto whitespace-pre-wrap break-all text-[#666] dark:text-[#b8bec7]">{JSON.stringify(result, null, 2)}</pre></div>) : <p className="text-xs text-[#888] dark:text-[#b8bec7]">No node results yet.</p>}
          </div>
        )}
      </div>

      <div className="hidden min-w-0 flex-1 flex-col p-3 xl:flex">
        <div className="mb-2 flex shrink-0 items-center justify-between gap-2">
          <div className="flex items-center gap-1 rounded-lg bg-[#f1f1f1] p-0.5 dark:bg-[#303641]">
            {(['video', 'montage', 'browser'] as const).filter(mode => mode !== 'montage' || remixPreview !== null).map(mode =>
              <button key={mode} type="button" onClick={() => setPreviewTab(mode)}
                className={`rounded-md px-2.5 py-1 text-[11px] font-medium transition ${previewTab === mode ? 'bg-white text-[#242424] shadow-sm dark:bg-[#454e5b] dark:text-white' : 'text-[#777] hover:text-[#333] dark:text-[#bec3cb]'}`}>
                {mode === 'video' ? 'Source video' : mode === 'montage' ? 'Montage Preview' : 'Live Browser'}
              </button>,
            )}
          </div>
          {previewTab === 'video' && <button type="button" onClick={() => void videoRef.current?.requestFullscreen?.()} disabled={!previewMedia} title="Fullscreen video" className="rounded-md p-1 text-[#777] dark:text-[#b8bec7] hover:bg-[#f4f4f4] dark:hover:bg-[#1f2937] disabled:opacity-40"><Maximize2 size={14} /></button>}
        </div>
        {remixError && <p role="alert" className="mb-1 shrink-0 text-[10px] text-red-600">{remixError}</p>}
        {previewTab === 'browser' ? (
          <div className="min-h-0 flex-1 overflow-hidden rounded-lg border border-[#e8e8e8] dark:border-[#374151]">
            <WorkflowBrowserPreview projectId={studio.projectId} runId={run?.id} runState={run?.state} currentNode={run?.current_node} />
          </div>
        ) : previewTab === 'montage' && remixPreview ? (
          <WorkflowRemixPreview
            key={`${previewRun?.id}-${previewNodeId}`}
            preview={remixPreview}
            sourceUrl={previewMedia ? fileUrl(previewMedia.id) : null}
          />
        ) : <>
          <div className="relative min-h-0 flex-1 overflow-hidden rounded-lg bg-[#f8fafc] dark:bg-[#101114]">
            {previewMedia ? <video ref={videoRef} src={fileUrl(previewMedia.id)} controls preload="metadata" className="h-full w-full object-contain" /> : <div className="grid h-full place-content-center justify-items-center gap-2 text-[11px] text-[#4b5563] dark:text-[#9a9a9a]"><Film size={25} />Choose a video in Source settings</div>}
          </div>
          <div className="mt-2 flex items-center justify-between gap-3">
            <span className="inline-flex min-w-0 items-center gap-1.5 truncate text-[10px] text-[#777] dark:text-[#b8bec7]"><Play size={12} />{run ? `${completedNodes} nodes ready · ${run.progress}%` : 'No execution yet'}</span>
            {run?.state === 'completed' && <button type="button" onClick={() => void applyCutPlan()} className="inline-flex shrink-0 items-center gap-1.5 rounded-md bg-violet-700 px-2 py-1.5 text-[10px] font-semibold text-white hover:bg-violet-50 dark:hover:bg-violet-800"><Check size={12} /> Apply cuts</button>}
          </div>
        </>}
      </div>
    </section>
  )
}


