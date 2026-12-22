import {
  Ban,
  Bell,
  CheckCheck,
  CircleHelp,
  Clock,
  Command,
  Edit3,
  ExternalLink,
  File,
  FileAudio,
  FileVideo,
  Forward,
  Heart,
  Info,
  Link2,
  List,
  Lock,
  LockOpen,
  LogIn,
  LogOut,
  MessageCircle,
  MousePointerClick,
  Pin,
  PinOff,
  Search,
  Settings,
  Smile,
  Terminal,
  Trash2,
  Upload,
  User,
  UserCheck,
  UserMinus,
  UserPlus,
  Users,
  Webhook,
} from 'lucide-react'


import {
  createContext,
  useContext,
  useMemo,
  useState,
  type ReactNode,
} from 'react'

import {
  ArrowLeftRight,
  AudioLines,
  AudioWaveform,
  BadgeCheck,
  Bot,
  BookOpen,
  BrainCircuit,
  Braces,
  CalendarClock,
  Camera,
  Captions,
  Clapperboard,
  Combine,
  Copy,
  Database,
  Download,
  FileText,
  FileUp,
  Film,
  FolderPlus,
  FolderSearch,
  FolderTree,
  FolderX,
  GitBranch,
  GitCompare,
  GitFork,
  GitMerge,
  Globe,
  Image,
  ImagePlus,
  Images,
  Keyboard,
  Layers3,
  ListChecks,
  ListTree,
  MessageSquareText,
  Mic,
  MicVocal,
  MonitorPlay,
  MousePointer2,
  Play,
  Power,
  RefreshCw,
  Repeat,
  ScanEye,
  ScanSearch,
  Scissors,
  Send,
  ShieldAlert,
  ShieldCheck,
  Shuffle,
  Sparkles,
  Split,
  Video,
  WandSparkles,
  Workflow,
  Zap,
  ZoomIn,
  type LucideIcon,
} from 'lucide-react'

import type {
  WorkflowCatalogItem,
  WorkflowNode,
} from '../workflowTypes'
import { GeminiBrandIcon } from './GeminiBrandIcon'

const icons: Record<string, LucideIcon> = {

  ban: Ban,
  bell: Bell,
  'check-check': CheckCheck,
  'circle-help': CircleHelp,
  clock: Clock,
  command: Command,
  'edit-3': Edit3,
  'external-link': ExternalLink,
  file: File,
  'file-audio': FileAudio,
  'file-video': FileVideo,
  forward: Forward,
  heart: Heart,
  info: Info,
  'link-2': Link2,
  list: List,
  lock: Lock,
  'lock-open': LockOpen,
  'log-in': LogIn,
  'log-out': LogOut,
  'message-circle': MessageCircle,
  'mouse-pointer-click': MousePointerClick,
  pin: Pin,
  'pin-off': PinOff,
  search: Search,
  settings: Settings,
  smile: Smile,
  terminal: Terminal,
  'trash-2': Trash2,
  upload: Upload,
  user: User,
  'user-check': UserCheck,
  'user-minus': UserMinus,
  'user-plus': UserPlus,
  users: Users,
  webhook: Webhook,
  'arrow-left-right': ArrowLeftRight,
  'audio-lines': AudioLines,
  'audio-waveform': AudioWaveform,
  'badge-check': BadgeCheck,
  bot: Bot,
  'book-open': BookOpen,
  'brain-circuit': BrainCircuit,
  braces: Braces,
  'calendar-clock': CalendarClock,
  camera: Camera,
  captions: Captions,
  clapperboard: Clapperboard,
  combine: Combine,
  copy: Copy,
  database: Database,
  download: Download,
  'file-text': FileText,
  'file-up': FileUp,
  film: Film,
  'folder-plus': FolderPlus,
  'folder-search': FolderSearch,
  'folder-tree': FolderTree,
  'folder-x': FolderX,
  'git-branch': GitBranch,
  'git-compare': GitCompare,
  'git-fork': GitFork,
  'git-merge': GitMerge,
  globe: Globe,
  image: Image,
  'image-plus': ImagePlus,
  images: Images,
  keyboard: Keyboard,
  'layers-3': Layers3,
  'list-checks': ListChecks,
  'list-tree': ListTree,
  'message-square-text': MessageSquareText,
  mic: Mic,
  'mic-vocal': MicVocal,
  'monitor-play': MonitorPlay,
  'mouse-pointer-2': MousePointer2,
  play: Play,
  power: Power,
  'refresh-cw': RefreshCw,
  repeat: Repeat,
  'scan-eye': ScanEye,
  'scan-search': ScanSearch,
  scissors: Scissors,
  send: Send,
  'shield-alert': ShieldAlert,
  'shield-check': ShieldCheck,
  shuffle: Shuffle,
  sparkles: Sparkles,
  split: Split,
  video: Video,
  'wand-sparkles': WandSparkles,
  workflow: Workflow,
  zap: Zap,
  'zoom-in': ZoomIn,
}

