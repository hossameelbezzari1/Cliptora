import {
  Bot,
  Clapperboard,
  FileJson2,
  FileText,
  GitFork,
  GitMerge,
  ListFilter,
  PanelsTopLeft,
  Scissors,
  Sparkles,
  Subtitles,
  WandSparkles,
} from 'lucide-react'

import { GeminiBrandIcon } from './icons/GeminiBrandIcon'
import type { WorkflowNodeUI } from './nodeTypes'

/**
 * Simple workflow node UI definitions that only declare a type and optional icon.
 * Nodes with custom Card, Parameters, Input, Output, or Settings components live
 * in `./nodes/<Name>.tsx` and are auto-discovered by `nodeRegistry.ts`.
 */
export const DEFAULT_NODE_UI_PLUGINS: WorkflowNodeUI[] = [
  { type: 'ai.chat_model', Icon: Bot },
  { type: 'ai.gemini', Icon: GeminiBrandIcon },
  { type: 'ai.highlights', Icon: Sparkles },
  { type: 'ai.jais_local' },
  { type: 'ai.ollama' },
  { type: 'ai.openai' },
  { type: 'ai.qwen_local' },
  { type: 'ai.summary', Icon: FileText },
  { type: 'ai.translategemma_local' },
  { type: 'animation.keyframes', Icon: WandSparkles },
  { type: 'animation.storyboard', Icon: PanelsTopLeft },
  { type: 'caption.generate', Icon: Subtitles },
  { type: 'data.filter', Icon: ListFilter },
  { type: 'flow.merge', Icon: GitMerge },
  { type: 'flow.switch', Icon: GitFork },
  { type: 'integration.http_request' },
  { type: 'timeline.cut_plan', Icon: Scissors },
  { type: 'transcript.import', Icon: FileJson2 },
  { type: 'video.render', Icon: Clapperboard },
]
