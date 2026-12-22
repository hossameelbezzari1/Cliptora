import type { WorkflowNode } from '../workflowTypes'

type Point = { x: number; y: number }
type Size = { width: number; height: number }
type Rect = Point & Size
export type LayoutMode = 'adaptive' | 'horizontal' | 'vertical' | 'hierarchical' | 'serpentine' | 'compact' | 'preserve'
export type LayoutObstacle = Rect
export type TidyOptions = {
  sizes?: Record<string, Size>
  viewportWidth?: number
  viewportHeight?: number
  mode?: LayoutMode
  horizontalGap?: number
  verticalGap?: number
  selectedIds?: readonly string[]
  frameId?: string
  obstacles?: readonly LayoutObstacle[]
  preserveFrames?: boolean
  stability?: number
}
const PAD = 90
const FRAME = '__cliptora_ui_frame_id'
const frameOf = (n: WorkflowNode): string => typeof n.settings[FRAME] === 'string' ? String(n.settings[FRAME]) : ''
const finite = (v: number | undefined, fallback: number, min = 1, max = 100000): number => typeof v === 'number' && Number.isFinite(v) ? Math.min(max, Math.max(min, v)) : fallback
const measuredSize = (id: string, options: TidyOptions): Size => ({ width: finite(options.sizes?.[id]?.width, 190), height: finite(options.sizes?.[id]?.height, 196) })
type CandidateMode = Exclude<LayoutMode, 'adaptive' | 'preserve'>
const PIN = '__cliptora_ui_pinned'
const TARGET = '__cliptora_ui_target_handles'
const SOURCE = '__cliptora_ui_source_handles'
const agentPorts = ['chat_model', 'memory', 'tool']
const browserPorts = ['browser-session', 'browser-tabs', 'browser-commands', 'browser-recovery']
const record = (v: unknown): Record<string, unknown> => v && typeof v === 'object' && !Array.isArray(v) ? v as Record<string, unknown> : {}
const browser = (n: WorkflowNode) => ['browser.playwright', 'browser.extension'].includes(n.type)
const provider = (n: WorkflowNode) => n.type === 'ai.agent' || browser(n)
const pinned = (n: WorkflowNode) => n.settings[PIN] === true && !!n.position
const mean = (a: number[], fallback = 0) => a.length ? a.reduce((s, v) => s + v, 0) / a.length : fallback

