import { PreviewShape } from './PreviewShape'
import { useEffect, useRef, useState, type CSSProperties, type PointerEvent, type RefObject, type MouseEvent } from 'react'
import { PreviewSelection } from './PreviewSelection'
import { useEditor } from '../../../stores/editorStore'
import { fileUrl } from '../../../lib/api'
import {
  clamp,
  calculateCropMargin,
  getObjectTransform,
  getTransformDelta,
  getLocalPointerDelta,
  type PointerGesture,
  type PreviewTool,
  type ResizeHandle,
} from './previewGeometry'
import type { Clip, ClipProperties } from '../../../types/index'

type Props = {
  clip: Clip
  playing: boolean
  playhead: number
  muted: boolean
  selected: boolean
  locked: boolean
  tool: PreviewTool
  onContextMenu: (event: MouseEvent<HTMLDivElement>, clip: Clip) => void
}

function syncMedia(element: HTMLMediaElement | null, clip: Clip, playhead: number, playing: boolean, muted: boolean) {
  if (!element) return
  const relative = clamp(playhead - clip.start, 0, clip.duration)
  const target = Math.max(0, clip.source_offset + (clip.props?.reversed ? Math.max(0, clip.duration - relative) : relative))
  if (Number.isFinite(target) && Math.abs(element.currentTime - target) > (playing ? 0.18 : 0.025)) {
    try { element.currentTime = target } catch { /* Wait for media metadata */ }
  }
  element.muted = muted || !!clip.props?.audio_muted || !!clip.props?.reversed
  element.volume = clamp(clip.props?.volume ?? 1, 0, 1)
  if (playing && !clip.props?.reversed) void element.play().catch(() => { })
  else element.pause()
}

export function useMediaClock(ref: RefObject<HTMLMediaElement | null>, clip: Clip, playhead: number, playing: boolean, muted: boolean) {
  // Media elements are driven by the editor playhead, not by independent clocks.
  useEffect(() => {
    syncMedia(ref.current, clip, playhead, playing, muted)
  }, [ref, clip, playhead, playing, muted])
}

export function VideoSource({ clip, playhead, playing, muted }: { clip: Clip; playhead: number; playing: boolean; muted: boolean }) {
  const ref = useRef<HTMLVideoElement>(null)
  useMediaClock(ref, clip, playhead, playing, muted)
  return clip.media_id ? <video
    ref={ref}
    src={fileUrl(clip.media_id)}
    playsInline
    preload="metadata"
    draggable={false}
    className="pointer-events-none h-full w-full object-contain"
    onLoadedMetadata={() => syncMedia(ref.current, clip, playhead, playing, muted)}
  /> : null
}

export function AudioSource({ clip, playhead, playing, muted }: { clip: Clip; playhead: number; playing: boolean; muted: boolean }) {
  const ref = useRef<HTMLAudioElement>(null)
  useMediaClock(ref, clip, playhead, playing, muted)
  return clip.media_id ? <audio
    ref={ref}
    src={fileUrl(clip.media_id)}
    preload="metadata"
    onLoadedMetadata={() => syncMedia(ref.current, clip, playhead, playing, muted)}
  /> : null
}

