import { useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { Handle, Position, type NodeProps } from '@xyflow/react'
import { Activity, AudioWaveform, CheckCircle2, Copy, Download, Equal, Gauge, Mic2, Pencil, Play, Plus, RefreshCw, RotateCcw, Search, Settings2, SlidersHorizontal, Square, Trash2, Upload, Volume2, XCircle } from 'lucide-react'
import { api } from '../../../lib/api'
import { CodeEditor } from '../../ui/CodeEditor'
import type { WorkflowNodeOutputProps, WorkflowNodeParametersProps, WorkflowNodeUI } from '../nodeTypes'
import type { StudioFlowNode } from '../canvas/WorkflowNodeCard'
import { WorkflowQuickAddContext } from '../canvas/WorkflowNodeContexts'

type ProviderValues = { rate: number; pitch: number; volume: number; pause_after_ms: number }
type VoicePreset = ProviderValues & { id: string; name: string; emotion: string; enabled: boolean; built_in: boolean; provider_overrides: Record<string, ProviderValues> }
type Credential = { id: number; name: string; provider: string }

const EMOTIONS = ['neutral', 'calm', 'curious', 'mystery', 'suspense', 'fear', 'horror', 'shock', 'surprise', 'excitement', 'action', 'urgency', 'anger', 'sadness', 'emotional', 'dramatic', 'relief', 'hope', 'happiness', 'tension', 'betrayal', 'climax', 'resolution']
const BUILT_INS: VoicePreset[] = [
  ['neutral', 'Neutral', 'neutral', 0, 0, 0, 200], ['cinematic', 'Cinematic', 'dramatic', 5, -2, 3, 250],
  ['opening_hook', 'Opening Hook', 'excitement', 12, 4, 8, 350], ['mystery', 'Mystery', 'mystery', -8, -6, -3, 450],
  ['suspense', 'Suspense', 'suspense', -10, -8, 0, 500], ['action', 'Action', 'action', 20, 5, 10, 100],
  ['urgency', 'Urgency', 'urgency', 18, 3, 8, 100], ['surprise', 'Surprise', 'surprise', 8, 7, 8, 400],
  ['shock', 'Shock', 'shock', 12, 6, 8, 350], ['horror', 'Horror', 'horror', -8, -10, 0, 700],
  ['sadness', 'Sadness', 'sadness', -15, -5, -5, 600], ['emotional', 'Emotional', 'emotional', -8, -3, 0, 500],
  ['anger', 'Anger', 'anger', 8, 2, 8, 200], ['betrayal', 'Betrayal', 'betrayal', -5, -5, 2, 450],
  ['climax', 'Climax', 'climax', 15, 5, 10, 250], ['relief', 'Relief', 'relief', -5, 0, -2, 400],
  ['resolution', 'Resolution', 'resolution', -5, -3, 0, 500],
].map(([id, name, emotion, rate, pitch, volume, pause]) => ({ id: String(id), name: String(name), emotion: String(emotion), rate: Number(rate), pitch: Number(pitch), volume: Number(volume), pause_after_ms: Number(pause), enabled: true, built_in: true, provider_overrides: {} }))

const inputClass = 'min-h-10 w-full rounded-lg border border-[#dedee3] bg-white px-3 py-2 text-[12px] text-[#292929] outline-none focus:border-violet-500 focus:ring-2 focus:ring-violet-100 dark:border-[#414753] dark:bg-cl-dark-panel dark:text-[#f3f4f6] dark:focus:ring-violet-900/60'
const buttonClass = 'inline-flex min-h-9 items-center justify-center gap-1.5 rounded-lg border border-[#dedee3] bg-white px-3 text-[11px] font-medium text-[#444] transition hover:bg-[#f6f6f7] disabled:cursor-not-allowed disabled:opacity-40 dark:border-[#414753] dark:bg-cl-dark-panel dark:text-[#e5e7eb] dark:hover:bg-[#283244]'

function clonePreset(preset: VoicePreset): VoicePreset { return { ...preset, provider_overrides: structuredClone(preset.provider_overrides) } }
function safeNumber(value: unknown, fallback: number, min: number, max: number) { const number = Number(value); return Number.isFinite(number) ? Math.max(min, Math.min(max, number)) : fallback }
function normalizeProvider(value: unknown) { const provider = String(value ?? 'auto').trim().toLowerCase().replaceAll('_', '-'); return ({ edge: 'edge-tts', 'azure-tts': 'azure', polly: 'amazon-polly', 'openai-tts': 'openai' } as Record<string, string>)[provider] ?? provider }

function materializePresets(value: unknown): VoicePreset[] {
  const presets = BUILT_INS.map(clonePreset)
  if (!Array.isArray(value)) return presets
  for (const raw of value) {
    if (!raw || typeof raw !== 'object' || Array.isArray(raw)) continue
    const item = raw as Record<string, unknown>; const id = String(item.id ?? '').trim().toLowerCase()
    if (!/^[a-z][a-z0-9_-]{0,63}$/.test(id)) continue
    const index = presets.findIndex(preset => preset.id === id); const base = index >= 0 ? presets[index] : null
    const overrides: Record<string, ProviderValues> = {}
    if (item.provider_overrides && typeof item.provider_overrides === 'object' && !Array.isArray(item.provider_overrides)) {
      for (const [provider, values] of Object.entries(item.provider_overrides as Record<string, unknown>)) {
        if (!values || typeof values !== 'object' || Array.isArray(values)) continue
        const data = values as Record<string, unknown>
        overrides[normalizeProvider(provider)] = { rate: safeNumber(data.rate, base?.rate ?? 0, -80, 100), pitch: safeNumber(data.pitch, base?.pitch ?? 0, -100, 100), volume: safeNumber(data.volume, base?.volume ?? 0, -100, 100), pause_after_ms: safeNumber(data.pause_after_ms, base?.pause_after_ms ?? 200, 0, 10000) }
      }
    }
    const normalized: VoicePreset = { id, name: String(item.name ?? base?.name ?? id).trim().slice(0, 80) || id, emotion: EMOTIONS.includes(String(item.emotion)) ? String(item.emotion) : base?.emotion ?? 'neutral', rate: safeNumber(item.rate, base?.rate ?? 0, -80, 100), pitch: safeNumber(item.pitch, base?.pitch ?? 0, -100, 100), volume: safeNumber(item.volume, base?.volume ?? 0, -100, 100), pause_after_ms: safeNumber(item.pause_after_ms, base?.pause_after_ms ?? 200, 0, 10000), enabled: id === 'neutral' || item.enabled !== false, built_in: Boolean(base), provider_overrides: overrides }
    if (index >= 0) presets[index] = normalized
    else if (!presets.some(preset => preset.id === id)) presets.push(normalized)
  }
  return presets
}

function serialized(presets: VoicePreset[]) { return presets.map(({ built_in: _builtIn, ...preset }) => preset) }
function Section({ children }: { children: ReactNode }) { return <section className="space-y-4 border-t border-[#e8e8e8] pt-5 dark:border-[#374151]">{children}</section> }
function ParameterInput({ label, value, min, max, unit, onChange }: { label: string; value: number; min: number; max: number; unit: string; onChange: (value: number) => void }) {
  return <label className="space-y-1.5"><span className="flex items-center justify-between text-[11px] font-medium text-[#555] dark:text-[#d1d5db]"><span>{label}</span><span>{value > 0 ? '+' : ''}{value}{unit}</span></span><input className="w-full accent-violet-600" type="range" min={min} max={max} step={1} value={value} onChange={event => onChange(Number(event.target.value))} /></label>
}

function InspectorSection({ title, icon: Icon, description, children }: { title: string; icon: typeof Settings2; description?: string; children: ReactNode }) {
  return <section className="space-y-4 border-b border-[#e8e8e8] pb-6 last:border-b-0 dark:border-[#374151]">
    <div><h3 className="flex items-center gap-2 text-[13px] font-semibold text-[#303030] dark:text-[#f3f4f6]"><Icon size={16} className="text-amber-600 dark:text-amber-400" />{title}</h3>{description && <p className="mt-1 text-[11px] leading-5 text-[#858585] dark:text-[#b8bec7]">{description}</p>}</div>
    {children}
  </section>
}

function SelectControl({ label, value, options, onChange, disabled }: { label: string; value: string; options: Array<[string, string]>; onChange: (value: string) => void; disabled?: boolean }) {
  return <label className="space-y-1.5"><span className="text-[11px] font-medium text-[#4b4b4b] dark:text-[#d1d5db]">{label}</span><select className={inputClass} value={value} disabled={disabled} onChange={event => onChange(event.target.value)}>{options.map(([id, name]) => <option key={id} value={id}>{name}</option>)}</select></label>
}

function SwitchControl({ label, description, checked, onChange }: { label: string; description: string; checked: boolean; onChange: (value: boolean) => void }) {
  return <label className="flex cursor-pointer items-start justify-between gap-3 py-2"><span><span className="block text-[11px] font-medium text-[#444] dark:text-[#e5e7eb]">{label}</span><span className="mt-1 block text-[10px] leading-4 text-[#888] dark:text-[#aab0ba]">{description}</span></span><span className={`relative mt-0.5 h-5 w-9 shrink-0 rounded-full transition ${checked ? 'bg-amber-500' : 'bg-[#c8c8cc] dark:bg-[#4b5563]'}`}><input className="sr-only" type="checkbox" checked={checked} onChange={event => onChange(event.target.checked)} /><span className={`absolute top-0.5 size-4 rounded-full bg-white shadow transition-transform ${checked ? 'translate-x-[18px]' : 'translate-x-0.5'}`} /></span></label>
}

function SettingSlider({ label, value, min, max, unit, onChange }: { label: string; value: number; min: number; max: number; unit: string; onChange: (value: number) => void }) {
  return <label className="space-y-1.5"><span className="flex justify-between text-[11px] font-medium text-[#4b4b4b] dark:text-[#d1d5db]"><span>{label}</span><span>{value}{unit}</span></span><input className="w-full accent-amber-500" type="range" min={min} max={max} value={value} onChange={event => onChange(Number(event.target.value))} /></label>
}

function Parameters(props: WorkflowNodeParametersProps) {
  const { node, onChange, studio, onManageCredentials } = props; const settings = node.settings
  const aiProvider = String(settings.provider ?? 'gemini').toLowerCase()
  const [credentials, setCredentials] = useState<Credential[]>([])
  const [models, setModels] = useState<string[]>([])
  const [modelError, setModelError] = useState('')
  const [loadingModels, setLoadingModels] = useState(false)
  const [fewShotDraft, setFewShotDraft] = useState(() => JSON.stringify(settings.custom_few_shot_examples ?? [], null, 2))
  const [fewShotError, setFewShotError] = useState('')
  const presets = useMemo(() => materializePresets(settings.voice_presets), [settings.voice_presets])
  const [selectedId, setSelectedId] = useState(String(settings.manual_preset_id ?? 'neutral'))
  const [search, setSearch] = useState(''); const [filter, setFilter] = useState<'all' | 'enabled' | 'disabled' | 'custom'>('all')
  const [intensity, setIntensity] = useState(100); const [previewText, setPreviewText] = useState('في لحظة واحدة، يتغير كل شيء... وتبدأ الحقيقة في الظهور.'); const [notice, setNotice] = useState('')
  const importRef = useRef<HTMLInputElement>(null); const selected = presets.find(preset => preset.id === selectedId) ?? presets[0]
  const provider = normalizeProvider(settings.target_tts_provider); const providerOverride = selected.provider_overrides[provider]; const effective = providerOverride ?? selected
  const neutral = presets.find(preset => preset.id === 'neutral') ?? BUILT_INS[0]; const neutralEffective = neutral.provider_overrides[provider] ?? neutral; const factor = intensity / 100
  const previewValues: ProviderValues = { rate: Math.round((neutralEffective.rate + (effective.rate - neutralEffective.rate) * factor) * 10) / 10, pitch: Math.round((neutralEffective.pitch + (effective.pitch - neutralEffective.pitch) * factor) * 10) / 10, volume: Math.round((neutralEffective.volume + (effective.volume - neutralEffective.volume) * factor) * 10) / 10, pause_after_ms: Math.round(neutralEffective.pause_after_ms + (effective.pause_after_ms - neutralEffective.pause_after_ms) * factor) }

  useEffect(() => {
    let active = true
    void api<Credential[]>('/credentials').then(rows => {
      if (active) setCredentials(rows.filter(item => item.provider === aiProvider))
    }).catch(error => { if (active) setModelError(error instanceof Error ? error.message : String(error)) })
    return () => { active = false }
  }, [aiProvider])
  useEffect(() => {
    const credentialId = Number(settings.credential_id)
    if (!Number.isInteger(credentialId) || credentialId < 1) { setModels([]); return }
    let active = true; setLoadingModels(true); setModelError('')
    void api<{ models: string[] }>(`/credentials/${credentialId}/models`).then(result => {
      if (active) setModels([...new Set((result.models ?? []).map(id => id.replace(/^models\//, '')).filter(Boolean))])
    }).catch(error => { if (active) setModelError(error instanceof Error ? error.message : String(error)) }).finally(() => { if (active) setLoadingModels(false) })
    return () => { active = false }
  }, [settings.credential_id])
  useEffect(() => () => window.speechSynthesis?.cancel(), [])
  useEffect(() => { if (!presets.some(preset => preset.id === selectedId)) setSelectedId('neutral') }, [presets, selectedId])
  const save = (next: VoicePreset[]) => onChange('voice_presets', serialized(next))
  const update = (changes: Partial<VoicePreset>) => save(presets.map(preset => preset.id === selected.id ? { ...preset, ...changes } : preset))
  const updateValues = (key: keyof ProviderValues, value: number) => update({ [key]: value })
  const updateProvider = (key: keyof ProviderValues, value: number) => update({ provider_overrides: { ...selected.provider_overrides, [provider]: { ...(providerOverride ?? { rate: selected.rate, pitch: selected.pitch, volume: selected.volume, pause_after_ms: selected.pause_after_ms }), [key]: value } } })
  const uniqueId = (name: string) => { const root = name.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '') || 'custom_preset'; let id = root; let suffix = 2; while (presets.some(preset => preset.id === id)) id = `${root}_${suffix++}`; return id }
  const duplicate = () => { const copy = { ...clonePreset(selected), id: uniqueId(`${selected.id}_copy`), name: `${selected.name} Copy`, built_in: false }; save([...presets, copy]); setSelectedId(copy.id); setNotice('Preset duplicated.') }
  const create = () => { const custom = { ...clonePreset(BUILT_INS[0]), id: uniqueId('custom_preset'), name: 'Custom Preset', built_in: false }; save([...presets, custom]); setSelectedId(custom.id); setNotice('Custom preset created.') }
  const resetSelected = () => { const original = BUILT_INS.find(preset => preset.id === selected.id); if (!original) return; save(presets.map(preset => preset.id === selected.id ? clonePreset(original) : preset)); setNotice('Built-in preset reset.') }
  const remove = () => { if (selected.built_in || !window.confirm(`Delete custom preset "${selected.name}"?`)) return; save(presets.filter(preset => preset.id !== selected.id)); setSelectedId('neutral'); setNotice('Custom preset deleted.') }
  const exportJson = () => { const blob = new Blob([JSON.stringify({ version: 1, voice_presets: serialized(presets) }, null, 2)], { type: 'application/json' }); const url = URL.createObjectURL(blob); const anchor = document.createElement('a'); anchor.href = url; anchor.download = 'cliptora-voice-presets.json'; anchor.click(); URL.revokeObjectURL(url) }
  const importJson = async (file?: File) => { if (!file) return; try { const parsed: unknown = JSON.parse(await file.text()); const list = Array.isArray(parsed) ? parsed : parsed && typeof parsed === 'object' ? (parsed as Record<string, unknown>).voice_presets : null; if (!Array.isArray(list)) throw new Error('JSON must contain a voice_presets array.'); const ids = list.map((item, index) => { if (!item || typeof item !== 'object' || Array.isArray(item)) throw new Error(`Preset ${index + 1} must be an object.`); const id = String((item as Record<string, unknown>).id ?? '').trim().toLowerCase(); if (!/^[a-z][a-z0-9_-]{0,63}$/.test(id)) throw new Error(`Preset ${index + 1} has an invalid ID.`); return id }); if (new Set(ids).size !== ids.length) throw new Error('Preset IDs must be unique.'); const imported = materializePresets(list); save(imported); setSelectedId('neutral'); setNotice(`Imported ${imported.length} presets.`) } catch (error) { setNotice(error instanceof Error ? error.message : 'Preset import failed.') } if (importRef.current) importRef.current.value = '' }
  const preview = () => { if (!('speechSynthesis' in window) || !previewText.trim()) { setNotice('Browser voice preview is unavailable.'); return } window.speechSynthesis.cancel(); const utterance = new SpeechSynthesisUtterance(previewText.trim()); utterance.lang = String(settings.target_language ?? 'ar') === 'auto' ? 'ar' : String(settings.target_language); utterance.rate = Math.max(0.5, Math.min(2, 1 + previewValues.rate / 100)); utterance.pitch = Math.max(0, Math.min(2, 1 + previewValues.pitch / 20)); utterance.volume = Math.max(0, Math.min(1, 1 + previewValues.volume / 100)); window.speechSynthesis.speak(utterance); setNotice('Playing an approximate browser preview. Provider output may differ.') }
  const applyManual = () => { onChange('manual_preset_id', selected.id); onChange('manual_emotion', selected.emotion); onChange('manual_speaking_rate', Math.max(0.5, Math.min(2, 1 + effective.rate / 100))); onChange('manual_pitch', effective.pitch); onChange('manual_volume', Math.max(0, Math.min(200, 100 + effective.volume))); onChange('manual_pause_after', effective.pause_after_ms / 1000); setNotice('Preset applied to manual direction values.') }
  const updateFewShots = (value: string) => { setFewShotDraft(value); try { const parsed: unknown = JSON.parse(value); if (!Array.isArray(parsed)) throw new Error('Expected a JSON array.'); onChange('custom_few_shot_examples', parsed); setFewShotError('') } catch (error) { setFewShotError(error instanceof Error ? error.message : 'Invalid JSON') } }
  const visible = presets.filter(preset => `${preset.name} ${preset.id} ${preset.emotion}`.toLowerCase().includes(search.toLowerCase()) && (filter === 'all' || (filter === 'enabled' && preset.enabled) || (filter === 'disabled' && !preset.enabled) || (filter === 'custom' && !preset.built_in)))

  const mode = String(settings.direction_mode ?? 'automatic')
  return <div className="space-y-6 pb-6" data-voice-director-parameters>
    <InspectorSection title="General" icon={Settings2} description="Connect narration and choose the target delivery environment.">
      <label className="space-y-1.5"><span className="text-[11px] font-medium">Narration input path</span><input className={inputClass} value={String(settings.input_path ?? '')} placeholder="Auto from connected node" onChange={event => onChange('input_path', event.target.value)} /></label>
      <div className="grid grid-cols-2 gap-3">
        <SelectControl label="AI provider" value={aiProvider} options={[["gemini", "Google Gemini"], ["openai", "OpenAI"]]} onChange={value => { onChange('provider', value); onChange('credential_id', null); onChange('model', '') }} disabled={mode === 'manual'} />
        <label className="space-y-1.5"><span className="text-[11px] font-medium">Target language</span><input className={inputClass} value={String(settings.target_language ?? 'auto')} placeholder="auto, ar, en…" onChange={event => onChange('target_language', event.target.value)} /></label>
      </div>
      <SelectControl label="Target TTS provider" value={String(settings.target_tts_provider ?? 'auto')} options={[["auto", "Automatic / Metadata only"], ["edge-tts", "Edge TTS"], ["azure", "Azure Speech"], ["google-cloud", "Google Cloud TTS"], ["amazon-polly", "Amazon Polly"], ["elevenlabs", "ElevenLabs"], ["openai", "OpenAI TTS"]]} onChange={value => onChange('target_tts_provider', value)} />
    </InspectorSection>

    <InspectorSection title="AI Model" icon={Activity} description="The selected provider analyzes delivery metadata; it never generates audio.">
      <label className="space-y-1.5"><span className="text-[11px] font-medium">Credential</span><div className="flex gap-2"><select className={inputClass} value={Number(settings.credential_id) || ''} disabled={mode === 'manual'} onChange={event => onChange('credential_id', Number(event.target.value) || null)}><option value="">Select credential…</option>{credentials.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select>{onManageCredentials && <button type="button" className={buttonClass} onClick={onManageCredentials}>Manage</button>}</div></label>
      <label className="space-y-1.5"><span className="flex justify-between text-[11px] font-medium"><span>Model</span>{loadingModels && <span className="text-[#888]">Loading…</span>}</span><input className={inputClass} list={`${node.id}-voice-models`} value={String(settings.model ?? '')} disabled={mode === 'manual'} placeholder={aiProvider === 'gemini' ? 'gemini-2.5-flash' : 'gpt-4.1-mini'} onChange={event => onChange('model', event.target.value.replace(/^models\//, ''))} /><datalist id={`${node.id}-voice-models`}>{models.map(model => <option key={model} value={model} />)}</datalist></label>
      {modelError && <p role="alert" className="text-[11px] text-amber-700 dark:text-amber-300">{modelError}</p>}
    </InspectorSection>

    <InspectorSection title="Voice Direction" icon={AudioWaveform} description="Control how strongly the director may shape delivery while preserving narration text.">
      <div className="grid grid-cols-2 gap-3"><SelectControl label="Direction mode" value={mode} options={[["automatic", "Automatic"], ["manual", "Manual"], ["hybrid", "Hybrid"]]} onChange={value => onChange('direction_mode', value)} /><SelectControl label="Narration style" value={String(settings.narration_style ?? 'cinematic')} options={['automatic', 'cinematic', 'action', 'thriller', 'mystery', 'horror', 'drama', 'emotional', 'comedy', 'documentary', 'adventure', 'custom'].map(value => [value, value.replace('_', ' ').replace(/^./, letter => letter.toUpperCase())])} onChange={value => onChange('narration_style', value)} /></div>
      <SettingSlider label="Emotional intensity" value={Number(settings.emotional_intensity ?? 80)} min={0} max={100} unit="%" onChange={value => onChange('emotional_intensity', value)} />
      <div className="grid grid-cols-2 gap-4"><SettingSlider label="Maximum rate variation" value={Number(settings.max_rate_variation ?? 35)} min={1} max={80} unit="%" onChange={value => onChange('max_rate_variation', value)} /><SettingSlider label="Maximum pitch variation" value={Number(settings.max_pitch_variation ?? 12)} min={1} max={30} unit="Hz" onChange={value => onChange('max_pitch_variation', value)} /><SettingSlider label="Maximum volume variation" value={Number(settings.max_volume_variation ?? 20)} min={1} max={50} unit="%" onChange={value => onChange('max_volume_variation', value)} /><SettingSlider label="Maximum pause duration" value={Number(settings.max_pause_duration_ms ?? 3000)} min={0} max={10000} unit="ms" onChange={value => onChange('max_pause_duration_ms', value)} /></div>
      <div className="divide-y divide-[#ededed] rounded-xl border border-[#e5e5e8] px-3 dark:divide-[#374151] dark:border-[#414753]">
        <SwitchControl label="Dynamic rate" description="Allow restrained scene-aware speaking-rate changes." checked={settings.dynamic_rate !== false} onChange={value => onChange('dynamic_rate', value)} />
        <SwitchControl label="Dynamic pitch" description="Allow safe pitch movement within the configured limit." checked={settings.dynamic_pitch !== false} onChange={value => onChange('dynamic_pitch', value)} />
        <SwitchControl label="Dynamic volume" description="Allow safe volume emphasis without exaggeration." checked={settings.dynamic_volume !== false} onChange={value => onChange('dynamic_volume', value)} />
        <SwitchControl label="Intelligent pauses" description="Use narrative context to place pauses." checked={settings.intelligent_pauses !== false} onChange={value => onChange('intelligent_pauses', value)} />
        <SwitchControl label="Automatic emotion detection" description="Map scene context to emotion and presets automatically." checked={settings.automatic_emotion_detection !== false} onChange={value => onChange('automatic_emotion_detection', value)} />
        <SwitchControl label="Smooth emotional transitions" description="Limit abrupt changes between consecutive segments." checked={settings.smooth_transitions !== false} onChange={value => onChange('smooth_transitions', value)} />
        <SwitchControl label="Preserve segment timing" description="Keep original IDs, timestamps and target durations." checked={settings.preserve_segment_timing !== false} onChange={value => onChange('preserve_segment_timing', value)} />
      </div>
      {mode === 'manual' && <div className="grid grid-cols-2 gap-3 rounded-xl bg-amber-50/70 p-3 dark:bg-amber-950/20"><SelectControl label="Manual emotion" value={String(settings.manual_emotion ?? 'neutral')} options={EMOTIONS.map(value => [value, value])} onChange={value => onChange('manual_emotion', value)} /><SettingSlider label="Manual intensity" value={Number(settings.manual_emotional_intensity ?? 50)} min={0} max={100} unit="%" onChange={value => onChange('manual_emotional_intensity', value)} /><SettingSlider label="Manual rate" value={Math.round((Number(settings.manual_speaking_rate ?? 1) - 1) * 100)} min={-30} max={35} unit="%" onChange={value => onChange('manual_speaking_rate', 1 + value / 100)} /><SettingSlider label="Manual pitch" value={Number(settings.manual_pitch ?? 0)} min={-12} max={12} unit="Hz" onChange={value => onChange('manual_pitch', value)} /></div>}
    </InspectorSection>

    <Section>
    <div className="flex items-center justify-between gap-3"><div><h3 className="flex items-center gap-2 text-[13px] font-semibold text-[#303030] dark:text-[#f3f4f6]"><SlidersHorizontal size={16} className="text-violet-600" />Voice emotion presets</h3><p className="mt-1 text-[11px] leading-5 text-[#858585] dark:text-[#b8bec7]">Experimental direction metadata—not official Edge-TTS emotion styles.</p></div><button type="button" className={buttonClass} onClick={create}><Plus size={14} />New</button></div>
    <div className="flex flex-wrap gap-2"><label className="relative min-w-[180px] flex-1"><Search size={14} className="absolute left-3 top-3 text-[#888]" /><input aria-label="Search voice presets" className={`${inputClass} pl-9`} value={search} placeholder="Search presets…" onChange={event => setSearch(event.target.value)} /></label><select aria-label="Filter voice presets" className={`${inputClass} w-auto`} value={filter} onChange={event => setFilter(event.target.value as typeof filter)}><option value="all">All</option><option value="enabled">Enabled</option><option value="disabled">Disabled</option><option value="custom">Custom</option></select></div>
    <div className="max-h-52 space-y-1 overflow-y-auto rounded-xl border border-[#e5e5e8] p-1 dark:border-[#414753]">{visible.map(preset => <button type="button" key={preset.id} onClick={() => setSelectedId(preset.id)} className={`flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left ${selected.id === preset.id ? 'bg-violet-50 text-violet-800 dark:bg-violet-950/40 dark:text-violet-200' : 'hover:bg-[#f6f6f7] dark:hover:bg-[#283244]'}`}><span className={`size-2 rounded-full ${preset.enabled ? 'bg-emerald-500' : 'bg-[#bbb]'}`} /><span className="min-w-0 flex-1"><span className="block truncate text-[12px] font-medium">{preset.name}</span><span className="block truncate text-[10px] text-[#888] dark:text-[#aab0ba]">{preset.emotion} · {preset.rate > 0 ? '+' : ''}{preset.rate}% · {preset.pitch > 0 ? '+' : ''}{preset.pitch}Hz</span></span><span className="text-[9px] uppercase tracking-wide text-[#999]">{preset.built_in ? 'Built-in' : 'Custom'}</span></button>)}{!visible.length && <p className="p-5 text-center text-[11px] text-[#888]">No matching presets.</p>}</div>
    <div className="space-y-4 rounded-xl border border-[#e5e5e8] p-4 dark:border-[#414753]">
      <div className="flex items-start gap-3"><input className={inputClass} aria-label="Preset name" value={selected.name} onChange={event => update({ name: event.target.value.slice(0, 80) })} /><label className="flex shrink-0 items-center gap-2 pt-2 text-[11px]"><input type="checkbox" className="accent-violet-600" checked={selected.enabled} disabled={selected.id === 'neutral'} onChange={event => update({ enabled: event.target.checked })} />Enabled</label></div>
      <label className="space-y-1.5"><span className="text-[11px] font-medium">Emotion mapping</span><select className={inputClass} value={selected.emotion} onChange={event => update({ emotion: event.target.value })}>{EMOTIONS.map(emotion => <option key={emotion}>{emotion}</option>)}</select></label>
      <div className="grid grid-cols-2 gap-4"><ParameterInput label="Rate" value={selected.rate} min={-30} max={35} unit="%" onChange={value => updateValues('rate', value)} /><ParameterInput label="Pitch" value={selected.pitch} min={-12} max={12} unit="Hz" onChange={value => updateValues('pitch', value)} /><ParameterInput label="Volume" value={selected.volume} min={-20} max={20} unit="%" onChange={value => updateValues('volume', value)} /><label className="space-y-1.5"><span className="flex justify-between text-[11px] font-medium"><span>Pause after</span><span>{selected.pause_after_ms}ms</span></span><input className="w-full accent-violet-600" type="range" min={0} max={3000} step={50} value={selected.pause_after_ms} onChange={event => updateValues('pause_after_ms', Number(event.target.value))} /></label></div>
      {provider !== 'auto' && <div className="space-y-3 rounded-lg bg-[#f7f7f8] p-3 dark:bg-[#202938]"><label className="flex items-center justify-between gap-3 text-[11px] font-medium"><span>Override for {provider}</span><input type="checkbox" className="accent-violet-600" checked={Boolean(providerOverride)} onChange={event => { const next = { ...selected.provider_overrides }; if (event.target.checked) next[provider] = { rate: selected.rate, pitch: selected.pitch, volume: selected.volume, pause_after_ms: selected.pause_after_ms }; else delete next[provider]; update({ provider_overrides: next }) }} /></label>{providerOverride && <div className="grid grid-cols-2 gap-4"><ParameterInput label="Provider rate" value={providerOverride.rate} min={-30} max={35} unit="%" onChange={value => updateProvider('rate', value)} /><ParameterInput label="Provider pitch" value={providerOverride.pitch} min={-12} max={12} unit="Hz" onChange={value => updateProvider('pitch', value)} /><ParameterInput label="Provider volume" value={providerOverride.volume} min={-20} max={20} unit="%" onChange={value => updateProvider('volume', value)} /><label className="space-y-1.5"><span className="flex justify-between text-[11px] font-medium"><span>Provider pause</span><span>{providerOverride.pause_after_ms}ms</span></span><input className="w-full accent-violet-600" type="range" min={0} max={3000} step={50} value={providerOverride.pause_after_ms} onChange={event => updateProvider('pause_after_ms', Number(event.target.value))} /></label></div>}</div>}
      <div className="flex flex-wrap gap-2"><button type="button" className={buttonClass} onClick={duplicate}><Copy size={13} />Duplicate</button><button type="button" className={buttonClass} disabled={!selected.built_in} onClick={resetSelected}><RotateCcw size={13} />Reset preset</button><button type="button" className={buttonClass} onClick={applyManual}><Mic2 size={13} />Use in manual mode</button><button type="button" className={`${buttonClass} text-red-600 dark:text-red-300`} disabled={selected.built_in} onClick={remove}><Trash2 size={13} />Delete</button></div>
    </div>
    <div className="space-y-3 rounded-xl border border-[#e5e5e8] p-4 dark:border-[#414753]"><div className="flex items-center justify-between"><span className="flex items-center gap-2 text-[12px] font-semibold"><Volume2 size={15} className="text-violet-600" />Voice preview</span><span className="text-[10px] text-[#888]">Intensity {intensity}%</span></div><input className="w-full accent-violet-600" aria-label="Preview intensity" type="range" min={0} max={100} value={intensity} onChange={event => setIntensity(Number(event.target.value))} /><div className="grid grid-cols-4 gap-2 text-center text-[10px] text-[#666] dark:text-[#b8bec7]"><span>{previewValues.rate > 0 ? '+' : ''}{previewValues.rate}% rate</span><span>{previewValues.pitch > 0 ? '+' : ''}{previewValues.pitch}Hz</span><span>{previewValues.volume > 0 ? '+' : ''}{previewValues.volume}% volume</span><span>{previewValues.pause_after_ms}ms pause</span></div><textarea className={`${inputClass} min-h-20 resize-y`} aria-label="Voice preview text" value={previewText} onChange={event => setPreviewText(event.target.value)} /><div className="flex gap-2"><button type="button" className={buttonClass} onClick={preview}><Play size={13} />Preview</button><button type="button" className={buttonClass} onClick={() => window.speechSynthesis?.cancel()}><Square size={12} />Stop</button></div></div>
    <div className="flex flex-wrap gap-2"><button type="button" className={buttonClass} onClick={() => importRef.current?.click()}><Upload size={13} />Import JSON</button><button type="button" className={buttonClass} onClick={exportJson}><Download size={13} />Export JSON</button><button type="button" className={buttonClass} onClick={() => { if (!window.confirm('Reset every voice preset to its built-in default? Custom presets will be removed.')) return; onChange('voice_presets', []); setSelectedId('neutral'); setNotice('All presets reset to defaults.') }}><RotateCcw size={13} />Reset all</button><input ref={importRef} hidden type="file" accept="application/json,.json" onChange={event => { void importJson(event.target.files?.[0]) }} /></div>
    {notice && <p role="status" className="text-[11px] leading-5 text-amber-700 dark:text-amber-300">{notice}</p>}
    </Section>

    <InspectorSection title="Advanced Settings" icon={Gauge} description="Execution, fallback, prompt and provider-safety controls.">
      <div className="grid grid-cols-2 gap-3">
        <label className="space-y-1.5"><span className="text-[11px] font-medium">Batch size</span><input className={inputClass} type="number" min={1} max={100} value={Number(settings.analysis_batch_size ?? 24)} onChange={event => onChange('analysis_batch_size', Math.max(1, Math.min(100, Number(event.target.value) || 1)))} /></label>
        <label className="space-y-1.5"><span className="text-[11px] font-medium">Retry attempts</span><input className={inputClass} type="number" min={0} max={10} value={node.retry_limit ?? 2} onChange={event => studio?.updateNode(node.id, { retry_limit: Math.max(0, Math.min(10, Number(event.target.value) || 0)) })} /></label>
      </div>
      <SelectControl label="Fallback preset" value={String(settings.fallback_preset_id ?? 'neutral')} options={[["automatic", "Automatic from scene"], ...presets.filter(item => item.enabled).map(item => [item.id, item.name] as [string, string])]} onChange={value => onChange('fallback_preset_id', value)} />
      <SwitchControl label="Provider capability enforcement" description="Emit native TTS parameters only when the selected provider supports them." checked={settings.enforce_provider_capabilities !== false} onChange={value => onChange('enforce_provider_capabilities', value)} />
      <CodeEditor label="Custom system prompt" description="Additional direction appended after CLIPTORA's non-rewrite and safety constraints." language="text" value={String(settings.custom_system_prompt ?? '')} onChange={value => onChange('custom_system_prompt', value)} minHeight={150} maxHeight={320} wordWrap showLanguageSelector={false} showLineNumbers={false} showLineNumbersToggle={false} />
      <CodeEditor label="Custom few-shot examples" description="JSON array of direction examples. Original narration remains authoritative." language="json" value={fewShotDraft} onChange={updateFewShots} minHeight={170} maxHeight={360} wordWrap showLanguageSelector={false} showLineNumbers showLineNumbersToggle={false} />
      {fewShotError && <p role="alert" className="text-[11px] text-red-600 dark:text-red-300">{fewShotError}</p>}
      <details className="rounded-xl border border-[#e5e5e8] p-3 dark:border-[#414753]"><summary className="cursor-pointer text-[11px] font-semibold">Context input paths</summary><div className="mt-3 space-y-3">{[['scene_context_path', 'Scene context'], ['scene_metadata_path', 'Scene metadata'], ['previous_narration_context_path', 'Previous narration context']].map(([key, label]) => <label key={key} className="space-y-1"><span className="text-[10px] text-[#777] dark:text-[#aab0ba]">{label}</span><input className={inputClass} value={String(settings[key] ?? '')} placeholder="Optional upstream path" onChange={event => onChange(key, event.target.value)} /></label>)}</div></details>
    </InspectorSection>

    <InspectorSection title="Output Preview" icon={Equal} description="Execute the node to refresh the searchable segment table in the Output panel.">
      <div className="flex items-center justify-between rounded-xl border border-[#e5e5e8] p-3 dark:border-[#414753]"><div><p className="text-[11px] font-medium">{studio?.displayedResults?.[node.id]?.state === 'completed' ? 'Direction output available' : 'No completed output yet'}</p><p className="mt-1 text-[10px] text-[#888]">Edit and preview individual rows from the Output panel.</p></div><button type="button" className={buttonClass} disabled={!studio || studio.working || mode !== 'manual' && (!settings.credential_id || !settings.model)} onClick={() => { if (studio) void studio.testStep(node.id) }}><RefreshCw size={13} className={studio?.working ? 'animate-spin' : ''} />Regenerate</button></div>
    </InspectorSection>
  </div>
}

type DirectionRow = {
  segment_id: string; text: string; start?: number | null; end?: number | null
  emotion: string; emotional_intensity: number; rate_percent: number; pitch: number
  volume_adjustment: number; pause_before_ms: number; pause_after_ms: number
  validation_status?: string; preset_id?: string; delivery_instructions?: string
}

function directionRows(value: unknown): DirectionRow[] {
  const first = Array.isArray(value) && value.length === 1 ? value[0] : value
  if (!first || typeof first !== 'object' || Array.isArray(first)) return []
  const record = first as Record<string, unknown>
  const nested = record.data && typeof record.data === 'object' && !Array.isArray(record.data) ? record.data as Record<string, unknown> : record
  const rows = nested.directed_narration
  return Array.isArray(rows) ? rows.filter((item): item is DirectionRow => Boolean(item) && typeof item === 'object' && typeof (item as DirectionRow).segment_id === 'string') : []
}

function signed(value: number, unit: string) { return `${value > 0 ? '+' : ''}${value}${unit}` }

function Output({ value, node, working, onSettingChange, onRegenerate }: WorkflowNodeOutputProps) {
  const rows = directionRows(value)
  const [query, setQuery] = useState('')
  const [editing, setEditing] = useState<string | null>(null)
  const [draft, setDraft] = useState<Partial<DirectionRow>>({})
  const overrides = node?.settings.segment_direction_overrides && typeof node.settings.segment_direction_overrides === 'object' && !Array.isArray(node.settings.segment_direction_overrides) ? node.settings.segment_direction_overrides as Record<string, unknown> : {}
  const filtered = rows.filter(row => `${row.segment_id} ${row.text} ${row.emotion} ${row.validation_status ?? ''}`.toLowerCase().includes(query.toLowerCase()))
  const openEdit = (row: DirectionRow) => { setEditing(row.segment_id); setDraft({ emotion: row.emotion, emotional_intensity: row.emotional_intensity, rate_percent: row.rate_percent, pitch: row.pitch, volume_adjustment: row.volume_adjustment, pause_before_ms: row.pause_before_ms, pause_after_ms: row.pause_after_ms, preset_id: row.preset_id, delivery_instructions: row.delivery_instructions }) }
  const saveEdit = () => { if (!editing || !onSettingChange) return; onSettingChange('segment_direction_overrides', { ...overrides, [editing]: draft }); setEditing(null) }
  const reset = (id: string, regenerate = false) => { if (!onSettingChange) return; const next = { ...overrides }; delete next[id]; onSettingChange('segment_direction_overrides', next); if (regenerate && onRegenerate) window.setTimeout(() => { void onRegenerate() }, 0) }
  const previewRow = (row: DirectionRow) => { if (!('speechSynthesis' in window)) return; window.speechSynthesis.cancel(); const utterance = new SpeechSynthesisUtterance(row.text); utterance.rate = Math.max(0.5, Math.min(2, 1 + row.rate_percent / 100)); utterance.pitch = Math.max(0, Math.min(2, 1 + row.pitch / 20)); utterance.volume = Math.max(0, Math.min(1, 1 + row.volume_adjustment / 100)); window.speechSynthesis.speak(utterance) }
  if (!rows.length) return <div className="p-5 text-[12px] leading-6 text-[#777] dark:text-[#b8bec7]"><AudioWaveform size={22} className="mb-2 text-amber-600" />No directed segments yet. Execute AI Voice Director to generate the output preview.</div>
  return <div className="min-w-0 space-y-3 p-3" data-voice-direction-output>
    <div className="flex items-center gap-2"><label className="relative min-w-0 flex-1"><Search size={13} className="absolute left-2.5 top-2.5 text-[#888]" /><input aria-label="Search directed segments" className={`${inputClass} min-h-8 py-1.5 pl-8`} value={query} placeholder="Search segments…" onChange={event => setQuery(event.target.value)} /></label><span className="shrink-0 text-[10px] text-[#888]">{filtered.length}/{rows.length}</span></div>
    <div className="overflow-x-auto rounded-xl border border-[#e4e4e7] dark:border-[#414753]"><table className="min-w-[1450px] w-full border-collapse text-left text-[10px]"><thead className="sticky top-0 bg-[#f5f5f6] text-[#666] dark:bg-[#283244] dark:text-[#d1d5db]"><tr>{['Segment ID', 'Narration text', 'Start', 'End', 'Emotion', 'Intensity', 'Rate', 'Pitch', 'Volume', 'Pause before', 'Pause after', 'Validation', 'Actions'].map(label => <th key={label} className="whitespace-nowrap border-b border-[#e4e4e7] px-2 py-2 font-semibold dark:border-[#414753]">{label}</th>)}</tr></thead><tbody>{filtered.map(row => <tr key={row.segment_id} className="border-b border-[#eeeeef] align-top last:border-b-0 dark:border-[#374151]"><td className="max-w-32 break-all px-2 py-2 font-mono">{row.segment_id}</td><td className="max-w-[320px] px-2 py-2"><p className="line-clamp-3" dir="auto" title={row.text}>{row.text}</p></td><td className="whitespace-nowrap px-2 py-2">{row.start ?? '—'}</td><td className="whitespace-nowrap px-2 py-2">{row.end ?? '—'}</td><td className="px-2 py-2 capitalize">{row.emotion}</td><td className="px-2 py-2">{row.emotional_intensity}%</td><td className="px-2 py-2">{signed(row.rate_percent, '%')}</td><td className="px-2 py-2">{signed(row.pitch, 'Hz')}</td><td className="px-2 py-2">{signed(row.volume_adjustment, '%')}</td><td className="px-2 py-2">{row.pause_before_ms}ms</td><td className="px-2 py-2">{row.pause_after_ms}ms</td><td className="px-2 py-2"><span className={`inline-flex items-center gap-1 rounded-full px-2 py-1 font-medium ${row.validation_status === 'fallback' ? 'bg-amber-100 text-amber-800 dark:bg-amber-950/40 dark:text-amber-300' : row.validation_status === 'overridden' ? 'bg-blue-100 text-blue-700 dark:bg-blue-950/40 dark:text-blue-300' : 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300'}`}>{row.validation_status === 'fallback' ? <XCircle size={11} /> : <CheckCircle2 size={11} />}{row.validation_status ?? 'valid'}</span></td><td className="px-2 py-2"><div className="flex gap-1"><button type="button" title="Edit direction" aria-label={`Edit ${row.segment_id}`} className={buttonClass} onClick={() => openEdit(row)}><Pencil size={12} /></button><button type="button" title="Reset direction" aria-label={`Reset ${row.segment_id}`} className={buttonClass} disabled={!Object.prototype.hasOwnProperty.call(overrides, row.segment_id)} onClick={() => reset(row.segment_id)}><RotateCcw size={12} /></button><button type="button" title="Regenerate direction" aria-label={`Regenerate ${row.segment_id}`} className={buttonClass} disabled={working || !onRegenerate} onClick={() => reset(row.segment_id, true)}><RefreshCw size={12} /></button><button type="button" title="Preview voice" aria-label={`Preview ${row.segment_id}`} className={buttonClass} onClick={() => previewRow(row)}><Play size={12} /></button></div></td></tr>)}</tbody></table></div>
    {editing && <div className="space-y-3 rounded-xl border border-amber-200 bg-amber-50/60 p-3 dark:border-amber-900/60 dark:bg-amber-950/20"><div className="flex items-center justify-between"><strong className="text-[11px]">Edit {editing}</strong><button type="button" aria-label="Close edit" onClick={() => setEditing(null)}><XCircle size={15} /></button></div><div className="grid grid-cols-2 gap-3"><SelectControl label="Emotion" value={String(draft.emotion ?? 'neutral')} options={EMOTIONS.map(item => [item, item])} onChange={emotion => setDraft(current => ({ ...current, emotion }))} />{[['emotional_intensity', 'Intensity', 0, 100], ['rate_percent', 'Rate %', -80, 100], ['pitch', 'Pitch Hz', -100, 100], ['volume_adjustment', 'Volume %', -100, 100], ['pause_before_ms', 'Pause before ms', 0, 10000], ['pause_after_ms', 'Pause after ms', 0, 10000]].map(([key, label, min, max]) => <label key={String(key)} className="space-y-1"><span className="text-[10px]">{label}</span><input className={inputClass} type="number" min={Number(min)} max={Number(max)} value={Number(draft[key as keyof DirectionRow] ?? 0)} onChange={event => setDraft(current => ({ ...current, [String(key)]: Number(event.target.value) }))} /></label>)}</div><label className="space-y-1"><span className="text-[10px]">Delivery instructions</span><textarea className={`${inputClass} min-h-16 resize-y`} value={String(draft.delivery_instructions ?? '')} onChange={event => setDraft(current => ({ ...current, delivery_instructions: event.target.value }))} /></label><div className="flex justify-end gap-2"><button type="button" className={buttonClass} onClick={() => setEditing(null)}>Cancel</button><button type="button" className={`${buttonClass} border-amber-500 bg-amber-500 text-white hover:bg-amber-600 dark:bg-amber-500 dark:text-white`} onClick={saveEdit}>Save override</button></div></div>}
  </div>
}

function VoiceDirectorIcon({ size = 48, className = '' }: { size?: number; className?: string }) {
  return <svg width={size} height={size} viewBox="0 0 48 48" fill="none" className={className} aria-hidden="true"><path d="M5 25h4l3-9 4 18 4-25 4 31 4-22 4 13 3-7h4" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round"/><path d="M34 9v10M40 7v12M28 12v7" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round"/><circle cx="34" cy="13" r="2.3" fill="currentColor"/><circle cx="40" cy="11" r="2.3" fill="currentColor"/><circle cx="28" cy="16" r="2.3" fill="currentColor"/></svg>
}

function Card({ id, data, selected }: NodeProps<StudioFlowNode>) {
  const quickAdd = useContext(WorkflowQuickAddContext)
  const handleClass = "!z-20 !size-[18px] !border-[3px] !border-[#d69b37] !bg-white dark:!bg-cl-dark-panel !shadow-[0_0_0_5px_#ffffffcc] dark:!shadow-none"
  return <div className="group/node relative flex w-[190px] cursor-grab select-none flex-col items-center overflow-visible text-center active:cursor-grabbing"><div className={`relative grid size-[108px] place-items-center rounded-[21px] border-[2px] bg-white shadow-[0_2px_4px_#00000010] transition hover:shadow-[0_5px_16px_#0000001c] dark:bg-cl-dark-panel ${data.status === 'done' ? 'border-emerald-400' : data.status === 'failed' ? 'border-red-400' : 'border-amber-400'} ${selected ? 'ring-[5px] ring-amber-200/70 dark:ring-amber-900/50' : ''}`}><Handle id="input" type="target" position={Position.Left} className={handleClass} style={{ left: -11 }} /><div className="pointer-events-none grid size-[66px] place-items-center text-amber-600 dark:text-amber-400"><VoiceDirectorIcon size={52} /></div><Handle id="main" type="source" position={Position.Right} className={handleClass} style={{ right: -11 }} />{quickAdd && <button type="button" title="Add next node" aria-label="Add node after AI Voice Director" className="nodrag nopan absolute left-[calc(100%+30px)] top-[40px] z-20 grid size-[27px] place-items-center rounded-[7px] bg-[#ededee] text-[#494949] hover:bg-[#dedede] dark:bg-[#343946] dark:text-[#eee]" onPointerDown={event => event.stopPropagation()} onClick={event => { event.stopPropagation(); quickAdd(id, 'main', event) }}><Plus size={19} /></button>}<span className={`pointer-events-none absolute -bottom-3 -right-3 grid size-7 place-items-center rounded-full border-[3px] border-white text-[10px] font-bold dark:border-cl-dark-line ${data.status === 'done' ? 'bg-emerald-50 text-emerald-600 dark:bg-emerald-950' : data.status === 'failed' ? 'bg-red-50 text-red-600 dark:bg-red-950' : data.status === 'running' ? 'bg-amber-50 text-amber-600 dark:bg-amber-950' : 'bg-[#f5f6f6] text-[#858585] dark:bg-[#1f2937]'}`}>{data.status === 'done' ? '✓' : data.status === 'failed' ? '×' : data.status === 'running' ? '…' : '•'}</span></div><strong className="mt-3 max-w-[190px] break-words text-[16px] font-semibold leading-tight text-[#202020] dark:text-[#f3f4f6]">{data.label}</strong><span className="mt-1.5 max-w-[190px] text-[12px] leading-tight text-[#898989] dark:text-[#b8bec7]">{data.status === 'running' ? 'Directing voice…' : data.status === 'done' ? data.meta : 'Cinematic delivery metadata'}</span></div>
}

const node: WorkflowNodeUI = { type: 'ai.voice_director', Icon: VoiceDirectorIcon, Card, Parameters, Output }
export default node