function buildLayout(nodes: WorkflowNode[], options: TidyOptions, mode: CandidateMode, bandBias = 1, groupOwners?: Map<string, string>): WorkflowNode[] {
  const GAP_X = finite(options.horizontalGap, 100, 40, 600), GAP_Y = finite(options.verticalGap, 75, 40, 600)
  if (!nodes.length) return nodes
  const byId = new Map(nodes.map(n => [n.id, n]))
  const order = new Map(nodes.map((n, i) => [n.id, i]))
  const idx = (id: string) => order.get(id) ?? 0
  const size = (id: string): Size => measuredSize(id, options)
  const consumers = new Map<string, string[]>()
  for (const n of nodes) for (const d of n.depends_on) {
    if (byId.has(d)) consumers.set(d, [...(consumers.get(d) ?? []), n.id])
  }
  const port = (p: WorkflowNode, d: WorkflowNode): string | undefined => {
    const saved = record(p.settings[TARGET])[d.id]
    const allowed = browser(p) ? browserPorts : agentPorts
    if (typeof saved === 'string') return allowed.includes(saved) ? saved : undefined
    if (browser(p)) {
      if (/^pickle\.|session|cookie/i.test(d.type)) return 'browser-session'
      if (/inspector|live_preview|tab/i.test(d.type)) return 'browser-tabs'
      if (/recovery|verification|error_handler/i.test(d.type)) return 'browser-recovery'
      if (/^browser\./.test(d.type) && !browser(d)) return 'browser-commands'
    } else {
      if (d.type === 'ai.chat_model') return 'chat_model'
      if (/memory/i.test(d.type)) return 'memory'
      if (/^(browser|playwright|selenium|tools?|computer)[._-]|^ai[._-]tool/i.test(d.type) || /[._-](mouse|keyboard|handle|selector|click|scroll|screenshot)([._-]|$)/i.test(d.type)) return 'tool'
    }
    return undefined
  }
  // Only private resources may be grouped. Shared resources remain in the DAG.
  const owner = new Map<string, { id: string; port: string }>()
  for (const p of nodes.filter(provider)) {
    const candidates = new Map<string, string>()
    const collect = (id: string, hint: string) => {
      const n = byId.get(id)
      if (!n || n.id === p.id || provider(n) || candidates.has(id) || pinned(n) || frameOf(n) !== frameOf(p)) return
      candidates.set(id, hint)
      for (const dep of n.depends_on) {
        const d = byId.get(dep)
        const kind = d && port(p, d)
        if (kind) collect(dep, kind)
      }
    }
    for (const id of p.depends_on) {
      const d = byId.get(id), kind = d && port(p, d)
      if (kind) collect(id, kind)
    }
    let changed = true
    while (changed) {
      changed = false
      for (const id of [...candidates.keys()]) {
        if ((consumers.get(id) ?? []).some(c => c !== p.id && !candidates.has(c))) {
          candidates.delete(id); changed = true
        }
      }
    }
    for (const [id, kind] of candidates) if (!owner.has(id)) owner.set(id, { id: p.id, port: kind })
  }
  for (const [id, entry] of owner) groupOwners?.set(id, entry.id)
  const main = nodes.filter(n => !owner.has(n.id))
  const mainIds = new Set(main.map(n => n.id))
  const parents = new Map<string, string[]>(), children = new Map<string, string[]>()
  for (const n of main) parents.set(n.id, [])
  // A private resource with an external prerequisite induces a visual dependency.
  for (const n of nodes) {
    const target = owner.get(n.id)?.id ?? n.id
    for (const dep of n.depends_on) {
      const source = owner.get(dep)?.id ?? dep
      if (source === target || !mainIds.has(source) || !mainIds.has(target)) continue
      const ps = parents.get(target)!
      if (!ps.includes(source)) { ps.push(source); children.set(source, [...(children.get(source) ?? []), target]) }
    }
  }
  // Pack each provider and its resources as one measured block before placing the graph.
  const blocks = new Map<string, { size: Size; offsets: Map<string, Point> }>()
  for (const n of main) {
    const ns = size(n.id), offsets = new Map<string, Point>()
    const ports = browser(n) ? browserPorts : agentPorts
    const attached = nodes.filter(d => owner.get(d.id)?.id === n.id)
    const rows: WorkflowNode[][] = []
    const depthCache = new Map<string, number>()
    const resourceDepth = (id: string, seen = new Set<string>()): number => {
      if (depthCache.has(id)) return depthCache.get(id)!
      if (seen.has(id)) return 0
      const next = new Set(seen).add(id)
      const value = Math.max(0, ...(byId.get(id)?.depends_on ?? []).filter(d => owner.get(d)?.id === n.id).map(d => 1 + resourceDepth(d, next)))
      depthCache.set(id, value); return value
    }
    for (const p of ports) {
      const items = attached.filter(d => owner.get(d.id)?.port === p).sort((a, b) => resourceDepth(a.id) - resourceDepth(b.id) || idx(a.id) - idx(b.id))
      if (!items.length) continue
      const count = Math.max(1, Math.ceil(Math.sqrt(items.length)))
      for (let i = 0; i < items.length; i += count) rows.push(items.slice(i, i + count))
    }
    if (rows.length > 1 && attached.every(d => resourceDepth(d.id) === 0)) {
      const combined = rows.flat()
      const columns = Math.min(4, Math.max(2, Math.ceil(Math.sqrt(combined.length))))
      rows.splice(0, rows.length)
      for (let i = 0; i < combined.length; i += columns) rows.push(combined.slice(i, i + columns))
    }
    const rowWidth = (r: WorkflowNode[]) => r.reduce((s, d) => s + size(d.id).width, 0) + Math.max(0, r.length - 1) * GAP_Y
    const width = Math.max(ns.width, ...rows.map(rowWidth))
    offsets.set(n.id, { x: (width - ns.width) / 2, y: 0 })
    let y = ns.height
    for (const r of rows) {
      y += GAP_Y
      let x = (width - rowWidth(r)) / 2
      for (const d of r) { offsets.set(d.id, { x, y }); x += size(d.id).width + GAP_Y }
      y += Math.max(...r.map(d => size(d.id).height))
    }
    blocks.set(n.id, { size: { width, height: y }, offsets })
  }
  // Connected components are arranged independently.
  const components: string[][] = [], seen = new Set<string>()
  for (const n of main) {
    if (seen.has(n.id)) continue
    const part: string[] = [], queue = [n.id]; seen.add(n.id)
    while (queue.length) {
      const id = queue.shift()!; part.push(id)
      for (const v of [...(parents.get(id) ?? []), ...(children.get(id) ?? [])]) if (!seen.has(v)) { seen.add(v); queue.push(v) }
    }
    components.push(part)
  }
  components.sort((a, b) => b.length - a.length || idx(a[0]) - idx(b[0]))
  const positions = new Map<string, Point>(), occupied: Rect[] = [...(options.obstacles ?? [])]
  for (const n of nodes) if (pinned(n)) { positions.set(n.id, n.position!); occupied.push({ ...n.position!, ...size(n.id) }) }
  const overlap = (a: Rect, b: Rect) => a.x < b.x + b.width + 32 && a.x + a.width + 32 > b.x && a.y < b.y + b.height + 32 && a.y + a.height + 32 > b.y
  const place = (id: string, x: number, y: number) => {
    const block = blocks.get(id)!, n = byId.get(id)!, anchor = block.offsets.get(id)!
    if (pinned(n)) { x = n.position!.x - anchor.x; y = n.position!.y - anchor.y }
    const members = [...block.offsets].filter(([key]) => !pinned(byId.get(key)!))
    while (members.some(([key, p]) => occupied.some(r => overlap({ x: x + p.x, y: y + p.y, ...size(key) }, r)))) {
      // Fixed parent cannot move: shift its resource shelf only.
      if (pinned(n)) {
        for (const [, p] of members) p.y += GAP_Y
      } else y += GAP_Y
    }
    for (const [key, p] of members) { const point = { x: x + p.x, y: y + p.y }; positions.set(key, point); occupied.push({ ...point, ...size(key) }) }
  }
  const aspect = Math.min(2.2, Math.max(1.15, (options.viewportWidth || 1200) / (options.viewportHeight || 750)))
  let shelfX = PAD, shelfY = PAD, shelfH = 0
  const totalArea = main.reduce((s, n) => { const b = blocks.get(n.id)!.size; return s + (b.width + GAP_X) * (b.height + GAP_Y) }, 0)
  const targetWidth = Math.max(850, Math.sqrt(totalArea * aspect))
  for (const part of components) {
    const depth = new Map<string, number>(), indegree = new Map(part.map(id => [id, (parents.get(id) ?? []).length]))
    const queue = part.filter(id => !indegree.get(id)).sort((a, b) => idx(a) - idx(b))
    while (queue.length) {
      const id = queue.shift()!, d = depth.get(id) ?? 0; depth.set(id, d)
      for (const c of children.get(id) ?? []) { depth.set(c, Math.max(depth.get(c) ?? 0, d + 1)); indegree.set(c, (indegree.get(c) ?? 1) - 1); if (!indegree.get(c)) queue.push(c) }
    }
    // Deterministic fallback for malformed cycles.
    for (const id of part) if ((indegree.get(id) ?? 0) > 0 || !depth.has(id)) depth.set(id, 0)
    const layers: string[][] = []
    for (const id of part) { const d = depth.get(id)!; (layers[d] ??= []).push(id) }
    const branchRank = (id: string) => { const n = byId.get(id)!; const h = record(n.settings[SOURCE]); return Object.values(h).includes('true') || String(n.when) === 'condition_true' ? -1 : Object.values(h).includes('false') || String(n.when) === 'condition_false' ? 1 : 0 }
    for (const l of layers) l.sort((a, b) => branchRank(a) - branchRank(b) || idx(a) - idx(b))
    // Barycentric sweeps reduce crossings without changing dependencies.
    for (let pass = 0; pass < 6; pass++) {
      const forward = pass % 2 === 0, seq = forward ? layers : [...layers].reverse()
      const ranks = new Map<string, number>(); for (const l of layers) l.forEach((id, i) => ranks.set(id, i - (l.length - 1) / 2))
      for (const l of seq) {
        const old = new Map(l.map((id, i) => [id, i])); l.sort((a, b) => {
          const neighbors = forward ? parents : children
          const score = (id: string) => mean((neighbors.get(id) ?? []).map(k => ranks.get(k) ?? 0), ranks.get(id) ?? 0)
          const sameParent = (parents.get(a) ?? []).some(p => (parents.get(b) ?? []).includes(p))
          return (sameParent ? branchRank(a) - branchRank(b) : 0) || score(a) - score(b) || (old.get(a)! - old.get(b)!)
        }); l.forEach((id, i) => ranks.set(id, i - (l.length - 1) / 2))
      }
    }
    const widths = layers.map(l => Math.max(...l.map(id => blocks.get(id)!.size.width)))
    // Find the longest executable path in this component (visual spine).
    const reach = new Map<string, number>()
    const successor = new Map<string, string>()
    for (const layer of [...layers].reverse()) for (const id of layer) {
      const next = (children.get(id) ?? []).filter(c => depth.get(c)! > depth.get(id)!)
        .sort((a, b) => (reach.get(b) ?? 0) - (reach.get(a) ?? 0) || idx(a) - idx(b))
      reach.set(id, next.length ? 1 + (reach.get(next[0]) ?? 0) : 0)
      if (next.length) successor.set(id, next[0])
    }
    const spine = new Set<string>()
    let cursor: string | undefined = [...part].sort((a, b) => (reach.get(b) ?? 0) - (reach.get(a) ?? 0) || idx(a) - idx(b))[0]
    while (cursor && !spine.has(cursor)) { spine.add(cursor); cursor = successor.get(cursor) }
    // A fold through an open split/merge region is expensive. A single
    // bridge between completed stages is preferred to cutting a branch.
    const cutCost = (boundary: number): number => {
      let count = 0, penalty = 0
      for (const id of part) for (const c of children.get(id) ?? []) {
        if (depth.get(id)! < boundary && depth.get(c)! >= boundary) {
          count++
          if ((children.get(id)?.length ?? 0) > 1 || (parents.get(c)?.length ?? 0) > 1) penalty += 4
          penalty += Math.max(0, depth.get(c)! - depth.get(id)! - 1) * .5
        }
      }
      return count === 0 ? 0 : count === 1 ? 1 + penalty : count * 5 + penalty
    }
    const bandWidth = (a: number, b: number) => widths.slice(a, b).reduce((sum, v) => sum + v, 0) + GAP_X * Math.max(0, b - a - 1)
    // Balance actual row widths with a bounded, branch-aware partition.
    const fullWidth = bandWidth(0, layers.length)
    const maxColumn = Math.max(...widths)
    const componentArea = part.reduce((sum, id) => { const b = blocks.get(id)!.size; return sum + (b.width + GAP_X) * (b.height + GAP_Y) }, 0)
    const ideal = Math.max(maxColumn, 850, Math.sqrt(componentArea * aspect) * bandBias)
    const rows = Math.min(layers.length, Math.max(1, Math.round((fullWidth + GAP_X) / (ideal + GAP_X))))
    const balancedWidth = (fullWidth + GAP_X) / rows - GAP_X
    const limit = Math.max(maxColumn, balancedWidth * 1.28 + GAP_X)
    const ends: number[] = []
    if (mode === 'horizontal' || mode === 'hierarchical') ends.push(layers.length)
    else if (mode === 'vertical') for (let i = 1; i <= layers.length; i++)ends.push(i)
    else {
      const count = layers.length
      const cuts = Array.from({ length: count + 1 }, (_, i) => cutCost(i))
      const costs = Array.from({ length: rows + 1 }, () => Array<number>(count + 1).fill(Infinity))
      const prev = Array.from({ length: rows + 1 }, () => Array<number>(count + 1).fill(-1))
      costs[0][0] = 0
      for (let r = 1; r <= rows; r++)for (let b = r; b <= count; b++)for (let a = r - 1; a < b; a++) {
        const w = bandWidth(a, b), deviation = (w - balancedWidth) / Math.max(1, balancedWidth)
        const overflow = Math.max(0, (w - limit) / Math.max(1, limit))
        const value = costs[r - 1][a] + deviation * deviation * 180 + overflow * overflow * 1200 + (a ? cuts[a] * 1.5 : 0)
        if (value < costs[r][b]) { costs[r][b] = value; prev[r][b] = a }
      }
      let b = count
      for (let r = rows; r > 0; r--) { ends.unshift(b); b = prev[r][b] }
    }
    let componentW = 0, componentH = 0, start = 0
    const local = new Map<string, Point>()
    for (const end of ends) {
      let x = 0
      const band = Array.from({ length: end - start }, (_, i) => start + i)
      // Align the spine by the main card center, not the full provider shelf.
      const columnData = band.map(i => {
        const l = layers[i], pivot = l.find(id => spine.has(id))
        let y = 0, anchor = 0
        for (const id of l) {
          const b = blocks.get(id)!
          if (id === pivot) anchor = y + b.offsets.get(id)!.y + size(id).height / 2
          y += b.size.height + GAP_Y
        }
        const h = Math.max(0, y - GAP_Y)
        return { i, anchor: pivot ? anchor : h / 2, h }
      })
      const baseline = Math.max(...columnData.map(c => c.anchor)), bandH = Math.max(...columnData.map(c => baseline - c.anchor + c.h))
      for (const { i, anchor } of columnData) {
        let y = componentH + baseline - anchor
        for (const id of layers[i]) { const b = blocks.get(id)!; local.set(id, { x: x + (widths[i] - b.size.width) / 2, y }); y += b.size.height + GAP_Y }
        x += widths[i] + GAP_X
      }
      componentW = Math.max(componentW, x - GAP_X); componentH += bandH + GAP_Y * 3; start = end
    }
    if (shelfX > PAD && shelfX + componentW > PAD + targetWidth) { shelfX = PAD; shelfY += shelfH + GAP_Y * 2; shelfH = 0 }
    for (const id of part) { const p = local.get(id)!; place(id, shelfX + p.x, shelfY + p.y) }
    shelfX += componentW + GAP_X * 2; shelfH = Math.max(shelfH, componentH)
  }
  return nodes.map(n => { const p = positions.get(n.id); return p && !pinned(n) ? { ...n, position: p } : n })
}

