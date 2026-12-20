import { useState } from 'react'
import { Eye, EyeOff } from 'lucide-react'
import { Field } from '../../components/ui/Field'

type Props = {
  password: string
  confirmation: string
  onPassword: (value: string) => void
  onConfirmation: (value: string) => void
  disabled: boolean
}

export function PasswordFields({ password, confirmation, onPassword, onConfirmation, disabled }: Props) {
  const [visible, setVisible] = useState(false)
  const type = visible ? 'text' : 'password'
  const mismatch = confirmation && password !== confirmation

  return (
    <fieldset disabled={disabled} className="grid min-w-0 gap-3">
      <legend className="sr-only">Choose a password</legend>
      <div className="relative">
        <Field label="New password" name="password" type={type} required autoComplete="new-password"
          minLength={10} maxLength={128} value={password} onChange={e => onPassword(e.target.value)}
          className="pr-12" aria-describedby="password-requirements" />
        <button type="button" onClick={() => setVisible(value => !value)}
          aria-label={visible ? 'Hide passwords' : 'Show passwords'} aria-pressed={visible}
          className="absolute bottom-1 right-1 grid size-10 place-items-center rounded-lg text-slate-500 hover:text-violet-700 dark:text-slate-300 dark:hover:text-violet-300">
          {visible ? <EyeOff size={18} /> : <Eye size={18} />}
        </button>
      </div>
      <p id="password-requirements" className="-mt-1 text-xs text-slate-600 dark:text-slate-400">Use at least 10 characters.</p>
      <Field label="Confirm password" name="password_confirmation" type={type} required autoComplete="new-password"
        minLength={10} maxLength={128} value={confirmation} onChange={e => onConfirmation(e.target.value)}
        aria-invalid={Boolean(mismatch)} aria-describedby={mismatch ? 'password-error' : undefined} />
      {mismatch && <p id="password-error" role="status" className="text-xs text-red-700 dark:text-red-300">Passwords do not match.</p>}
    </fieldset>
  )
}
