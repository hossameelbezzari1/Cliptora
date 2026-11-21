import { useEffect, useMemo, useRef, useState } from 'react'
import { Braces, Check, ChevronRight, ClipboardPaste, Copy, Download, ExternalLink, Pencil, Play, RotateCcw, Search, Workflow as WorkflowIcon } from 'lucide-react'
import type { WorkflowNode } from './workflowTypes'
import { WorkflowToolIcon } from './WorkflowToolIcon'

type Section = 'overview' | 'json' | 'execution'
type Draft = { text: string; base: string; editing: boolean; feedback: string }

type Props = {
  node: WorkflowNode | null
  nodes: WorkflowNode[]
  label?: string
  status?: string
  result?: unknown
  working: boolean
  onSave: (node: WorkflowNode) => void
  onExecute: (id: string) => void
  onOpen?: (id: string) => void
  onEditingChange?: (editing: boolean) => void
}

const serialize = (node: WorkflowNode) => JSON.stringify(node, null, 2)
const isObject = (value: unknown): value is Record<string, unknown> => !!value && typeof value === 'object' && !Array.isArray(value)

function validateNode(raw: string, current: WorkflowNode, all: WorkflowNode[]): WorkflowNode {
  const value: unknown = JSON.parse(raw)
  if (!isObject(value)) throw Error('Node JSON must be an object.')
  if (value.id !== current.id) throw Error('Node ID cannot be changed here. It is used by workflow connections.')
  if (typeof value.type !== 'string' || !value.type.trim()) throw Error('Node type must be a nonempty string.')
  if (!Array.isArray(value.depends_on) || !value.depends_on.every(x => typeof x === 'string')) throw Error('depends_on must be an array of node IDs.')
  if (new Set(value.depends_on).size !== value.depends_on.length) throw Error('Duplicate dependency IDs.')
  if (!isObject(value.settings)) throw Error('settings must be a JSON object.')
  if (value.when !== undefined && (typeof value.when !== 'string' || ![
    'always', 'has_video', 'has_transcript', 'ai_enabled', 'condition_true', 'condition_false',
    'route_0', 'route_1', 'route_2', 'route_3', 'route_4', 'route_fallback',
  ].includes(value.when))) throw Error('Invalid when value.')
  if (value.retry_limit !== undefined && (!Number.isInteger(value.retry_limit) || (value.retry_limit as number) < 0)) throw Error('retry_limit must be a nonnegative integer.')
  if (value.cache !== undefined && typeof value.cache !== 'boolean') throw Error('cache must be boolean.')
  if (value.position !== undefined && (!isObject(value.position) || typeof value.position.x !== 'number' || !Number.isFinite(value.position.x) || typeof value.position.y !== 'number' || !Number.isFinite(value.position.y))) throw Error('position must contain finite x and y numbers.')
  const known = new Set(all.map(item => item.id))
  for (const id of value.depends_on as string[]) {
    if (id === current.id) throw Error('A node cannot depend on itself.')
    if (!known.has(id)) throw Error(`Missing dependency: ${id}`)
  }
  const next = { ...current, ...value, id: current.id, depends_on: [...value.depends_on] as string[], settings: value.settings, position: (value.position ?? current.position) as WorkflowNode['position'], when: (value.when ?? current.when) as WorkflowNode['when'] } as WorkflowNode
  const graph = new Map(all.map(item => [item.id, item.id === current.id ? next.depends_on : item.depends_on]))
  const active = new Set<string>(), completed = new Set<string>()
  const visit = (id: string): boolean => {
    if (active.has(id)) return true
    if (completed.has(id)) return false
    active.add(id)
    for (const dep of graph.get(id) ?? []) if (visit(dep)) return true
    active.delete(id)
    completed.add(id)
    return false
  }
  if ([...graph.keys()].some(visit)) throw Error('Cyclic dependency detected.')
  return next
}