// Public API: pure, deterministic planning. No React state or storage side effects.
export type LayoutScore = { total: number; overlaps: number; crossings: number; edgeObstructions: number; wireLength: number; area: number; aspect: number; movement: number; frameSeparation: number }
export type LayoutCandidate = { mode: LayoutMode; nodes: WorkflowNode[]; score: LayoutScore }
export type LayoutPlan = { nodes: WorkflowNode[]; chosen: LayoutCandidate; candidates: LayoutCandidate[] }
const pointOf = (n: WorkflowNode): Point => ({ x: Number.isFinite(n.position?.x) ? n.position!.x : PAD, y: Number.isFinite(n.position?.y) ? n.position!.y : PAD })
const bounds = (rs: readonly Rect[]): Rect => {
  if (!rs.length) return { x: 0, y: 0, width: 0, height: 0 }
  const x = Math.min(...rs.map(r => r.x)), y = Math.min(...rs.map(r => r.y))
  return { x, y, width: Math.max(...rs.map(r => r.x + r.width)) - x, height: Math.max(...rs.map(r => r.y + r.height)) - y }
}
const intersects = (a: Rect, b: Rect, gap = 0): boolean => a.x < b.x + b.width + gap && a.x + a.width + gap > b.x && a.y < b.y + b.height + gap && a.y + a.height + gap > b.y
const rectOf = (n: WorkflowNode, o: TidyOptions): Rect => ({ ...pointOf(n), ...measuredSize(n.id, o) })
const cross = (a: Point, b: Point, c: Point) => (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x)
const crosses = (a: Point, b: Point, c: Point, d: Point): boolean => cross(a, b, c) * cross(a, b, d) < -1e-8 && cross(c, d, a) * cross(c, d, b) < -1e-8
const distance = (a: Point, b: Point): number => Math.hypot(a.x - b.x, a.y - b.y)
function segmentHits(a: Point, b: Point, r: Rect): boolean {
  // Liang–Barsky clipping: includes contact with the rectangle boundary.
  let lo = 0, hi = 1
  const dx = b.x - a.x, dy = b.y - a.y
  for (const [p, q] of [[-dx, a.x - r.x], [dx, r.x + r.width - a.x], [-dy, a.y - r.y], [dy, r.y + r.height - a.y]]) {
    if (Math.abs(p) < 1e-9) { if (q < 0) return false; continue }
    const t = q / p
    if (p < 0) lo = Math.max(lo, t); else hi = Math.min(hi, t)
    if (lo > hi) return false
  }
  return true
}
function fixedIds(nodes: WorkflowNode[], o: TidyOptions): Set<string> {
  const selected = o.selectedIds ? new Set(o.selectedIds) : null
  const fixed = new Set(nodes.filter(n => pinned(n) || (selected !== null && !selected.has(n.id)) || (o.frameId !== undefined && frameOf(n) !== o.frameId)).map(n => n.id))
  if (o.preserveFrames !== false) {
    const frames = new Set(nodes.filter(n => fixed.has(n.id)).map(frameOf).filter(Boolean))
    // A partially fixed frame is frozen as a whole rather than tearing it apart.
    for (const n of nodes) if (frames.has(frameOf(n))) fixed.add(n.id)
  }
  return fixed
}
function obstaclesOf(o: TidyOptions): Rect[] { return (o.obstacles ?? []).filter(r => [r.x, r.y, r.width, r.height].every(Number.isFinite) && r.width > 0 && r.height > 0).map(r => ({ ...r })) }

