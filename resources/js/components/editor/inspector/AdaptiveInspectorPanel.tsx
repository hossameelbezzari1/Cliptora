import {
  useEffect,
  useId,
  useMemo,
  useState,
  type ReactNode,
} from 'react'

import {
  useEditor,
} from '../../../stores/editorStore'

import type {
  Kind,
  TabKey,
  InspectorTabProps,
} from './inspectorTypes'

import {
  getKind,
  getTabs,
} from './inspectorUtils'

import {
  InspectorHeader,
} from './InspectorHeader'

import {
  InspectorMenu,
} from './InspectorMenu'

import { GeneralTab } from './tabs/GeneralTab'
import { TransformTab } from './tabs/TransformTab'
import { MediaTab } from './tabs/MediaTab'
import { AudioTab } from './tabs/AudioTab'
import { AppearanceTab } from './tabs/AppearanceTab'
import { PresetStackTab } from './tabs/PresetStackTab'
import { RepeatTab } from './tabs/RepeatTab'
import { ClipCommandsSection } from './ClipCommandsSection'

// ==================================================
// Tab renderer
// ==================================================

function renderTab(
  tab: TabKey,
  props: InspectorTabProps,
) {
  switch (tab) {

    case 'general':
      return <GeneralTab {...props}/>

    case 'transform':
      return <TransformTab {...props}/>

    case 'media':
      return <MediaTab {...props}/>

    case 'audio':
      return <AudioTab {...props}/>

    case 'appearance':
      return <AppearanceTab {...props}/>

    case 'effects':
      return <PresetStackTab {...props} isEffect={true}/>

    case 'animations':
      return <PresetStackTab {...props} isEffect={false}/>

    case 'repeat':
      return <RepeatTab {...props}/>

    case 'commands':
      return <ClipCommandsSection clipId={props.clip.client_id}/>

    default:
      return null
  }
}

// ==================================================
// Adaptive Inspector
// ==================================================

