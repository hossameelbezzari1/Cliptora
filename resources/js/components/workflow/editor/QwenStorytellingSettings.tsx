import { useEffect, useMemo, useState } from 'react'
import { ChevronDown, Clapperboard } from 'lucide-react'
import { CodeEditor } from '../../ui/CodeEditor'
import type { WorkflowNodeParametersProps } from '../nodeTypes'

export const QWEN_STORYTELLING_SETTING_KEYS = new Set([
  'storytelling_style',
  'excitement_level',
  'suspense_level',
  'emotional_intensity',
  'narrative_pacing',
  'strong_opening_hook',
  'audience_retention',
  'strict_facts',
  'preserve_timing',
  'avoid_repetition',
  'cross_chunk_continuity',
  'spoiler_control',
  'custom_instructions',
  'few_shot_examples',
])

const defaults: Record<string, unknown> = {
  storytelling_style: 'cinematic',
  excitement_level: 85,
  suspense_level: 90,
  emotional_intensity: 70,
  narrative_pacing: 'dynamic',
  strong_opening_hook: true,
  audience_retention: true,
  strict_facts: true,
  preserve_timing: true,
  avoid_repetition: true,
  cross_chunk_continuity: true,
  spoiler_control: true,
  custom_instructions: '',
  few_shot_examples: [],
}

const styles = [
  'automatic', 'cinematic', 'action', 'thriller', 'mystery', 'horror',
  'drama', 'emotional', 'comedy', 'documentary', 'adventure', 'custom',
]

const pacing = ['automatic', 'dynamic', 'fast', 'balanced', 'measured', 'slow']

const booleanOptions = [
  ['strong_opening_hook', 'Strong Opening Hook'],
  ['audience_retention', 'Audience Retention Optimization'],
  ['strict_facts', 'Strict Factual Accuracy'],
  ['preserve_timing', 'Preserve Original Timing'],
  ['avoid_repetition', 'Avoid Repetition'],
  ['cross_chunk_continuity', 'Cross-Chunk Continuity'],
  ['spoiler_control', 'Spoiler Control'],
] as const

const selectClass =
  'min-h-11 w-full appearance-none rounded-xl border border-[#dedee1] bg-white px-3.5 py-2.5 pr-10 text-[13px] text-[#292929] outline-none transition focus:border-violet-500 focus:ring-2 focus:ring-violet-500/10 dark:border-[#414753] dark:bg-cl-dark-panel dark:text-white'

function labelize(value: string) {
  return value.replace(/_/g, ' ').replace(/\b\w/g, letter => letter.toUpperCase())
}

function valueOf(settings: Record<string, unknown>, key: string) {
  return settings[key] ?? defaults[key]
}

function Slider({
  label,
  setting,
  value,
  onChange,
}: {
  label: string
  setting: string
  value: number
  onChange: (key: string, value: unknown) => void
}) {
  return (
    <label className="block space-y-2.5">
      <span className="flex items-center justify-between gap-3 text-[13px] font-medium text-[#292929] dark:text-white">
        {label}
        <output className="min-w-10 rounded-lg bg-violet-50 px-2 py-1 text-center text-[12px] font-semibold text-violet-700 dark:bg-violet-500/15 dark:text-violet-200">
          {value}
        </output>
      </span>
      <input
        type="range"
        aria-label={label}
        min={0}
        max={100}
        step={1}
        value={value}
        onChange={event => onChange(setting, Number(event.target.value))}
        className="h-2 w-full cursor-pointer appearance-none rounded-full bg-[#e7e8ec] accent-violet-600 dark:bg-[#4a5260]"
      />
      <span className="flex justify-between text-[10px] text-[#929292] dark:text-[#aeb5c1]">
        <span>Subtle</span><span>Intense</span>
      </span>
    </label>
  )
}

function Switch({
  label,
  checked,
  onChange,
}: {
  label: string
  checked: boolean
  onChange: (value: boolean) => void
}) {
  return (
    <div className="flex min-h-10 items-center justify-between gap-4">
      <span className="text-[13px] text-[#353535] dark:text-[#f3f4f6]">{label}</span>
      <button
        type="button"
        role="switch"
        aria-label={label}
        aria-checked={checked}
        onClick={() => onChange(!checked)}
        className={`relative h-[26px] w-[48px] shrink-0 rounded-full transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-violet-500 ${checked ? 'bg-violet-600' : 'bg-[#d9dce2] dark:bg-[#596270]'}`}
      >
        <span className={`absolute left-[3px] top-[3px] size-5 rounded-full bg-white shadow-sm transition-transform ${checked ? 'translate-x-[22px]' : ''}`} />
      </button>
    </div>
  )
}