/** Keep frames intact and pack the resulting groups around fixed nodes/notes. */
function packFrames(original: WorkflowNode[], candidate: WorkflowNode[], o: TidyOptions, fixed: Set<string>, owners: Map<string, string>): WorkflowNode[] {
  const old = new Map(original.map(n => [n.id, n])), next = new Map(candidate.map(n => [n.id, n]))
  const groups = new Map<string, WorkflowNode[]>()
  for (const n of original) { const f = o.preserveFrames === false ? '' : frameOf(n); const parent = owners.get(n.id); const anchor = parent && !fixed.has(parent) ? parent : n.id; const key = f ? 'frame:' + f : 'node:' + anchor; groups.set(key, [...(groups.get(key) ?? []), n]) }
  const occupied = obstaclesOf(o)
  const result = new Map<string, Point>()
  const gap = 32
  const groupRect = (items: WorkflowNode[], positions: Map<string, Point>): Rect => {
    const b = bounds(items.map(n => ({ ...positions.get(n.id)!, ...measuredSize(n.id, o) })))
    if (o.preserveFrames !== false && frameOf(items[0])) return { x: b.x - 48, y: b.y - 70, width: b.width + 96, height: b.height + 116 }
    return b
  }
  const movable: { items: WorkflowNode[]; positions: Map<string, Point>; box: Rect }[] = []
  for (const items of groups.values()) {
    if (items.some(n => fixed.has(n.id))) { const ps = new Map(items.map(n => [n.id, pointOf(n)])); for (const [id, p] of ps) result.set(id, p); occupied.push(groupRect(items, ps)); continue }
    let ps = new Map(items.map(n => [n.id, pointOf(next.get(n.id) ?? n)]))
    if (items.length > 1 && frameOf(items[0]) && o.preserveFrames !== false && o.mode !== 'preserve') {
      // Re-layout each frame internally with the same engine; retain its proposed anchor.
      const anchor = bounds(items.map(n => rectOf(next.get(n.id) ?? n, o)))
      const ids = new Set(items.map(n => n.id))
      const local = buildLayout(items.map(n => ({ ...n, depends_on: n.depends_on.filter(id => ids.has(id)) })), { ...o, obstacles: [], selectedIds: undefined, frameId: undefined }, 'compact')
      const b = bounds(local.map(n => rectOf(n, o)))
      ps = new Map(local.map(n => { const p = pointOf(n); return [n.id, { x: anchor.x + p.x - b.x, y: anchor.y + p.y - b.y }] }))
    }
    movable.push({ items, positions: ps, box: groupRect(items, ps) })
  }
  // Provider shelves are kept together when possible; larger frames placed first.
  movable.sort((a, b) => a.box.y - b.box.y || a.box.x - b.box.x)
  for (const g of movable) {
    const clear = (dx: number, dy: number) => occupied.every(r => !intersects({ ...g.box, x: g.box.x + dx, y: g.box.y + dy }, r, gap))
    let dx = 0, dy = 0
    if (!clear(0, 0)) {
      const candidates: Point[] = []
      for (const r of occupied) { candidates.push({ x: r.x + r.width + gap - g.box.x, y: 0 }, { x: r.x - gap - g.box.width - g.box.x, y: 0 }, { x: 0, y: r.y + r.height + gap - g.box.y }, { x: 0, y: r.y - gap - g.box.height - g.box.y }) }
      candidates.sort((a, b) => Math.hypot(a.x, a.y) - Math.hypot(b.x, b.y))
      const found = candidates.find(p => clear(p.x, p.y))
      if (found) { dx = found.x; dy = found.y } else { dy = Math.max(g.box.y, ...occupied.map(r => r.y + r.height + gap)) - g.box.y }
    }
    for (const [id, p] of g.positions) result.set(id, { x: p.x + dx, y: p.y + dy })
    occupied.push({ ...g.box, x: g.box.x + dx, y: g.box.y + dy })
  }
  return original.map(n => { const p = result.get(n.id); return fixed.has(n.id) || !p ? old.get(n.id)! : { ...n, position: p } })
}

