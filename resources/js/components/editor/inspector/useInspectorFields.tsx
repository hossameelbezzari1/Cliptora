import { useEditor } from '../../../stores/editorStore'
import type { ClipProperties } from '../../../types/index'

import type {
  InspectorTabProps,
} from './inspectorTypes'

import { NumericField } from './InspectorFields'
import { number } from './inspectorUtils'

export function useInspectorFields({
  clip,
  tracks,
  onAll,
}: InspectorTabProps) {
  const patchClip = useEditor(
    state => state.patchClip,
  )

  const patchProps = useEditor(
    state => state.patchProps,
  )

  const setPlayhead = useEditor(
    state => state.setPlayhead,
  )

  const setPreviewTool = useEditor(
    state => state.setPreviewTool,
  )

  const props = clip.props ?? {}

  const extra = props as ClipProperties & {
    blur_strength?: number
    blurStrength?: number
  }

  const setBlurStrength = (value: number) => {
    patchProps(
      clip.client_id,
      {
        blur_strength: value,
      } as unknown as ClipProperties,
    )
  }

  const shapeKind = String(
    props.shape_kind ?? '',
  )

  const track = tracks.find(item =>
    item.clips.some(
      itemClip =>
        itemClip.client_id === clip.client_id,
    ),
  )

  const locked = Boolean(
    clip.locked || track?.locked,
  )

  const setProp = <
    K extends keyof ClipProperties,
  >(
    key: K,
    value: ClipProperties[K],
  ) => {
    patchProps(
      clip.client_id,
      {
        [key]: value,
      } as ClipProperties,
    )
  }

  const numericProp = (
    label: string,
    key: keyof ClipProperties,
    fallback: number,
    options: {
      min?: number
      max?: number
      step?: number
      unit?: string
    } = {},
  ) => (
    <NumericField
      key={key}
      label={label}
      value={number(props[key], fallback)}
      onChange={value =>
        setProp(
          key,
          value as ClipProperties[typeof key],
        )
      }
      min={options.min}
      max={options.max}
      step={options.step}
      unit={options.unit}
      disabled={locked}
    />
  )

  const openAll = (
    <button
      type="button"
      className="mt-1 text-left text-[11px] text-violet-600 dark:text-[#c8a9fc] hover:underline"
      onClick={onAll}
    >
      More settings →
    </button>
  )

  return {
    patchClip,
    patchProps,

    setPlayhead,
    setPreviewTool,

    props,
    extra,

    setBlurStrength,
    shapeKind,
    track,
    locked,

    setProp,
    numericProp,
    openAll,
  }
}