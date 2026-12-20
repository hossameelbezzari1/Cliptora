import { useCallback, useState, type ReactNode } from 'react'
import type { HomeTab } from '../../types/home'
import { HomeHeader } from './HomeHeader'
import { HomeSidebar } from './HomeSidebar'

type Props = {
  active: HomeTab
  onTab: (tab: HomeTab) => void
  query: string
  onQuery: (value: string) => void
  onExecutions: () => void
  onMedia: () => void
  onTemplates: () => void
  children: ReactNode
}

export function HomeLayout({ active, onTab, query, onQuery, onExecutions, onMedia, onTemplates, children }: Props) {
  const [sidebar, setSidebar] = useState(false)
  const closeSidebar = useCallback(() => setSidebar(false), [])
  return (
    <div className="min-h-dvh bg-[#f8f8fc] text-slate-950 dark:bg-[#0e0d16] dark:text-white lg:grid lg:grid-cols-[14rem_minmax(0,1fr)]">
      <HomeSidebar active={active} open={sidebar} onClose={closeSidebar} onTab={onTab}
        onExecutions={onExecutions} onMedia={onMedia} onTemplates={onTemplates} />
      <div className="min-w-0">
        <HomeHeader active={active} query={query} onQuery={onQuery} onMenu={() => setSidebar(true)} onExecutions={onExecutions} />
        {children}
      </div>
    </div>
  )
}
