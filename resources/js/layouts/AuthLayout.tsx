import type { ReactNode } from 'react'
import { Logo } from '../components/common/Logo'
import { ThemeToggle } from '../components/common/ThemeToggle'
import { useAppConfig } from '../lib/appConfig'

type Props = { title: string; subtitle: string; children: ReactNode }

export function AuthLayout({ title, subtitle, children }: Props) {
  const app = useAppConfig()
  return (
    <div className="flex min-h-dvh flex-col bg-[radial-gradient(ellipse_at_top_left,var(--color-violet-100),transparent_50%)] bg-cl-bg dark:bg-cl-dark-bg dark:bg-[radial-gradient(ellipse_at_top_left,#281d40,transparent_50%)]">
      <header className="flex items-center justify-between px-4 py-4 sm:px-8 sm:py-5">
        <Logo />
        <ThemeToggle compact />
      </header>
      <main className="grid flex-1 grid-cols-1 place-items-center px-3 py-3 sm:px-6 sm:py-6">
        <section className="w-full min-w-0 max-w-[480px] rounded-3xl border border-cl-line bg-cl-panel p-5 shadow-[0_16px_55px_-25px_rgba(58,32,100,.28)] sm:p-9 dark:border-cl-dark-line dark:bg-cl-dark-panel">
          <header className="mb-6">
            <h1 className="font-display text-2xl font-extrabold tracking-tight sm:text-3xl">{title}</h1>
            <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">{subtitle}</p>
          </header>
          {children}
        </section>
      </main>
      <footer className="px-4 py-5 text-center text-xs text-slate-600 dark:text-slate-400">
        {app.name} · {app.tagline}
      </footer>
    </div>
  )
}