const brandFiles: Record<string, string> = {
  telegram: '/icons/nodes/telegram.webp',
  gemini: '/icons/nodes/gemini.svg',
  jais: '/icons/nodes/jais.svg',
  openai: '/icons/nodes/openai.svg',
  ollama: '/icons/nodes/ollama.svg',
  qwen: '/icons/nodes/qwen.svg',
  translategemma: '/icons/nodes/translategemma.svg',
  youtube: '/icons/nodes/youtube.png',
  tiktok: '/icons/nodes/tiktok.png',
  instagram: '/icons/nodes/instagram.png',
  facebook: '/icons/nodes/facebook.png',
   pickle: '/icons/nodes/pickle.png',
}

/**
 * CLIPTORA - Centralized Node Icon Colors
 *
 * Applies only to Lucide icons.
 * Brand logos, images and external SVG files remain unchanged.
 * No icon background is added.
 */

const NODE_ICON_COLORS: Record<string, string> = {
  'flow.if': '#16a34a',
  'flow.switch': '#059669',
  'flow.merge': '#0d9488',

  'audio.extract': '#ea580c',
  'audio.transcribe': '#d97706',

  'media.probe': '#7c3aed',
  'core.video_source': '#0284c7',

  'integration.http_request': '#2563eb',
  'data.json_extract': '#0f766e',

  'animation.storyboard': '#db2777',
  'animation.keyframes': '#c026d3',

  'ai.highlights': '#a21caf',
  'ai.summary': '#9333ea',
  'ai.agent': '#9333ea',
  'ai.chat_model': '#7c3aed',
  'ai.voice_director': '#d97706',

  'caption.generate': '#0891b2',
  'video.render': '#475569',
  'timeline.cut_plan': '#475569',

  'core.manual_trigger': '#d97706',
  'core.schedule_trigger': '#d97706',
}

const NODE_ICON_FAMILY_COLORS: Record<string, string> = {
  flow: '#16a34a',
  audio: '#ea580c',
  media: '#7c3aed',
  core: '#0284c7',
  integration: '#2563eb',
  data: '#0f766e',
  animation: '#c026d3',
  ai: '#8b5cf6',
  caption: '#0891b2',
  video: '#475569',
  timeline: '#64748b',
}

export function getNodeIconColor(type: string): string {
  return (
    NODE_ICON_COLORS[type] ??
    NODE_ICON_FAMILY_COLORS[type.split('.')[0]] ??
    '#475569'
  )
}

type Action = {
  id: string
  label?: string
  icon?: string
}

type Meta = {
  icon?: string
  family_icon?: string
  operation_icon?: string
  actions?: Action[]
}

type IconCatalog = {
  byType: Map<string, Meta>
  byNodeId: Map<string, WorkflowNode>
}

const Context = createContext<IconCatalog | null>(null)

export function NodeIconCatalogProvider({
  catalog,
  nodes,
  children,
}: {
  catalog: WorkflowCatalogItem[]
  nodes: WorkflowNode[]
  children: ReactNode
}) {
  const value = useMemo<IconCatalog>(() => {
    const byType = new Map<string, Meta>()

    for (const item of catalog) {
      const raw = Array.isArray(item.actions)
        ? (item.actions as unknown[])
        : []

      const actions = raw.flatMap((action): Action[] => {
        if (typeof action === 'string') {
          return [{
            id: action,
            label: item.action_capabilities?.[action]?.label,
          }]
        }

        if (!action || typeof action !== 'object') {
          return []
        }

        const data = action as Record<string, unknown>

        if (typeof data.id !== 'string') {
          return []
        }

        return [{
          id: data.id,
          label: typeof data.label === 'string'
            ? data.label
            : undefined,
          icon: typeof data.icon === 'string'
            ? data.icon
            : undefined,
        }]
      })

      byType.set(item.type, {
        icon: item.icon,
        family_icon: (
          item as WorkflowCatalogItem & {
            family_icon?: string
          }
        ).family_icon,
        operation_icon: (
          item as WorkflowCatalogItem & {
            operation_icon?: string
          }
        ).operation_icon,
        actions,
      })
    }

    return {
      byType,
      byNodeId: new Map(
        nodes.map(node => [node.id, node]),
      ),
    }
  }, [catalog, nodes])

  return (
    <Context.Provider value={value}>
      {children}
    </Context.Provider>
  )
}

