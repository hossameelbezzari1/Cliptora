import type { CSSProperties } from 'react'
import { LockKeyhole } from 'lucide-react'

import type {
  PreviewTool,
  ResizeHandle,
} from './previewGeometry'

type Edge = 'left' | 'right' | 'top' | 'bottom'

type Props = {
  locked: boolean
  canCrop: boolean
  crop: Record<Edge, number>
  tool: PreviewTool
  scale: number
  playing?: boolean
  dragging?: boolean
  rotation?: number
  flipX?: boolean
  flipY?: boolean
}

type Handle = {
  id: ResizeHandle
  x: number
  y: number
  corner: boolean
}

const handles: Handle[] = [
  { id: 'nw', x: 0, y: 0, corner: true },
  { id: 'n', x: 50, y: 0, corner: false },
  { id: 'ne', x: 100, y: 0, corner: true },

  { id: 'w', x: 0, y: 50, corner: false },
  { id: 'e', x: 100, y: 50, corner: false },

  { id: 'sw', x: 0, y: 100, corner: true },
  { id: 's', x: 50, y: 100, corner: false },
  { id: 'se', x: 100, y: 100, corner: true },
]

const edges: Edge[] = [
  'left',
  'right',
  'top',
  'bottom',
]

const hitClass = `
  pointer-events-auto
  absolute
  grid place-items-center
  touch-none
  select-none
`

function resizeCursor(
  handle: Handle,
  rotation: number,
  flipX: boolean,
  flipY: boolean,
): string {
  const x = (handle.x - 50) * (flipX ? -1 : 1)
  const y = (handle.y - 50) * (flipY ? -1 : 1)

  const angle =
    Math.atan2(y, x) * 180 / Math.PI + rotation

  const normalized =
    ((angle % 180) + 180) % 180

  const cursors = [
    'ew-resize',
    'nwse-resize',
    'ns-resize',
    'nesw-resize',
  ]

  return cursors[
    Math.round(normalized / 45) % 4
  ] ?? 'move'
}

