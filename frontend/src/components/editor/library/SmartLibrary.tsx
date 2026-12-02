
import type { Tab } from '../sidebar/ToolRail'

import { ComponentsTab } from '../menu/ComponentsTab'
import { VariablesTab } from '../menu/VariablesTab'
import { EffectsTab } from '../menu/EffectsTab'
import { AnimationsTab } from '../menu/AnimationsTab'
import { TransitionsTab } from '../menu/TransitionsTab'

import {
  buttonClass,
  useSmartLibrary,
} from './useSmartLibrary'

export function SmartLibrary({
  active,
}: {
  active: Tab
}) {
  const library = useSmartLibrary()

  const hasOwnScroll =
    active === 'components' ||
    active === 'variables' ||
    active === 'effects' ||
    active === 'animations' ||
    active === 'transitions'

  return (
    <section
      className={`
        flex min-h-0 min-w-0

        flex-1 flex-col

        overscroll-contain

        text-xs

        text-gray-900
        dark:text-white

        ${
          hasOwnScroll
            ? 'overflow-hidden'
            : 'overflow-y-auto p-3'
        }
      `}
    >

      {!hasOwnScroll && (
        <header
          className="
            mb-3 flex shrink-0

            items-center justify-between gap-2
          "
        >
          <strong className="text-sm">
            Library
          </strong>

          <button
            type="button"

            className={buttonClass}

            onClick={() =>
              void library.refresh()
            }
          >
            Refresh
          </button>
        </header>
      )}

      {library.error && (
        <p
          role="alert"

          className="
            m-2 shrink-0

            rounded-lg

            border border-red-200
            dark:border-red-500/20

            bg-red-50
            dark:bg-red-900/20

            p-2

            text-red-700
            dark:text-red-300
          "
        >
          {library.error}
        </p>
      )}

      {active === 'components' && (
        <ComponentsTab library={library}/>
      )}

      {active === 'variables' && (
        <VariablesTab library={library}/>
      )}

      {active === 'effects' && (
        <EffectsTab library={library}/>
      )}

      {active === 'animations' && (
        <AnimationsTab library={library}/>
      )}

      {active === 'transitions' && (
        <TransitionsTab library={library}/>
      )}

    </section>
  )
}