export function WorkflowNodeInspector({ node, nodes, label, status, result, working, onSave, onExecute, onOpen, onEditingChange }: Props) {
  const [section, setSection] = useState<Section>('overview')
  const [drafts, setDrafts] = useState<Record<string, Draft>>({})
  const [query, setQuery] = useState('')
  const textarea = useRef<HTMLTextAreaElement>(null)
  const id = node?.id ?? ''
  const draft = drafts[id]
  const actual = node ? serialize(node) : ''
  const editing = draft?.editing === true
  const stale = editing && draft.base !== actual
  const value = editing ? draft.text : actual
  const setDraft = (update: (previous: Draft) => Draft) => {
    if (!node) return
    setDrafts(previous => ({ ...previous, [id]: update(previous[id] ?? { text: actual, base: actual, editing: false, feedback: '' }) }))
  }
  const numberOfMatches = useMemo(() => {
    const needle = query.trim().toLowerCase()
    return needle ? value.toLowerCase().split(needle).length - 1 : 0
  }, [value, query])
  const [copied, setCopied] = useState(false)

  useEffect(() => { onEditingChange?.(Object.values(drafts).some(item => item.editing && item.text !== item.base)) }, [drafts, onEditingChange])
  useEffect(() => { setCopied(false); setQuery('') }, [id])

  const begin = (incoming?: string) => {
    setDraft(() => ({ text: incoming ?? actual, base: actual, editing: true, feedback: '' }))
    setSection('json')
  }
  const verify = () => {
    if (!node) return null
    try {
      const candidate = validateNode(value, node, nodes)
      setDraft(previous => ({ ...previous, feedback: 'Valid Node JSON. Ready to apply.' }))
      return candidate
    } catch (error) {
      setDraft(previous => ({ ...previous, feedback: error instanceof Error ? error.message : String(error) }))
      return null
    }
  }
  const apply = () => {
    if (!node || !editing || working) return
    if (stale) { setDraft(previous => ({ ...previous, feedback: 'This node changed on the canvas. Copy your draft before resetting it.' })); return }
    const candidate = verify()
    if (!candidate) return
    if (JSON.stringify(candidate) === JSON.stringify(node)) {
      setDraft(() => ({ text: actual, base: actual, editing: false, feedback: 'No changes to apply.' }))
      return
    }
    onSave(candidate)
    setDraft(() => ({ text: serialize(candidate), base: serialize(candidate), editing: false, feedback: 'Node JSON applied. Other nodes were not modified.' }))
  }
  const cancel = () => {
    if (editing && draft.text !== draft.base && !window.confirm('Discard un-applied Node JSON changes?')) return
    setDraft(() => ({ text: actual, base: actual, editing: false, feedback: '' }))
  }
  const copy = async () => {
    try { await navigator.clipboard.writeText(value); setCopied(true); setDraft(previous => ({ ...previous, feedback: 'Node JSON copied.' })) }
    catch { setDraft(previous => ({ ...previous, feedback: 'Clipboard unavailable. Select and press Ctrl+C.' })) }
  }
  const paste = async () => {
    try {
      const text = await navigator.clipboard.readText()
      if (!text.trim()) throw Error('Clipboard is empty.')
      let normalized = text
      try { normalized = JSON.stringify(JSON.parse(text), null, 2) } catch { /* Allow correction in editor */ }
      if (!editing) begin(normalized)
      else setDraft(previous => ({ ...previous, text: normalized, feedback: 'Pasted. Validate before applying.' }))
    } catch (error) { setDraft(previous => ({ ...previous, feedback: error instanceof Error ? error.message : 'Clipboard unavailable.' })) }
  }
  const exportJson = () => {
    if (!node) return
    const url = URL.createObjectURL(new Blob([value], { type: 'application/json;charset=utf-8' }))
    const a = document.createElement('a')
    a.href = url
    a.download = `${id.replace(/[^a-z0-9_-]/gi, '-')}-node.json`
    document.body.appendChild(a); a.click(); a.remove()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  }
  const findNext = () => {
    const input = textarea.current
    const needle = query.trim()
    if (!input || !needle) return
    let index = value.toLowerCase().indexOf(needle.toLowerCase(), input.selectionEnd)
    if (index < 0) index = value.toLowerCase().indexOf(needle.toLowerCase())
    if (index < 0) return
    input.focus(); input.setSelectionRange(index, index + needle.length)
    input.scrollTop = Math.max(0, value.slice(0, index).split('\n').length * 19 - input.clientHeight / 3)
  }

  if (!node) return <div className="flex flex-1 flex-col items-center justify-center gap-3 px-6 text-center text-gray-500"><WorkflowIcon size={32}/><p className="text-sm font-semibold">Select a node to inspect it</p><p className="text-xs">Click a node on the canvas.</p></div>

  return <div className="flex min-h-0 flex-1 flex-col">
    <div className="flex items-center gap-3 border-b border-gray-200 px-4 py-3 dark:border-gray-700">
      <WorkflowToolIcon type={node.type} size={30}/>
      <div className="min-w-0 flex-1"><div className="truncate text-sm font-semibold text-gray-900 dark:text-white">{label ?? node.type}</div><div className="truncate text-[11px] text-gray-500 dark:text-gray-400">{status ?? 'Not executed'} · {node.type}</div></div>
    </div>
    <div role="tablist" aria-label="Node inspector sections" className="flex gap-1 border-b border-gray-200 p-2 dark:border-gray-700">
      {([['overview','Overview',WorkflowIcon],['json','JSON Editor',Braces],['execution','Execution',Play]] as const).map(([key, text, Icon]) =>
        <button key={key} role="tab" aria-selected={section === key} onClick={() => setSection(key)} className={`inline-flex items-center gap-1.5 rounded-lg px-2.5 py-2 text-[11px] font-semibold ${section === key ? 'bg-violet-50 text-violet-700 dark:bg-violet-950/40 dark:text-violet-300' : 'text-gray-500 hover:bg-gray-100 dark:hover:bg-gray-800'}`}><Icon size={14}/>{text}{key === 'json' && editing && <span className="size-1.5 rounded-full bg-amber-500"/>}</button>
      )}
    </div>
    {section === 'overview' && <div className="min-h-0 flex-1 space-y-3 overflow-auto p-4 text-xs dark:text-gray-200">
      <div className="grid grid-cols-2 gap-2">{([['Node ID',node.id],['Type',node.type],['Dependencies',String(node.depends_on.length)],['Downstream',String(nodes.filter(n => n.depends_on.includes(node.id)).length)],['Condition',node.when ?? 'always'],['Position',`${Math.round(node.position?.x ?? 0)}, ${Math.round(node.position?.y ?? 0)}`]] as const).map(([name,v]) => <div key={name} className="min-w-0 rounded-lg border border-gray-200 p-3 dark:border-gray-700"><div className="text-[10px] text-gray-500">{name}</div><div title={v} className="mt-1 truncate font-mono font-semibold">{v}</div></div>)}</div>
      <div className="flex gap-2"><button disabled={working} onClick={() => onExecute(node.id)} className="flex items-center gap-2 rounded-lg border border-gray-200 px-3 py-2 font-semibold disabled:opacity-40 dark:border-gray-700"><Play size={14}/>Execute step</button><button disabled={!onOpen} onClick={() => onOpen?.(node.id)} className="flex items-center gap-2 rounded-lg border border-gray-200 px-3 py-2 font-semibold disabled:opacity-40 dark:border-gray-700"><ExternalLink size={14}/>Open editor</button></div>
      <div className="font-semibold">Dependencies</div><div className="break-all rounded-lg border border-gray-200 p-3 font-mono text-[11px] dark:border-gray-700">{node.depends_on.join(', ') || 'None'}</div>
      <div className="font-semibold">Settings preview</div><pre className="max-h-72 overflow-auto rounded-lg border border-gray-200 bg-gray-50 p-3 font-mono text-[11px] dark:border-gray-700 dark:bg-gray-900">{JSON.stringify(node.settings, null, 2)}</pre>
      <button onClick={() => begin()} disabled={working} className="flex items-center gap-2 rounded-lg bg-violet-50 px-3 py-2 font-semibold text-violet-700 disabled:opacity-40"><Pencil size={14}/>Edit complete Node JSON</button>
    </div>}
    {section === 'execution' && <div className="min-h-0 flex-1 space-y-3 overflow-auto p-4 text-xs dark:text-gray-200"><div><span className="text-gray-500">Status:</span> <strong>{status ?? 'Not executed'}</strong></div><button onClick={() => onExecute(node.id)} disabled={working} className="flex items-center gap-2 rounded-lg border border-gray-200 px-3 py-2 font-semibold disabled:opacity-40 dark:border-gray-700"><Play size={14}/>Execute step</button><div className="font-semibold">Latest execution result</div><pre className="max-h-[60vh] overflow-auto rounded-lg border border-gray-200 bg-gray-50 p-3 font-mono text-[11px] dark:border-gray-700 dark:bg-gray-900">{result === undefined ? 'No execution result available.' : JSON.stringify(result, null, 2)}</pre></div>}
    {section === 'json' && <div className="flex min-h-0 flex-1 flex-col gap-2 p-3">
      <div className="flex items-center justify-between gap-2"><span className="text-[10px] text-gray-500">Full Node Definition · {(value.length / 1024).toFixed(1)} KB</span><button disabled={working || editing} onClick={() => begin()} className="flex items-center gap-1 rounded-lg bg-violet-50 px-3 py-2 text-xs font-semibold text-violet-700 disabled:opacity-40"><Pencil size={13}/>{editing ? 'Editing' : 'Edit JSON'}</button></div>
      <div className="flex gap-2">{([[copied ? Check : Copy,'Copy',copy],[ClipboardPaste,'Paste',paste],[Download,'Export',exportJson]] as const).map(([Icon,name,action]) => <button key={name} onClick={() => void action()} className="flex min-w-0 flex-1 items-center justify-center gap-1.5 rounded-lg border border-gray-200 px-2 py-2 text-xs dark:border-gray-700"><Icon size={14}/>{name}</button>)}</div>
      <div className="flex gap-2"><label className="flex min-w-0 flex-1 items-center gap-2 rounded-lg border border-gray-200 px-3 py-2 dark:border-gray-700"><Search size={14} className="text-gray-500"/><input value={query} onChange={e => setQuery(e.target.value)} onKeyDown={e => { if (e.key === 'Enter') { e.preventDefault(); findNext() } }} placeholder="Find in Node JSON..." className="min-w-0 flex-1 bg-transparent text-xs outline-none dark:text-white"/></label><button onClick={findNext} disabled={!numberOfMatches} className="rounded-lg border border-gray-200 px-3 disabled:opacity-30 dark:border-gray-700"><ChevronRight size={16}/></button>{query && <span className="self-center text-xs text-gray-500">{numberOfMatches}</span>}</div>
      {stale && <div className="rounded-lg bg-amber-50 p-2 text-xs text-amber-700">Node changed while editing. Copy your draft before resetting.</div>}
      <textarea ref={textarea} readOnly={!editing} spellCheck={false} value={value} onChange={e => setDraft(previous => ({ ...previous, text: e.target.value, feedback: '' }))} className="min-h-0 flex-1 resize-none rounded-lg border border-gray-200 bg-gray-50 p-3 font-mono text-[11px] leading-[19px] text-gray-800 outline-none focus:border-violet-400 dark:border-gray-700 dark:bg-gray-900 dark:text-gray-200"/>
      {editing && <div className="flex flex-wrap items-center justify-end gap-2"><button onClick={() => { try { setDraft(p => ({ ...p, text: JSON.stringify(JSON.parse(p.text), null, 2), feedback: '' })) } catch { setDraft(p => ({ ...p, feedback: 'Invalid JSON; cannot format.' })) } }} className="mr-auto text-xs text-gray-500">Format</button><button onClick={() => { if (draft.text !== actual && !window.confirm('Reset draft to current node?')) return; setDraft(() => ({ text: actual, base: actual, editing: true, feedback: '' })) }} className="flex items-center gap-1 text-xs text-gray-500"><RotateCcw size={12}/>Reset</button><button onClick={cancel} className="rounded-lg border border-gray-200 px-3 py-2 text-xs dark:border-gray-700">Cancel</button><button onClick={() => { verify() }} className="rounded-lg border border-violet-200 px-3 py-2 text-xs font-semibold text-violet-700">Validate</button><button disabled={working || stale} onClick={apply} className="rounded-lg bg-violet-600 px-3 py-2 text-xs font-semibold text-white disabled:opacity-40">Apply Node JSON</button></div>}
      <p role="status" className="shrink-0 break-words text-[11px] text-gray-500 dark:text-gray-400">{draft?.feedback || 'This editor changes only the selected node. Workflow JSON is managed separately.'}</p>
    </div>}
  </div>
}
