import type {
  Tab,
  TabKey,
} from './inspectorTypes'

export function InspectorMenu({
  id,
  tabs,
  current,
  setActive,
}: {
  id: string
  tabs: Tab[]
  current: TabKey
  setActive: (value: TabKey) => void
}) {
  return (
    <nav
      className="cl-inspector-rail"
      role="tablist"
      aria-orientation="vertical"
      aria-label="Clip settings sections"
    >
      {tabs.map(({
        id: tabId,
        label,
        icon: Icon,
      }) => (
        <button
          key={tabId}
          type="button"

          id={`${id}-tab-${tabId}`}

          aria-controls={`${id}-content`}

          aria-selected={current === tabId}

          title={label}

          role="tab"

          className="cl-inspector-tab"

          onClick={() => setActive(tabId)}
        >

          <Icon
            size={19}
            strokeWidth={1.85}
          />

          <span className="cl-inspector-tab-label">
            {label}
          </span>

        </button>
      ))}
    </nav>
  )
}