export function PreviewSelection({
  locked,
  canCrop,
  crop,
  tool,
  scale,
  playing = false,
  dragging = false,
  rotation = 0,
  flipX = false,
  flipY = false,
}: Props) {
  if (playing) return null

  const safeScale =
    Number.isFinite(scale)
      ? Math.max(0.1, Math.abs(scale))
      : 1

  const inverse = 1 / safeScale

  const color = locked
    ? '#94a3b8'
    : '#9b87f5'

  const cropColor = '#34d399'

  const stroke = inverse

  const dotSize = 6 * inverse
  const hitSize = 16 * inverse

  function handleStyle(
    x: number,
    y: number,
    cursor: string,
  ): CSSProperties {
    return {
      left: `${x}%`,
      top: `${y}%`,
      width: hitSize,
      height: hitSize,
      cursor,
      transform: 'translate(-50%, -50%)',
    }
  }

  // Keep the rotation handle inside the object.
  // The canvas clips anything outside its bounds.

  const rotationDistance = 16 * inverse

  return (
    <div
      data-preview-selection
      aria-hidden="true"
      className="
        pointer-events-none
        absolute inset-0 z-30
      "
      style={{
        containerType: 'size',
      }}
    >

      <style>{`
        .cl-selection-dot {
          display: block;
          box-sizing: border-box;
          pointer-events: none;
        }

        .cl-selection-handle:hover
        .cl-selection-dot {
          background: #9b87f5 !important;
        }

        .cl-crop-handle:hover {
          opacity: .8;
        }

        @container (max-width: 70px) {
          .cl-selection-horizontal {
            display: none !important;
          }
        }

        @container (max-height: 55px) {
          .cl-selection-vertical {
            display: none !important;
          }

          .cl-selection-rotation {
            display: none !important;
          }
        }
      `}</style>

      {/* Selection outline */}

      <div
        className="absolute inset-0"
        style={{
          border: `${stroke}px solid ${color}`,
          boxSizing: 'border-box',
        }}
      />

      {/* Locked object */}

      {locked && (
        <span
          className="
            absolute right-1 top-1
            text-gray-400
          "
          style={{
            transform: `scale(${inverse})`,
            transformOrigin: 'top right',
          }}
        >
          <LockKeyhole size={12}/>
        </span>
      )}

      {/* Crop mode */}

      {!locked && canCrop && (
        <>
          <div
            className="absolute"
            style={{
              left: `${crop.left}%`,
              right: `${crop.right}%`,
              top: `${crop.top}%`,
              bottom: `${crop.bottom}%`,

              border: `${stroke}px solid ${cropColor}`,

              boxSizing: 'border-box',
            }}
          />

          {edges.map(edge => {
            const horizontal =
              edge === 'left' ||
              edge === 'right'

            const centerX =
              (crop.left + 100 - crop.right) / 2

            const centerY =
              (crop.top + 100 - crop.bottom) / 2

            const x =
              edge === 'left'
                ? crop.left
                : edge === 'right'
                  ? 100 - crop.right
                  : centerX

            const y =
              edge === 'top'
                ? crop.top
                : edge === 'bottom'
                  ? 100 - crop.bottom
                  : centerY

            return (
              <span
                key={edge}
                data-preview-handle={`crop-${edge}`}
                title={`Crop ${edge}`}
                className={`${hitClass} cl-crop-handle`}
                style={handleStyle(
                  x,
                  y,
                  horizontal
                    ? 'ew-resize'
                    : 'ns-resize',
                )}
              >
                <span
                  className="
                    pointer-events-none
                    block
                  "
                  style={{
                    width:
                      (horizontal ? 4 : 14) *
                      inverse,

                    height:
                      (horizontal ? 14 : 4) *
                      inverse,

                    background: cropColor,

                    borderRadius: inverse,
                  }}
                />
              </span>
            )
          })}
        </>
      )}

      {/* Transform mode */}

      {!locked && !canCrop && (
        <>
          {handles.map(handle => {
            const responsiveClass =
              handle.corner
                ? ''
                : handle.id === 'n' ||
                    handle.id === 's'
                  ? 'cl-selection-horizontal'
                  : 'cl-selection-vertical'

            return (
              <span
                key={handle.id}
                data-preview-handle={`resize-${handle.id}`}
                title={
                  tool === 'scale'
                    ? 'Scale object'
                    : 'Resize object — Alt to scale'
                }
                className={`
                  ${hitClass}
                  cl-selection-handle
                  ${responsiveClass}
                `}
                style={handleStyle(
                  handle.x,
                  handle.y,
                  resizeCursor(
                    handle,
                    rotation,
                    flipX,
                    flipY,
                  ),
                )}
              >
                <span
                  className="cl-selection-dot"
                  style={{
                    width: dotSize,
                    height: dotSize,
                    border: `${stroke}px solid ${color}`,
                    background: '#ffffff',
                    borderRadius: inverse,
                  }}
                />
              </span>
            )
          })}

          {/* Rotation connector */}

          <span
            className="
              cl-selection-rotation
              absolute left-1/2 top-0
            "
            style={{
              width: stroke,
              height: rotationDistance,
              background: color,
              transform: 'translateX(-50%)',
            }}
          />

          {/* Rotation handle */}

          <span
            data-preview-handle="rotate"
            title="Rotate object"
            className={`
              ${hitClass}
              cl-selection-rotation
              cl-selection-handle
            `}
            style={{
              left: '50%',
              top: rotationDistance,
              width: hitSize,
              height: hitSize,
              cursor: 'crosshair',
              transform: 'translate(-50%, -50%)',
              zIndex: 2,
            }}
          >
            <span
              className="
                cl-selection-dot
                rounded-full
              "
              style={{
                width: 8 * inverse,
                height: 8 * inverse,
                border: `${stroke}px solid ${color}`,
                background: '#ffffff',
              }}
            />
          </span>
        </>
      )}

      {/* Temporary center guides */}

      {dragging &&
        tool === 'move' &&
        !locked &&
        !canCrop && (
          <>
            <span
              className="
                absolute inset-x-0 top-1/2
              "
              style={{
                borderTop:
                  `${stroke}px dashed ${color}`,
                opacity: 0.45,
              }}
            />

            <span
              className="
                absolute inset-y-0 left-1/2
              "
              style={{
                borderLeft:
                  `${stroke}px dashed ${color}`,
                opacity: 0.45,
              }}
            />
          </>
        )}

    </div>
  )
}