/** Sample the displayed cubic Bézier shape using estimated handle positions. */
function curvePoints(source: WorkflowNode, target: WorkflowNode, o: TidyOptions): Point[] {
  const sr = rectOf(source, o), tr = rectOf(target, o)
  const typed = record(target.settings[TARGET])[source.id]
  const ports = browser(target) ? browserPorts : agentPorts
  const portIndex = typeof typed === 'string' ? ports.indexOf(typed) : -1
  const branch = record(target.settings[SOURCE])[source.id]
  const a = { x: sr.x + sr.width, y: sr.y + sr.height * (branch === 'true' ? .35 : branch === 'false' ? .65 : .5) }
  const b = portIndex >= 0 ? { x: tr.x + tr.width * (portIndex + 1) / (ports.length + 1), y: tr.y + tr.height } : { x: tr.x, y: tr.y + tr.height / 2 }
  const offset = (d: number) => d >= 0 ? d * .5 : 25 * .34 * Math.sqrt(-d)
  const c = { x: a.x + offset(b.x - a.x), y: a.y }
  const d = portIndex >= 0 ? { x: b.x, y: b.y + offset(a.y - b.y) } : { x: b.x - offset(b.x - a.x), y: b.y }
  return Array.from({ length: 13 }, (_, i) => { const t = i / 12, u = 1 - t; return { x: u * u * u * a.x + 3 * u * u * t * c.x + 3 * u * t * t * d.x + t * t * t * b.x, y: u * u * u * a.y + 3 * u * u * t * c.y + 3 * u * t * t * d.y + t * t * t * b.y } })
}
const segments = (ps: Point[]): [Point, Point][] => ps.slice(1).map((p, i) => [ps[i], p])
/** Scores proposed coordinates with sampled curves, not center-to-center lines. */
export function scoreWorkflowLayout(nodes: WorkflowNode[], original: WorkflowNode[] = nodes, o: TidyOptions = {}): LayoutScore {
  const old = new Map(original.map(n => [n.id, n])), byId = new Map(nodes.map(n => [n.id, n])), rs = nodes.map(n => rectOf(n, o)), obstacles = obstaclesOf(o)
  let overlaps = 0, crossings = 0, edgeObstructions = 0, wireLength = 0, movement = 0, frameSeparation = 0, backward = 0
  for (let i = 0; i < rs.length; i++) { for (let j = i + 1; j < rs.length; j++)if (intersects(rs[i], rs[j], 8)) overlaps++; for (const r of obstacles) if (intersects(rs[i], r, 8)) overlaps++ }
  const edges: { source: string; target: string; parts: [Point, Point][]; box: Rect }[] = []
  for (const n of nodes) {
    movement += distance(pointOf(n), pointOf(old.get(n.id) ?? n))
    for (const id of new Set(n.depends_on)) {
      const source = byId.get(id); if (!source || id === n.id) continue
      const ps = curvePoints(source, n, o), parts = segments(ps)
      const box = bounds(ps.map(p => ({ ...p, width: .01, height: .01 })))
      edges.push({ source: id, target: n.id, parts, box })
      wireLength += parts.reduce((v, [a, b]) => v + distance(a, b), 0)
      const port = record(n.settings[TARGET])[id]
      if (![...agentPorts, ...browserPorts].includes(String(port)) && ps[12].x < ps[0].x - 10) backward++
    }
  }
  for (let i = 0; i < edges.length; i++) {
    const e = edges[i]
    for (let j = i + 1; j < edges.length; j++) {
      const f = edges[j]; if (e.source === f.source || e.source === f.target || e.target === f.source || e.target === f.target || !intersects(e.box, f.box, 1)) continue
      if (e.parts.some(([a, b]) => f.parts.some(([c, d]) => crosses(a, b, c, d)))) crossings++
    }
    const hit = (r: Rect) => intersects(e.box, r, 1) && e.parts.some(([a, b]) => segmentHits(a, b, r))
    for (let j = 0; j < nodes.length; j++)if (nodes[j].id !== e.source && nodes[j].id !== e.target && hit(rs[j])) edgeObstructions++
    for (const r of obstacles) if (hit(r)) edgeObstructions++
  }
  const frames = new Map<string, Rect[]>()
  for (const n of nodes) { const f = frameOf(n); if (f) frames.set(f, [...(frames.get(f) ?? []), rectOf(n, o)]) }
  for (const group of frames.values()) { const b = bounds(group); frameSeparation += Math.max(0, b.width * b.height - group.reduce((sum, r) => sum + r.width * r.height, 0)) }
  const b = bounds(rs), area = b.width * b.height, aspect = b.width / Math.max(1, b.height), desired = finite(o.viewportWidth, 1200) / finite(o.viewportHeight, 750)
  const unit = Math.max(1, nodes.length), baseArea = rs.reduce((sum, r) => sum + r.width * r.height, 0) || 1
  const excessiveWidth = Math.max(0, b.width / Math.max(850, Math.sqrt(baseArea * desired) * 2) - 1)
  const total = excessiveWidth * excessiveWidth * 1200 + overlaps * 100000 + crossings * 85 + edgeObstructions * 120 + backward * 45 + wireLength / 280 / unit * 18 + area / baseArea * 4 + Math.abs(Math.log(Math.max(.01, aspect) / desired)) * 35 + Math.max(0, Math.log(Math.max(1, aspect / desired / 2))) * 65 + movement / 280 / unit * finite(o.stability, 0.7, 0, 20) + frameSeparation / baseArea * 2
  return { total, overlaps, crossings, edgeObstructions, wireLength, area, aspect, movement, frameSeparation }
}

