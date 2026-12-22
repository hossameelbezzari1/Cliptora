import type {
  Clip,
  ClipProperties,
} from '../../../types/index'

export type PreviewTool =
  | 'select'
  | 'move'
  | 'resize'
  | 'rotate'
  | 'scale'
  | 'crop'

export type ObjectTransform = Required<
  Pick<
    ClipProperties,
    | 'x'
    | 'y'
    | 'width'
    | 'height'
    | 'rotation'
    | 'scale'
    | 'opacity'
    | 'flip_x'
    | 'flip_y'
  >
>

export type ResizeHandle =
  | 'nw'
  | 'n'
  | 'ne'
  | 'e'
  | 'se'
  | 's'
  | 'sw'
  | 'w'

export type PointerGesture = {
  resizeHandle?: ResizeHandle
  tool: Exclude<PreviewTool, 'select' | 'crop'>
  startX: number
  startY: number
  centerX: number
  centerY: number
  initial: ObjectTransform
  initialAngle: number
}

export const clamp = (
  value: number,
  minimum: number,
  maximum: number,
): number =>
  Math.min(
    maximum,
    Math.max(minimum, value),
  )

export const round = (
  value: number,
  places = 2,
): number => {
  const factor = 10 ** places

  return Math.round(value * factor) / factor
}

function finite(
  value: unknown,
  fallback: number,
): number {
  return (
    typeof value === 'number' &&
    Number.isFinite(value)
  )
    ? value
    : fallback
}

export function getObjectTransform(
  clip: Clip,
  draft?: Partial<ClipProperties> | null,
): ObjectTransform {
  const text = clip.type === 'text'

  const props = {
    ...clip.props,
    ...draft,
  }

  return {
    x: finite(props.x, text ? 20 : 0),

    y: finite(props.y, text ? 35 : 0),

    width: Math.max(
      0.1,
      finite(props.width, text ? 60 : 100),
    ),

    height: Math.max(
      0.1,
      finite(props.height, text ? 22 : 100),
    ),

    rotation: finite(props.rotation, 0),

    scale: Math.max(
      0.01,
      finite(props.scale, 1),
    ),

    opacity: clamp(
      finite(props.opacity, 1),
      0,
      1,
    ),

    flip_x: Boolean(props.flip_x),

    flip_y: Boolean(props.flip_y),
  }
}

/**
 * Convert a screen-space pointer delta into
 * the object's rotated, scaled and flipped axes.
 */
export function getLocalPointerDelta(
  dx: number,
  dy: number,
  transform: ObjectTransform,
) {
  const angle =
    transform.rotation * Math.PI / 180

  const cos = Math.cos(angle)
  const sin = Math.sin(angle)

  const scale = Math.max(
    0.01,
    Math.abs(transform.scale),
  )

  const flipX =
    transform.flip_x ? -1 : 1

  const flipY =
    transform.flip_y ? -1 : 1

  return {
    x:
      (dx * cos + dy * sin) *
      flipX / scale,

    y:
      (-dx * sin + dy * cos) *
      flipY / scale,
  }
}

export function getTransformDelta(
  gesture: PointerGesture,
  x: number,
  y: number,
  stageWidth: number,
  stageHeight: number,
): Partial<ClipProperties> {
  const {
    initial,
    startX,
    startY,
    centerX,
    centerY,
    tool,
    initialAngle,
  } = gesture

  const sw = Math.max(1, stageWidth)
  const sh = Math.max(1, stageHeight)

  const px = x - startX
  const py = y - startY

  const dx = px / sw * 100
  const dy = py / sh * 100

  // Move

  if (tool === 'move') {
    return {
      x: round(
        clamp(initial.x + dx, -400, 400),
        2,
      ),

      y: round(
        clamp(initial.y + dy, -400, 400),
        2,
      ),
    }
  }

  // Resize

  if (tool === 'resize') {
    const edge = gesture.resizeHandle ?? 'se'

    const local = getLocalPointerDelta(
      px,
      py,
      initial,
    )

    const hx =
      edge.includes('e')
        ? 1
        : edge.includes('w')
          ? -1
          : 0

    const hy =
      edge.includes('s')
        ? 1
        : edge.includes('n')
          ? -1
          : 0

    const width = hx
      ? round(
          clamp(
            initial.width +
            hx * local.x / sw * 100,

            0.1,
            400,
          ),
          2,
        )
      : initial.width

    const height = hy
      ? round(
          clamp(
            initial.height +
            hy * local.y / sh * 100,

            0.1,
            400,
          ),
          2,
        )
      : initial.height

    const scale = Math.max(
      0.01,
      Math.abs(initial.scale),
    )

    const angle =
      initial.rotation * Math.PI / 180

    const cos = Math.cos(angle)
    const sin = Math.sin(angle)

    const flipX =
      initial.flip_x ? -1 : 1

    const flipY =
      initial.flip_y ? -1 : 1

    // Preserve the opposite anchor.

    const shiftX =
      hx *
      (width - initial.width) / 100 *
      sw / 2 *
      scale *
      flipX

    const shiftY =
      hy *
      (height - initial.height) / 100 *
      sh / 2 *
      scale *
      flipY

    const centerShiftX =
      (shiftX * cos - shiftY * sin) /
      sw * 100

    const centerShiftY =
      (shiftX * sin + shiftY * cos) /
      sh * 100

    return {
      width,
      height,

      x: round(
        initial.x +
        centerShiftX -
        (width - initial.width) / 2,
        2,
      ),

      y: round(
        initial.y +
        centerShiftY -
        (height - initial.height) / 2,
        2,
      ),
    }
  }

  // Proportional scale

  if (tool === 'scale') {
    const distanceBefore = Math.hypot(
      startX - centerX,
      startY - centerY,
    )

    const distanceNow = Math.hypot(
      x - centerX,
      y - centerY,
    )

    if (distanceBefore < 1) {
      return {
        scale: initial.scale,
      }
    }

    return {
      scale: round(
        clamp(
          initial.scale *
          distanceNow /
          distanceBefore,

          0.1,
          8,
        ),
        3,
      ),
    }
  }

  // Rotation

  const angleNow = Math.atan2(
    y - centerY,
    x - centerX,
  )

  let angleChange =
    (angleNow - initialAngle) *
    180 / Math.PI

  if (angleChange > 180) {
    angleChange -= 360
  }

  if (angleChange < -180) {
    angleChange += 360
  }

  return {
    rotation: round(
      clamp(
        initial.rotation + angleChange,
        -3600,
        3600,
      ),
      1,
    ),
  }
}

export const resetTransform: Partial<ClipProperties> = {
  x: 0,
  y: 0,
  width: 100,
  height: 100,
  scale: 1,
  rotation: 0,
  flip_x: false,
  flip_y: false,
}

/**
 * Crop value in source percentages.
 * Cropping does not alter timeline duration.
 */
export function calculateCropMargin(
  edge: 'left' | 'right' | 'top' | 'bottom',
  initial: number,
  opposite: number,
  deltaPixels: number,
  mediaPixels: number,
): number {
  const direction =
    edge === 'right' ||
    edge === 'bottom'
      ? -1
      : 1

  const maxCrop = Math.max(
    0,
    95 - opposite,
  )

  return round(
    clamp(
      initial +
      direction *
      deltaPixels /
      Math.max(1, mediaPixels) *
      100,

      0,
      maxCrop,
    ),
    2,
  )
}