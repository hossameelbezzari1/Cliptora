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
} from './workflowTypes'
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


/**
 * Detect Telegram nodes independently from their family.
 * Supports core.telegram_*, telegram.*, integration.telegram_*,
 * and Telegram personal-account nodes.
 */
export function isTelegramNode(
  type: string,
  label?: string,
): boolean {
  return /(?:^|[._\s-])(telegram|telethon)(?:$|[._\s-])/i.test(
    `${type} ${label ?? ''}`,
  )
}

/**
 * Resolve the operation represented by the small badge.
 * Specific operations must precede generic operations.
 */
export function getTelegramOperationIcon(
  type: string,
  actionId?: string | null,
  label?: string,
  catalogIcon?: string,
): string {
  const key = `${actionId ?? ''} ${type} ${label ?? ''}`
    .replace(/[._-]+/g, ' ')
    .toLowerCase()
    .trim()

  const rules: [RegExp, string][] = [
    // Triggers
    [/callback/, 'mouse-pointer-click'],
    [/command.*trigger/, 'terminal'],
    [/edited.*message.*trigger/, 'edit-3'],
    [/media.*trigger/, 'image'],
    [/message.*trigger|telegram trigger/, 'message-circle'],

    // Membership
    [/approve.*join/, 'user-check'],
    [/decline.*join|reject.*join/, 'user-minus'],
    [/unban/, 'lock-open'],
    [/unrestrict/, 'lock-open'],
    [/restrict/, 'lock'],
    [/ban/, 'ban'],
    [/get.*chat.*member/, 'user'],
    [/get.*members|member.*count/, 'users'],
    [/invite|add.*member/, 'user-plus'],
    [/leave.*chat/, 'log-out'],
    [/join.*chat/, 'log-in'],

    // Interactions
    [/approve|reject|approval/, 'badge-check'],
    [/answer.*callback/, 'mouse-pointer-click'],
    [/inline.*keyboard|reply.*keyboard/, 'keyboard'],
    [/send.*menu|set.*menu/, 'list'],
    [/ask.*question/, 'circle-help'],
    [/collect.*input/, 'list-checks'],
    [/wait.*reply|wait.*message/, 'clock'],
    [/progress/, 'refresh-cw'],
    [/reaction/, 'smile'],

    // Messages
    [/unpin/, 'pin-off'],
    [/pin.*message/, 'pin'],
    [/delete.*message/, 'trash-2'],
    [/edit.*message/, 'edit-3'],
    [/forward/, 'forward'],
    [/copy.*message/, 'copy'],
    [/read.*message|history/, 'list'],
    [/search.*message/, 'search'],

    // Media
    [/download/, 'download'],
    [/get.*file.*info/, 'info'],
    [/upload/, 'upload'],
    [/voice/, 'mic'],
    [/audio/, 'audio-lines'],
    [/video/, 'video'],
    [/photo|image/, 'image'],
    [/document/, 'file-text'],
    [/media/, 'images'],
    [/file/, 'file'],

    // Bot management
    [/webhook/, 'webhook'],
    [/polling/, 'refresh-cw'],
    [/set.*command|delete.*command/, 'terminal'],
    [/description|set.*name/, 'edit-3'],
    [/chat.*action/, 'bell'],
    [/credential|session/, 'lock'],
    [/connect|disconnect/, 'link-2'],

    // General
    [/get.*chat/, 'users'],
    [/get.*me|profile/, 'user'],
    [/send.*message/, 'send'],
    [/send/, 'send'],
    [/trigger/, 'zap'],
    [/settings|config/, 'settings'],
  ]

  for (const [pattern, icon] of rules) {
    if (pattern.test(key)) {
      return `lucide:${icon}`
    }
  }

  if (
    catalogIcon?.startsWith('lucide:') &&
    catalogIcon !== 'lucide:workflow'
  ) {
    return catalogIcon
  }

  return 'lucide:zap'
}

/**
 * Telegram logo with a micro operation icon.
 */
export function TelegramNodeIcon({
  type,
  label,
  actionId,
  catalogIcon,
  size = 32,
  brandOnly = false,
}: {
  type: string
  label?: string
  actionId?: string | null
  catalogIcon?: string
  size?: number
  brandOnly?: boolean
}) {
  const safeSize = Number.isFinite(size)
    ? Math.max(12, Math.min(128, size))
    : 32

  const badgeSize = Math.max(
    10,
    Math.round(safeSize * 0.43),
  )

  const operationIcon = getTelegramOperationIcon(
    type,
    actionId,
    label,
    catalogIcon,
  )

  return (
    <span
      className="
        relative inline-flex shrink-0
        items-center justify-center
        overflow-visible select-none
      "
      style={{
        width: safeSize,
        height: safeSize,
      }}
      aria-hidden="true"
    >
      {/* Main Telegram logo */}
      <NodeIcon
        icon="brand:telegram"
        size={safeSize}
        className="select-none"
      />

      {/* Micro operation icon */}
      {!brandOnly && (
        <span
          className="
            pointer-events-none
            absolute z-10
            grid place-items-center
            rounded-full

            border border-sky-200
            dark:border-sky-800

            bg-white
            dark:bg-[#182230]

            text-sky-700
            dark:text-sky-300

            ring-1 ring-white
            dark:ring-[#182230]

            shadow-sm
          "
          style={{
            width: badgeSize,
            height: badgeSize,
            right: -Math.round(safeSize * 0.10),
            bottom: -Math.round(safeSize * 0.06),
          }}
        >
          <NodeIcon
            icon={operationIcon}
            size={Math.max(
              8,
              Math.round(badgeSize * 0.70),
            )}
            className="
              !h-[72%] !w-[72%]
              shrink-0
            "
          />
        </span>
      )}
    </span>
  )
}