/**
 * Resolve icon using the backend catalog.
 *
 * Order:
 * 1. Selected sub-node
 * 2. Parent operation icon
 * 3. Parent icon
 * 4. Family icon
 * 5. Generic workflow icon
 */
export function useNodeIcon(
  type: string,
  actionId?: string | null,
  nodeId?: string,
): string {
  const catalog = useContext(Context)
  const meta = catalog?.byType.get(type)

  const actualNode = nodeId
    ? catalog?.byNodeId.get(nodeId)
    : undefined

  const selectedAction = actionId ?? (
    typeof actualNode?.settings.action === 'string'
      ? actualNode.settings.action
      : typeof actualNode?.settings.operation === 'string'
        ? actualNode.settings.operation
        : null
  )

  return (
    meta?.actions?.find(
      action => action.id === selectedAction,
    )?.icon ||
    meta?.operation_icon ||
    meta?.icon ||
    meta?.family_icon ||
    'lucide:workflow'
  )
}

export function getActionIcon(
  meta: Meta,
  actionId?: string | null,
): string {
  return (
    meta.actions?.find(
      action => action.id === actionId,
    )?.icon ||
    meta.operation_icon ||
    meta.icon ||
    meta.family_icon ||
    'lucide:workflow'
  )
}

export function NodeIcon({
  icon = 'lucide:workflow',
  size = 24,
  className,
  title,
  color,
}: {
  icon?: string
  size?: number
  className?: string
  title?: string
  color?: string
}) {
  const [broken, setBroken] = useState(false)

  const safeSize = Number.isFinite(size)
    ? Math.max(12, Math.min(128, size))
    : 24

  const [prefix, name] = icon.split(':', 2)

  const asset = prefix === 'brand'
    ? brandFiles[name]
    : undefined

  if (asset && !broken) {
    return (
      <img
        src={asset}
        width={safeSize}
        height={safeSize}
        alt={title || `${name} icon`}
        className={className}
        style={{
          width: safeSize,
          height: safeSize,
          flexShrink: 0,
          objectFit: 'contain',
        }}
        onError={() => setBroken(true)}
      />
    )
  }

  if (prefix === 'brand' && name === 'gemini') {
    return (
      <GeminiBrandIcon
        size={safeSize}
        className={className}
      />
    )
  }

  const Icon = prefix === 'lucide'
    ? icons[name] ?? Workflow
    : Workflow

  return (
    <Icon
      size={safeSize}
      color={prefix === 'lucide' ? color : undefined}
      className={className}
      aria-label={title}
      aria-hidden={title ? undefined : true}
    />
  )
}

export function WorkflowNodeIcon({
  meta,
  actionId,
  size = 28,
  showActionBadge = false,
  className,
}: {
  meta: Meta
  actionId?: string | null
  size?: number
  showActionBadge?: boolean
  className?: string
}) {
  const main = meta.family_icon ||
    meta.icon ||
    'lucide:workflow'

  const sub = getActionIcon(meta, actionId)

  return (
    <span
      className={`relative inline-flex shrink-0 ${className ?? ''}`}
      style={{ width: size, height: size }}
    >
      <NodeIcon icon={main} size={size} />

      {showActionBadge && actionId && sub !== main && (
        <span className="absolute -bottom-1 -right-1 grid size-5 place-items-center">
          <NodeIcon icon={sub} size={14} />
        </span>
      )}
    </span>
  )
}


// ==================================================
// CLIPTORA - Global composite node icons
// ==================================================

type CompositeIconDefinition = {
  main: string
  operation?: string
  branded: boolean
}

type CompositeIconOptions = {
  type: string
  label?: string
  actionId?: string | null
  nodeId?: string
}

const BRAND_ALIASES: Record<string, string> = {
  telethon: 'telegram',
  chatgpt: 'openai',
  'google-gemini': 'gemini',
  'translate-gemma': 'translategemma',
  'you-tube': 'youtube',
  'tik-tok': 'tiktok',
}

function normalizeIconText(value: string): string {
  return value
    .replace(/([a-z])([A-Z])/g, '$1 $2')
    .replace(/[^a-zA-Z0-9]+/g, ' ')
    .toLowerCase()
    .trim()
}