export function AdaptiveInspectorPanel({
  original,
}: {
  original: ReactNode
}) {
  const id = useId().replace(/:/g, '')

  const selectedClipId = useEditor(
    state => state.selectedClipId,
  )

  const tracks = useEditor(
    state => state.tracks,
  )

  const clip = useMemo(
    () =>
      tracks
        .flatMap(track => track.clips)
        .find(
          item =>
            item.client_id === selectedClipId,
        ) ?? null,

    [tracks, selectedClipId],
  )

  const kind = getKind(clip)

  const tabs = useMemo(
    () => getTabs(kind),
    [kind],
  )

  const [active, setActive] =
    useState<TabKey>('general')

  const [previousKind, setPreviousKind] =
    useState<Kind>(kind)

  // Preserve active tab when changing clips
  // of the same type.

  useEffect(() => {
    if (previousKind === kind) return

    setPreviousKind(kind)

    setActive(
      kind === 'none'
        ? 'all'
        : 'general',
    )
  }, [kind, previousKind])

  const current = tabs.some(
    item => item.id === active,
  )
    ? active
    : tabs[0].id

  const selectedTab =
    tabs.find(
      item => item.id === current,
    ) ?? tabs[0]

  return (
    <aside
      aria-label="Clip settings"

      className="
        cl-inspector-root

        relative

        flex h-full w-full min-h-0 min-w-0

        overflow-hidden

        bg-[#f8fafc]
        dark:bg-[#191a20]

        text-gray-900
        dark:text-white

        text-xs
      "

      style={{
        containerType: 'inline-size',
      }}
    >

      <style>{`

        /* ==========================================
           ROOT
        ========================================== */

        .cl-inspector-root {
          display: flex;

          flex-direction: row;

          min-height: 0;
          min-width: 0;

          align-items: stretch;
        }

        /* ==========================================
           MAIN CONTENT
        ========================================== */

        .cl-inspector-content {
          order: 1;

          flex: 1 1 0;

          min-width: 0;
          min-height: 0;

          overflow-y: auto;
          overflow-x: hidden;

          overscroll-behavior: contain;

          scrollbar-width: thin;

          scrollbar-color:
            var(--cl-scrollbar-thumb, #9ca3af)
            transparent;

          container-type: inline-size;
          container-name: inspector-content;
        }

        .cl-inspector-padding {
          min-width: 0;

          padding: 4px 10px 14px;
        }

        .cl-inspector-pair {
          grid-template-columns:
            minmax(0, 1fr);
        }

        /* ==========================================
           RIGHT MENU
        ========================================== */

        .cl-inspector-rail {
          order: 2;

          display: flex;

          flex-direction: column;

          align-items: stretch;

          flex: 0 0 58px;

          width: 58px;

          min-height: 0;

          overflow-y: auto;
          overflow-x: hidden;

          background:
            light-dark(
              #f8fafc,
              #191a20
            );

          border-left:
            1px solid
            light-dark(
              #e2e6eb,
              #ffffff0c
            );

          scrollbar-width: thin;

          scrollbar-color:
            var(--cl-scrollbar-thumb, #9ca3af)
            transparent;

          padding: 4px;
        }

        .cl-inspector-tab {
          position: relative;

          display: flex;

          flex-direction: column;

          align-items: center;

          justify-content: center;

          flex: 0 0 auto;

          gap: 3px;

          width: 100%;

          min-height: 46px;

          padding: 5px 2px;

          margin-bottom: 2px;

          border: 0;

          border-radius: 6px;

          background: transparent;

          color:
            light-dark(
              #78808c,
              #9296a3
            );

          transition:
            background 150ms,
            color 150ms;
        }

        .cl-inspector-tab svg {
          width: 17px;

          height: 17px;
        }

        .cl-inspector-tab:hover {
          background:
            light-dark(
              #eaecef,
              #ffffff08
            );

          color:
            light-dark(
              #343b46,
              #f2edf9
            );
        }

        .cl-inspector-tab[aria-selected="true"] {
          background:
            light-dark(
              #eee7fa,
              #a78bfa1c
            );

          color:
            light-dark(
              #7c3aed,
              #c4a6f8
            );
        }

        .cl-inspector-tab[aria-selected="true"]::after {
          content: '';

          position: absolute;

          right: 0;

          top: 12px;
          bottom: 12px;

          width: 2px;

          border-radius: 3px;

          background: #a78bfa;
        }

        .cl-inspector-tab:focus-visible {
          outline: 2px solid #a78bfa;

          outline-offset: -2px;
        }

        .cl-inspector-tab-label {
          max-width: 100%;

          overflow: hidden;

          text-overflow: ellipsis;

          white-space: nowrap;

          font-size: 9px;

          line-height: 1.1;

          font-weight: 500;

          text-align: center;
        }

        /* ==========================================
           LEGACY CONTENT
        ========================================== */

        .cl-inspector-legacy {
          min-width: 0;

          max-width: 100%;

          overflow-x: hidden;
        }

        .cl-inspector-legacy > aside {
          min-width: 0 !important;

          width: 100% !important;

          max-width: 100% !important;

          height: auto !important;

          min-height: 0 !important;

          overflow: visible !important;

          padding: 0 !important;

          background: transparent !important;

          border: 0 !important;
        }

        /* ==========================================
           RESPONSIVE CONTENT
        ========================================== */

        @container inspector-content (min-width: 270px) {
          .cl-inspector-pair {
            grid-template-columns:
              repeat(2, minmax(0, 1fr));
          }
        }

        @container inspector-content (max-width: 210px) {
          .cl-inspector-padding {
            padding-left: 6px;

            padding-right: 6px;
          }
        }

        /* ==========================================
           RESPONSIVE MENU
        ========================================== */

        @container (max-width: 290px) {

          .cl-inspector-rail {
            flex-basis: 40px;

            width: 40px;

            padding: 3px;
          }

          .cl-inspector-tab {
            min-height: 35px;

            gap: 0;

            padding: 4px 2px;
          }

          .cl-inspector-tab-label {
            display: none;
          }

          .cl-inspector-tab[aria-selected="true"]::after {
            top: 8px;

            bottom: 8px;
          }
        }

        /* ==========================================
           REDUCED MOTION
        ========================================== */

        @media (prefers-reduced-motion: reduce) {
          .cl-inspector-root *,
          .cl-inspector-root *::after {
            transition-duration: 0s !important;
          }
        }

      `}</style>

      {/* ==========================================
          INSPECTOR CONTENT
      ========================================== */}

      <div
        id={`${id}-content`}

        role="tabpanel"

        aria-labelledby={`${id}-tab-${current}`}

        className="cl-inspector-content"
      >

        <InspectorHeader
          clip={clip}

          kind={kind}

          selectedTab={selectedTab}
        />

        <div
          key={`${selectedClipId ?? 'none'}:${current}`}

          className="cl-inspector-padding"
        >

          {current === 'all' || !clip ? (
            <div className="cl-inspector-legacy">
              {original}
            </div>
          ) : (
            renderTab(
              current,
              {
                kind,
                clip,
                tracks,

                onAll: () =>
                  setActive('all'),
              },
            )
          )}

        </div>

      </div>

      {/* ==========================================
          RIGHT INSPECTOR MENU
      ========================================== */}

      <InspectorMenu
        id={id}

        tabs={tabs}

        current={current}

        setActive={setActive}
      />

    </aside>
  )
}