export function PreviewObject({ clip, playing, playhead, muted, selected, locked, tool, onContextMenu }: Props) {
  // Fixed visual stacking: selecting a clip never moves its pixels over upper layers.
  // The layer position is used only for the z-index; selection remains visual handles only.
  const layerPosition = useEditor(s => {
    const index = s.tracks.findIndex(track => track.clips.some(item => item.client_id === clip.client_id))
    return index < 0 ? 0 : (s.tracks[index].position ?? index)
  })
  const selectClip = useEditor(s => s.selectClip)
  const selectTrack = useEditor(s => s.selectTrack)
  const setPlaying = useEditor(s => s.setPlaying)
  const patchProps = useEditor(s => s.patchProps)
  const holder = useRef<HTMLDivElement>(null)
  const drag = useRef<PointerGesture | null>(null)
  const cropDrag = useRef<{ edge: 'left' | 'right' | 'top' | 'bottom'; initial: number; opposite: number; x: number; y: number } | null>(null)
  const draftRef = useRef<Partial<ClipProperties> | null>(null)
  const [draft, setDraft] = useState<Partial<ClipProperties> | null>(null)
  const transform = getObjectTransform(clip, draft)
  const crop = { left: draft?.crop_left ?? clip.props?.crop_left ?? 0, right: draft?.crop_right ?? clip.props?.crop_right ?? 0, top: draft?.crop_top ?? clip.props?.crop_top ?? 0, bottom: draft?.crop_bottom ?? clip.props?.crop_bottom ?? 0 }
  const canCrop = (clip.type === 'image' || clip.type === 'video') && tool === 'crop'
  const activeTool: PointerGesture['tool'] = tool === 'resize' || tool === 'rotate' || tool === 'scale' ? tool : 'move'
  const cursor = locked ? 'cursor-not-allowed' : canCrop ? 'cursor-default' : activeTool === 'rotate' ? 'cursor-crosshair' : activeTool === 'resize' ? 'cursor-nwse-resize' : activeTool === 'scale' ? 'cursor-nesw-resize' : 'cursor-move'
  // Read user-configured blur amount from Clip Settings. Keep compatibility with
  // both property keys used by older CLIPTORA versions (0–100, percentage).
  const shapeProps = clip.props as (ClipProperties & { blur_strength?: number; blurStrength?: number }) | undefined
  const blurValue = Number(shapeProps?.blur_strength ?? shapeProps?.blurStrength ?? 16)
  const blurStrength = Number.isFinite(blurValue) ? clamp(blurValue, 0, 100) : 16
  const isBlur = clip.type === 'text' && /blur|mosaic|pixel/i.test(String(clip.props?.shape_kind ?? ''))
  const activeEffects = clip.props?.effect_stack ?? []
  const fx = (key: string, fallback: number) => {
    const effect = activeEffects.find(item => item.name === key)
    return effect ? Number((effect.parameters as Record<string, unknown> | undefined)?.amount ?? fallback) : fallback
  }
  const effectFilter = [
    activeEffects.some(item => item.name === 'Brightness') ? `brightness(${0.5 + fx('Brightness', 0.5)})` : '',
    activeEffects.some(item => item.name === 'Contrast') ? `contrast(${0.5 + fx('Contrast', 0.5)})` : '',
    activeEffects.some(item => item.name === 'Saturation') ? `saturate(${fx('Saturation', 1)})` : '',
    activeEffects.some(item => item.name === 'Gaussian Blur') ? `blur(${Math.max(0, fx('Gaussian Blur', 0.5)) * 15}px)` : '',
    activeEffects.some(item => item.name === 'Black & White') ? 'grayscale(1)' : '',
    activeEffects.some(item => item.name === 'Sepia') ? 'sepia(1)' : '',
    activeEffects.some(item => item.name === 'Hue') ? `hue-rotate(${fx('Hue', 0.5) * 360}deg)` : '',
  ].filter(Boolean).join(' ')
  const style: CSSProperties = {
    left: `${transform.x}%`, top: `${transform.y}%`,
    width: `${transform.width}%`, height: `${transform.height}%`,
    transform: `rotate(${transform.rotation}deg) scale(${transform.scale * (transform.flip_x ? -1 : 1)}, ${transform.scale * (transform.flip_y ? -1 : 1)})`,
    transformOrigin: 'center center',
    // Element order comes from Timeline tracks, never the selection state.
    zIndex: layerPosition + 1,
  }

  function begin(event: PointerEvent<HTMLDivElement>) {
    event.stopPropagation()
    selectClip(clip.client_id)
    event.currentTarget.focus({ preventScroll: true })
    const layer = useEditor.getState().tracks.find(track => track.clips.some(item => item.client_id === clip.client_id))
    if (layer) selectTrack(layer.client_id)
    if (locked || event.button !== 0) return
    setPlaying(false)
    const stage = holder.current?.closest<HTMLElement>('[data-preview-canvas]')
    if (!stage) return
    const rect = stage.getBoundingClientRect()
    const handle = (event.target as HTMLElement).closest<HTMLElement>('[data-preview-handle]')?.dataset.previewHandle
    if (canCrop) {
      if (!handle?.startsWith('crop-')) return
      const edge = handle.slice(5) as 'left' | 'right' | 'top' | 'bottom'
      const opposite = edge === 'left' ? crop.right : edge === 'right' ? crop.left : edge === 'top' ? crop.bottom : crop.top
      cropDrag.current = { edge, initial: crop[edge], opposite, x: event.clientX, y: event.clientY }
      draftRef.current = null
      event.currentTarget.setPointerCapture(event.pointerId)
      return
    }
    const resizeHandle = handle?.startsWith('resize-') ? handle.slice(7) as ResizeHandle : undefined
    const selectedTool = resizeHandle
      ? (event.altKey || tool === 'scale' ? 'scale' : 'resize')
      : handle === 'resize' || handle === 'rotate' || handle === 'scale' || handle === 'move' ? handle : activeTool
    const centerX = rect.left + (transform.x + transform.width / 2) / 100 * rect.width
    const centerY = rect.top + (transform.y + transform.height / 2) / 100 * rect.height
    drag.current = {
      tool: selectedTool,
      resizeHandle,
      startX: event.clientX, startY: event.clientY,
      centerX, centerY,
      initialAngle: Math.atan2(event.clientY - centerY, event.clientX - centerX),
      initial: transform,
    }
    draftRef.current = null
    event.currentTarget.setPointerCapture(event.pointerId)
  }

  function move(event: PointerEvent<HTMLDivElement>) {
    const gesture = drag.current
    const cropGesture = cropDrag.current

    const stage =
      holder.current?.closest<HTMLElement>(
        '[data-preview-canvas]',
      )

    if (!stage || (!gesture && !cropGesture)) {
      return
    }

    const rect = stage.getBoundingClientRect()

    if (cropGesture) {
      const horizontal =
        cropGesture.edge === 'left' ||
        cropGesture.edge === 'right'

      const local = getLocalPointerDelta(
        event.clientX - cropGesture.x,
        event.clientY - cropGesture.y,
        transform,
      )

      const pixels = horizontal
        ? rect.width * transform.width / 100
        : rect.height * transform.height / 100

      const value = calculateCropMargin(
        cropGesture.edge,
        cropGesture.initial,
        cropGesture.opposite,

        horizontal
          ? local.x
          : local.y,

        pixels,
      )

      const patch = {
        [`crop_${cropGesture.edge}`]: value,
      } as Partial<ClipProperties>

      draftRef.current = patch
      setDraft(patch)

      return
    }

    if (!gesture) return

    const patch = getTransformDelta(
      gesture,
      event.clientX,
      event.clientY,
      rect.width,
      rect.height,
    )

    draftRef.current = patch
    setDraft(patch)
  }

  function finish(event: PointerEvent<HTMLDivElement>) {
    if (!drag.current && !cropDrag.current) return
    const patch = draftRef.current
    drag.current = null
    cropDrag.current = null
    draftRef.current = null
    if (patch) patchProps(clip.client_id, patch)
    setDraft(null)
    if (event.currentTarget.hasPointerCapture(event.pointerId)) event.currentTarget.releasePointerCapture(event.pointerId)
  }

  const stop = () => { drag.current = null; cropDrag.current = null; draftRef.current = null; setDraft(null) }
  const label = `${clip.type} · ${clip.name}`
  return <div
    ref={holder}
    data-preview-object={clip.client_id}
    role="button"
    tabIndex={selected ? 0 : -1}
    aria-label={`Select ${label}`}
    title={locked ? `${clip.name} (locked)` : `${clip.name} — click to select, drag to ${activeTool}`}
    style={style}
    className={`group absolute touch-none select-none outline-none ${cursor}`}
    onPointerDown={begin}
    onPointerMove={move}
    onPointerUp={finish}
    onPointerCancel={stop}
    onLostPointerCapture={stop}
    onClick={event => event.stopPropagation()}
    onContextMenu={event => { event.preventDefault(); event.stopPropagation(); selectClip(clip.client_id); onContextMenu(event, clip) }}
    onKeyDown={event => { if (event.key === 'Enter') { selectClip(clip.client_id); event.stopPropagation() } }}
  >
    <div
      className="pointer-events-none h-full w-full overflow-hidden"
      style={{
        opacity: transform.opacity,
        filter: isBlur
          ? undefined
          : (effectFilter || undefined),

        clipPath: `inset(
      ${crop.top}%
      ${crop.right}%
      ${crop.bottom}%
      ${crop.left}%
    )`,
      }}
    >
      {clip.type === 'video' ? <VideoSource clip={clip} playhead={playhead} playing={playing} muted={muted} />
        : clip.type === 'image' && clip.media_id ? <img className="h-full w-full object-contain" src={fileUrl(clip.media_id)} alt={clip.name} draggable={false} />
          : clip.type === 'text' && clip.props?.shape_kind ? <PreviewShape shape={clip.props.shape_kind} color={clip.color ?? '#a580db'} blurStrength={blurStrength} />
            : clip.type === 'text' ? <div className="flex h-full w-full items-center justify-center whitespace-pre-wrap px-2 text-center font-display text-[clamp(10px,2vw,32px)] font-extrabold leading-snug" style={{ color: clip.color }}>{clip.text || clip.name}</div> : null}
    </div>
    {selected && (
      <PreviewSelection
        locked={locked}
        canCrop={canCrop}
        crop={crop}
        tool={tool}
        scale={transform.scale}
        rotation={transform.rotation}
        flipX={transform.flip_x}
        flipY={transform.flip_y}
        playing={playing}
        dragging={draft !== null}
      />
    )}
  </div>
}