export function planWorkflowLayout(nodes: WorkflowNode[], options: TidyOptions = {}): LayoutPlan {
  const o = { ...options, obstacles: obstaclesOf(options) }, fixed = fixedIds(nodes, o)
  const effective = nodes.map(n => fixed.has(n.id) ? { ...n, position: pointOf(n), settings: { ...n.settings, [PIN]: true } } : n)
  const build = (mode: LayoutMode, bias = 1): LayoutCandidate => {
    const owners = new Map<string, string>()
    const raw = mode === 'preserve' ? effective : buildLayout(effective, o, mode === 'adaptive' ? 'serpentine' : mode, bias, owners)
    // Restore original settings, dependencies and pinned-node object identities.
    const arranged = packFrames(nodes, raw, o, fixed, owners)
    return { mode, nodes: arranged, score: scoreWorkflowLayout(arranged, nodes, o) }
  }
  const candidates: LayoutCandidate[] = []
  if (!nodes.length || fixed.size === nodes.length) { const chosen = { mode: o.mode ?? 'adaptive', nodes, score: scoreWorkflowLayout(nodes, nodes, o) }; return { nodes, chosen, candidates: [chosen] } }
  if (o.mode && o.mode !== 'adaptive') candidates.push(build(o.mode))
  else if (nodes.length <= 4 && nodes.filter(n => n.depends_on.length === 0).length === 1 && nodes.every(n => n.depends_on.length <= 1 && nodes.filter(c => c.depends_on.includes(n.id)).length <= 1) && !fixed.size && !o.obstacles.length) {
    candidates.push(build('horizontal'))
  } else {
    candidates.push(build('adaptive', 1))
    for (const bias of [.75, .9, 1.1, 1.25]) candidates.push(build('adaptive', bias))
    // Preserve is deliberately not an automatic candidate: a tidy action must tidy.
  }
  candidates.sort((a, b) => a.score.total - b.score.total)
  const chosen = candidates[0]
  return { nodes: chosen.nodes, chosen, candidates }
}

