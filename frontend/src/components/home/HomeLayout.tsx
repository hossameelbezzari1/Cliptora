import { useState, type ReactNode } from 'react'
import type { HomeTab } from '../../types/home'
import { HomeHeader } from './HomeHeader'
import { HomeSidebar } from './HomeSidebar'

type Props = { active: HomeTab; onTab: (tab: HomeTab) => void; query: string; onQuery: (value: string) => void; children: ReactNode }
export function HomeLayout({ active, onTab, query, onQuery, children }: Props) {
  const [sidebar, setSidebar] = useState(false)
  return <div className="min-h-dvh bg-[#fbfaff] text-slate-950 dark:bg-[#0e0d16] dark:text-white lg:grid lg:grid-cols-[15rem_minmax(0,1fr)]">
    <HomeSidebar active={active} open={sidebar} onClose={() => setSidebar(false)} onTab={onTab} />
    <div className="min-w-0"><HomeHeader query={query} onQuery={onQuery} onMenu={() => setSidebar(true)} />{children}</div>
  </div>
}
