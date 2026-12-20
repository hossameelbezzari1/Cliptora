import { useState, type FormEvent } from 'react'
import { ArrowLeft, CheckCircle2 } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Header } from '../../components/common/Header'
import { Alert, Field } from '../../components/ui/Field'
import { Button } from '../../components/ui/Button'
import { useAuth } from '../../app/AuthProvider'
import { api } from '../../lib/api'

export function ProfilePage() {
  const { user, refresh } = useAuth()
  const [name, setName] = useState(user?.display_name ?? '')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>(null)
  const [saved, setSaved] = useState(false)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    setSaved(false)
    setError(null)
    if (name.trim().length < 2) {
      setError('Enter a display name with at least 2 characters.')
      return
    }

    setBusy(true)
    try {
      await api('/profile', { method: 'PATCH', body: JSON.stringify({ display_name: name.trim() }) })
      const updated = await refresh()
      if (updated) {
        setName(updated.display_name)
        setSaved(true)
      }
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="min-h-dvh bg-cl-bg dark:bg-cl-dark-bg">
      <Header />
      <main className="mx-auto max-w-xl px-4 py-8 sm:py-12">
        <Link to="/dashboard" className="inline-flex items-center gap-2 text-sm font-semibold text-violet-700 hover:underline dark:text-violet-300">
          <ArrowLeft size={17} /> Back to workspace
        </Link>
        <section className="mt-5 rounded-3xl border border-cl-line bg-cl-panel p-5 shadow-sm sm:p-8 dark:border-cl-dark-line dark:bg-cl-dark-panel">
          <h1 className="font-display text-2xl font-extrabold">Your profile</h1>
          <form className="mt-6 grid grid-cols-1 gap-5" onSubmit={submit} aria-busy={busy}>
            <Field label="Display name" name="display_name" autoComplete="nickname" minLength={2} maxLength={120}
              value={name} onChange={e => { setName(e.target.value); setError(null); setSaved(false) }} required disabled={busy} />
            <Field label="Email address" type="email" value={user?.email ?? ''} readOnly />
            <Alert error={error} />
            {saved && <p role="status" className="flex items-center gap-2 text-sm text-emerald-700 dark:text-emerald-300">
              <CheckCircle2 size={17} /> Profile saved.
            </p>}
            <Button type="submit" variant="secondary" disabled={busy || name.trim() === user?.display_name}>
              {busy ? 'Saving…' : 'Save profile'}
            </Button>
          </form>
        </section>
      </main>
    </div>
  )
}