/** Drop-in entry point used by WorkflowCanvas.tsx. */
export function tidyWorkflowNodes(nodes: WorkflowNode[], options: TidyOptions = {}): WorkflowNode[] { return planWorkflowLayout(nodes, options).nodes }

export type LayoutSnapshot = Record<string, Point>
export const captureLayout = (nodes: WorkflowNode[]): LayoutSnapshot => Object.fromEntries(nodes.filter(n => n.position).map(n => [n.id, { ...n.position! }]))
export function restoreLayout(nodes: WorkflowNode[], snapshot: LayoutSnapshot): WorkflowNode[] { return nodes.map(n => snapshot[n.id] && !pinned(n) ? { ...n, position: { ...snapshot[n.id] } } : n) }
export function interpolateLayout(nodes: WorkflowNode[], from: LayoutSnapshot, to: LayoutSnapshot, progress: number): WorkflowNode[] {
  const t = Math.max(0, Math.min(1, Number.isFinite(progress) ? progress : 1)), e = 1 - Math.pow(1 - t, 3)
  return nodes.map(n => { const a = from[n.id] ?? pointOf(n), b = to[n.id]; return !b || pinned(n) ? n : { ...n, position: { x: a.x + (b.x - a.x) * e, y: a.y + (b.y - a.y) * e } } })
}