export function resolveProviderBrand(
  label?: string,
): string | undefined {
  const normalized = (label ?? '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '')

  const aliases: Record<string, string> = {
    googlegemini: 'gemini',
    chatgpt: 'openai',
    telethon: 'telegram',
    qwenlocal: 'qwen',
    jaislocal: 'jais',
    translategemmalocal: 'translategemma',
  }

  const brand = aliases[normalized] ?? normalized

  return brandFiles[brand]
    ? `brand:${brand}`
    : undefined
}

function findBrandIcon(
  meta: Meta | undefined,
  type: string,
  label?: string,
): string | undefined {
  const candidates = [
    meta?.family_icon,
    meta?.icon,
    meta?.operation_icon,
  ]

  for (const candidate of candidates) {
    if (!candidate?.startsWith('brand:')) {
      continue
    }

    const name = candidate.slice(6)

    if (brandFiles[name]) {
      return candidate
    }
  }

  const text = ` ${normalizeIconText(
    `${type} ${label ?? ''}`,
  )} `

  const brands = Object.keys(brandFiles)
    .sort((a, b) => b.length - a.length)

  for (const brand of brands) {
    const normalized = normalizeIconText(brand)

    if (text.includes(` ${normalized} `)) {
      return `brand:${brand}`
    }
  }

  for (const [alias, brand] of Object.entries(BRAND_ALIASES)) {
    if (
      brandFiles[brand] &&
      text.includes(` ${normalizeIconText(alias)} `)
    ) {
      return `brand:${brand}`
    }
  }

  return undefined
}

function validOperationIcon(
  icon?: string,
): icon is string {
  if (!icon?.startsWith('lucide:')) {
    return false
  }

  const name = icon.slice(7)

  return Boolean(
    icons[name] &&
    name !== 'workflow',
  )
}

/**
 * Generic operation fallback.
 *
 * Used only when the catalog does not provide
 * a meaningful operation icon.
 */
function inferOperationIcon(
  value: string,
): string {
  const text = normalizeIconText(value)

  const rules: [RegExp, string][] = [
    // Specific operations
    [/unban|unrestrict|unlock/, 'lock-open'],
    [/ban|restrict|block/, 'ban'],
    [/approve.*join/, 'user-check'],
    [/decline.*join|reject.*join/, 'user-minus'],
    [/reaction/, 'smile'],
    [/edited.*message|edit.*message/, 'edit-3'],
    [/delete.*message/, 'trash-2'],
    [/send.*voice|voice|narration|speech|tts/, 'mic'],
    [/read.*message/, 'book-open'],
    [/send.*message/, 'send'],
    [/message.*trigger/, 'message-circle'],
    [/command.*trigger/, 'terminal'],
    [/get.*member/, 'users'],
    [/generate.*image/, 'image-plus'],
    [/analy[sz]e.*image/, 'scan-eye'],
    [/edit.*image/, 'edit-3'],
    [/classify|moderation|violation/, 'shield-check'],

    // Interactions
    [/callback|click/, 'mouse-pointer-2'],
    [/keyboard|command|terminal/, 'keyboard'],
    [/approve|accept|verify/, 'badge-check'],
    [/reject|decline/, 'shield-alert'],
    [/unban|unrestrict/, 'shield-check'],
    [/ban|restrict|block/, 'shield-alert'],
    [/reaction|like/, 'sparkles'],
    [/question|reply|message trigger/, 'message-square-text'],
    [/wait|schedule|delay/, 'calendar-clock'],
    [/menu|list|collect/, 'list-checks'],

    // File and media operations
    [/download/, 'download'],
    [/upload|publish/, 'file-up'],
    [/voice|narration|speech|tts/, 'mic'],
    [/audio|sound/, 'audio-lines'],
    [/subtitle|caption/, 'captions'],
    [/video|reel|movie|clip/, 'video'],
    [/photo|image|thumbnail/, 'image'],
    [/document|text|file/, 'file-text'],

    // AI operations
    [/translate|translation/, 'globe'],
    [/chat|conversation/, 'message-square-text'],
    [/agent|assistant/, 'bot'],
    [/model|embedding/, 'brain-circuit'],
    [/generate|summarize|summary/, 'sparkles'],

    // Messages
    [/delete|remove/, 'folder-x'],
    [/edit|update|modify/, 'file-text'],
    [/copy|duplicate/, 'copy'],
    [/send|forward/, 'send'],
    [/read|history/, 'book-open'],
    [/search|find|lookup/, 'scan-search'],

    // Browser operations
    [/navigate|url|website/, 'globe'],
    [/screenshot|capture/, 'camera'],
    [/reload|refresh/, 'refresh-cw'],
    [/connect|disconnect/, 'power'],
    [/session|cookie|credential/, 'shield-check'],

    // Data operations
    [/database|storage|pickle/, 'database'],
    [/json|parse|extract/, 'braces'],
    [/merge|combine/, 'combine'],
    [/split/, 'split'],
    [/compare/, 'git-compare'],
    [/switch|branch|condition/, 'git-branch'],
    [/loop|repeat/, 'repeat'],

    // Generic operations
    [/trigger|event|webhook/, 'zap'],
    [/execute|run|start/, 'play'],
  ]

  for (const [pattern, name] of rules) {
    if (pattern.test(text) && icons[name]) {
      return `lucide:${name}`
    }
  }

  return 'lucide:workflow'
}

/**
 * Resolve main icon and operation icon independently.
 * Keeps the provider brand separate from the operation.
 */
export function useCompositeNodeIcon({
  type,
  label,
  actionId,
  nodeId,
}: CompositeIconOptions): CompositeIconDefinition {
  const catalog = useContext(Context)

  const meta = catalog?.byType.get(type)

  const node = nodeId
    ? catalog?.byNodeId.get(nodeId)
    : undefined

  const selectedAction = actionId ?? (
    typeof node?.settings.action === 'string'
      ? node.settings.action
      : typeof node?.settings.operation === 'string'
        ? node.settings.operation
        : undefined
  )

  const action = meta?.actions?.find(
    entry => entry.id === selectedAction,
  )

  const brand = findBrandIcon(
    meta,
    type,
    label,
  )

  const operationCandidates = [
    action?.icon,
    meta?.operation_icon,
    meta?.icon,
  ]

  const explicitOperation =
    operationCandidates.find(validOperationIcon)

  const actionOperation = inferOperationIcon(
    [
      selectedAction,
      action?.label,
    ].filter(Boolean).join(' '),
  )

  const inferredOperation =
    actionOperation !== 'lucide:workflow'
      ? actionOperation
      : inferOperationIcon(
          [label, type].filter(Boolean).join(' '),
        )

  const operation =
    explicitOperation || inferredOperation

  const familyIcon =
    meta?.family_icon &&
    meta.family_icon !== 'lucide:workflow'
      ? meta.family_icon
      : undefined

  const main =
    brand ||
    familyIcon ||
    meta?.icon ||
    operation ||
    'lucide:workflow'

  return {
    main,
    operation: operation !== main
      ? operation
      : undefined,
    branded: Boolean(brand),
  }
}


// ==================================================
// Composite icon visual component
// ==================================================

export function CompositeNodeIcon({
  main,
  operation,
  size = 32,
  className = '',
  color,
  brandOnly = false,
}: {
  main: string
  operation?: string
  size?: number
  className?: string
  color?: string
  brandOnly?: boolean
}) {
  const safeSize = Number.isFinite(size)
    ? Math.max(12, Math.min(128, size))
    : 32

  const frameSize = Math.round(safeSize * 1.22)

  const badgeSize = Math.max(
    10,
    Math.round(safeSize * 0.65),
  )

  const badgeIconSize = Math.max(
    8,
    Math.round(badgeSize * 0.78),
  )

  const BadgeIcon = operation?.startsWith('lucide:')
    ? icons[operation.slice(7)] ?? Workflow
    : Workflow

  const showBadge = Boolean(
    !brandOnly &&
    operation &&
    operation !== main &&
    operation !== 'lucide:workflow',
  )

  return (
    <span
      aria-hidden="true"
      className={`
        relative inline-flex shrink-0
        items-center justify-center
        overflow-visible select-none
        ${className}
      `}
      style={{
        width: frameSize,
        height: frameSize,
      }}
    >
      <span
        className="
          absolute inset-0
          flex items-center justify-center
        "
        style={
          showBadge
            ? {
                transform: 'translate(-2px, -2px)',
              }
            : undefined
        }
      >
        <NodeIcon
          key={main}
          icon={main}
          size={safeSize}
          color={color}
          className="shrink-0 select-none"
        />
      </span>

      {showBadge && (
        <span
          className="
            pointer-events-none
            absolute z-10
            grid place-items-center

            rounded-[5px]

            border border-slate-300
            dark:border-slate-600

            bg-white
            dark:bg-[#1e293b]

            text-slate-700
            dark:text-slate-100
          "
          style={{
            width: badgeSize,
            height: badgeSize,
            right: -1,
            bottom: -1,
          }}
        >
          <BadgeIcon
            size={badgeIconSize}
            strokeWidth={2}
          />
        </span>
      )}
    </span>
  )
}