export function QwenStorytellingSettings({
  node,
  onChange,
}: Pick<WorkflowNodeParametersProps, 'node' | 'onChange'>) {
  const settings = node.settings
  const savedExamples = useMemo(
    () => JSON.stringify(
      Array.isArray(settings.few_shot_examples)
        ? settings.few_shot_examples
        : defaults.few_shot_examples,
      null,
      2,
    ),
    [settings.few_shot_examples],
  )
  const [examplesDraft, setExamplesDraft] = useState(savedExamples)
  const [examplesError, setExamplesError] = useState('')

  useEffect(() => setExamplesDraft(savedExamples), [savedExamples])

  const updateExamples = (draft: string) => {
    setExamplesDraft(draft)
    try {
      const parsed: unknown = JSON.parse(draft)
      if (!Array.isArray(parsed)) {
        setExamplesError('Examples must be a JSON array.')
        return
      }
      setExamplesError('')
      onChange('few_shot_examples', parsed)
    } catch {
      setExamplesError('Enter valid JSON. The last valid examples remain saved.')
    }
  }

  return (
    <details
      open
      className="group overflow-hidden rounded-2xl border border-violet-200 bg-violet-50/35 shadow-[0_1px_2px_#00000008] dark:border-violet-500/30 dark:bg-violet-500/[0.07]"
      data-qwen-storytelling-settings
    >
      <summary className="flex cursor-pointer list-none items-center justify-between gap-3 px-4 py-3.5 [&::-webkit-details-marker]:hidden">
        <span className="flex min-w-0 items-center gap-2.5">
          <span className="grid size-8 shrink-0 place-items-center rounded-xl bg-violet-600 text-white">
            <Clapperboard size={17} />
          </span>
          <span>
            <span className="block text-[14px] font-semibold text-[#292929] dark:text-white">Storytelling</span>
            <span className="block text-[11px] text-[#777] dark:text-[#b8bec7]">Controls the generated recap prompt</span>
          </span>
        </span>
        <ChevronDown size={17} className="text-[#777] transition-transform group-open:rotate-180 dark:text-[#b8bec7]" />
      </summary>

      <div className="space-y-6 border-t border-violet-200/80 px-4 pb-5 pt-5 dark:border-violet-500/20">
        <label className="block space-y-2">
          <span className="text-[13px] font-medium text-[#292929] dark:text-white">Storytelling Style</span>
          <span className="relative block">
            <select
              aria-label="Storytelling Style"
              className={selectClass}
              value={String(valueOf(settings, 'storytelling_style'))}
              onChange={event => onChange('storytelling_style', event.target.value)}
            >
              {styles.map(style => <option key={style} value={style}>{labelize(style)}</option>)}
            </select>
            <ChevronDown size={16} className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-[#888]" />
          </span>
        </label>

        <div className="space-y-5 rounded-xl border border-white/80 bg-white/70 p-3.5 dark:border-[#414753] dark:bg-cl-dark-panel/70">
          <Slider label="Excitement Level" setting="excitement_level" value={Number(valueOf(settings, 'excitement_level'))} onChange={onChange} />
          <Slider label="Suspense Level" setting="suspense_level" value={Number(valueOf(settings, 'suspense_level'))} onChange={onChange} />
          <Slider label="Emotional Intensity" setting="emotional_intensity" value={Number(valueOf(settings, 'emotional_intensity'))} onChange={onChange} />
        </div>

        <label className="block space-y-2">
          <span className="text-[13px] font-medium text-[#292929] dark:text-white">Narrative Pacing</span>
          <span className="relative block">
            <select
              aria-label="Narrative Pacing"
              className={selectClass}
              value={String(valueOf(settings, 'narrative_pacing'))}
              onChange={event => onChange('narrative_pacing', event.target.value)}
            >
              {pacing.map(item => <option key={item} value={item}>{labelize(item)}</option>)}
            </select>
            <ChevronDown size={16} className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-[#888]" />
          </span>
        </label>

        <div className="divide-y divide-[#e8e8eb] rounded-xl border border-[#e2e2e5] bg-white px-3.5 dark:divide-[#414753] dark:border-[#414753] dark:bg-cl-dark-panel">
          {booleanOptions.map(([key, label]) => (
            <Switch
              key={key}
              label={label}
              checked={valueOf(settings, key) === true}
              onChange={value => onChange(key, value)}
            />
          ))}
        </div>

        <CodeEditor
          label="Custom Style Instructions"
          description="Additional tone and delivery guidance. Factual safeguards remain active."
          language="text"
          value={String(valueOf(settings, 'custom_instructions'))}
          onChange={value => onChange('custom_instructions', value)}
          placeholder="Describe a custom narration style..."
          minHeight={120}
          maxHeight={260}
          wordWrap
          showLanguageSelector={false}
          showLineNumbers={false}
          showLineNumbersToggle={false}
        />

        <div className="space-y-2">
          <CodeEditor
            label="Custom Few-Shot Examples"
            description="JSON array of style examples. They guide phrasing only and cannot add facts."
            language="json"
            value={examplesDraft}
            onChange={updateExamples}
            minHeight={150}
            maxHeight={320}
            wordWrap
            showLanguageSelector={false}
            showLineNumbers
            showLineNumbersToggle={false}
          />
          {examplesError && <p role="alert" className="text-[11px] text-red-600 dark:text-red-300">{examplesError}</p>}
        </div>
      </div>
    </details>
  )
}