/** Orthogonal routes using actual handle coordinates and measured obstacles. */
export type LayoutRoute = { source: string; target: string; points: Point[]; obstructions: number }
export type RouteSide = 'left' | 'right' | 'top' | 'bottom'
export type RouteObstacle = Rect & { id: string }
const sideVector = (side: RouteSide): Point => side === 'left' ? { x: -1, y: 0 } : side === 'right' ? { x: 1, y: 0 } : side === 'top' ? { x: 0, y: -1 } : { x: 0, y: 1 }
export function routeWorkflowEdge(a: Point, b: Point, sourceSide: RouteSide, targetSide: RouteSide, rectangles: readonly Rect[]): { points: Point[]; obstructions: number } {
  const gap = 22, av = sideVector(sourceSide), bv = sideVector(targetSide)
  const u = { x: a.x + av.x * gap, y: a.y + av.y * gap }, v = { x: b.x + bv.x * gap, y: b.y + bv.y * gap }
  const obstacles = rectangles.map(r => ({ x: r.x - 10, y: r.y - 10, width: r.width + 20, height: r.height + 20 }))
  const xs = [(u.x + v.x) / 2, u.x, v.x, ...obstacles.flatMap(r => [r.x - 8, r.x + r.width + 8])]
  const ys = [(u.y + v.y) / 2, u.y, v.y, ...obstacles.flatMap(r => [r.y - 8, r.y + r.height + 8])]
  const candidates: Point[][] = []
  for (const x of xs) candidates.push([a, u, { x, y: u.y }, { x, y: v.y }, v, b])
  for (const y of ys) candidates.push([a, u, { x: u.x, y }, { x: v.x, y }, v, b])
  const clean = (ps: Point[]) => ps.filter((p, i) => !i || distance(p, ps[i - 1]) > 0.001)
  let best: Point[] = [], cost = Infinity, obstructions = 0
  for (const candidate of candidates) {
    const ps = clean(candidate); let hits = 0, length = 0, bends = 0
    for (let i = 1; i < ps.length; i++) {
      length += distance(ps[i - 1], ps[i]); for (const r of obstacles) if (segmentHits(ps[i - 1], ps[i], r)) hits++
      if (i > 1 && Math.abs(cross(ps[i - 2], ps[i - 1], ps[i])) > 0.001) bends++
    }
    // Penalize a reversal immediately after the source or before the target.
    const dot = (p: Point, q: Point, w: Point) => (q.x - p.x) * w.x + (q.y - p.y) * w.y
    const reversal = (ps.length > 3 && dot(u, ps[2], av) < 0 ? 1 : 0) + (ps.length > 3 && dot(v, ps[ps.length - 3], bv) < 0 ? 1 : 0)
    const value = hits * 100000 + reversal * 10000 + length + bends * 30
    if (value < cost) { best = ps; cost = value; obstructions = hits }
  }
  return { points: best, obstructions }
}
export function roundedWorkflowPath(points: readonly Point[], radius = 12): [string, number, number] {
  if (!points.length) return ['', 0, 0]
  let path = `M ${points[0].x} ${points[0].y}`, total = 0
  for (let i = 1; i < points.length; i++)total += distance(points[i - 1], points[i])
  let remaining = total / 2, label = points[0]
  for (let i = 1; i < points.length; i++) {
    const a = points[i - 1], b = points[i], len = distance(a, b)
    if (remaining >= 0 && remaining <= len && len) { label = { x: a.x + (b.x - a.x) * remaining / len, y: a.y + (b.y - a.y) * remaining / len }; remaining = -1 } else if (remaining >= 0) remaining -= len
    const c = points[i + 1]
    if (!c || !len || !distance(b, c) || Math.abs(cross(a, b, c)) < .001) { path += ` L ${b.x} ${b.y}`; continue }
    const r = Math.min(radius, len / 2, distance(b, c) / 2), d = distance(b, c)
    path += ` L ${b.x + (a.x - b.x) * r / len} ${b.y + (a.y - b.y) * r / len} Q ${b.x} ${b.y} ${b.x + (c.x - b.x) * r / d} ${b.y + (c.y - b.y) * r / d}`
  }
  return [path, label.x, label.y]
}
export function suggestLayoutRoutes(nodes: WorkflowNode[], o: TidyOptions = {}): LayoutRoute[] {
  const byId = new Map(nodes.map(n => [n.id, n])), routes: LayoutRoute[] = []
  for (const target of nodes) for (const id of new Set(target.depends_on)) {
    const source = byId.get(id); if (!source || source.id === target.id) continue
    const sr = rectOf(source, o), tr = rectOf(target, o)
    const result = routeWorkflowEdge({ x: sr.x + sr.width, y: sr.y + sr.height / 2 }, { x: tr.x, y: tr.y + tr.height / 2 }, 'right', 'left', [...nodes.filter(n => n.id !== id && n.id !== target.id).map(n => rectOf(n, o)), ...obstaclesOf(o)])
    routes.push({ source: id, target: target.id, ...result })
  }
  return routes
}
