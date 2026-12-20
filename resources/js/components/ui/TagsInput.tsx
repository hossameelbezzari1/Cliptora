import { useState } from 'react'
import { X } from 'lucide-react'
import { parseTags, tagSeparator } from './tags'

type Props = {
  value: string
  onChange: (value: string) => void
  label?: string
  placeholder?: string
  disabled?: boolean
}

export function TagsInput({ value, onChange, label, placeholder, disabled }: Props) {
  // Keep the unfinished tag in the controlled value too, so closing the form never loses it.
  const [editing, setEditing] = useState<{ value: string; tags: string[]; draft: string } | null>(null)
  const pending = editing?.value === value ? editing : null
  const tags = pending?.tags ?? parseTags(value)
  const draft = pending?.draft ?? ''

  function change(items: string[], text = '') {
    if (disabled) return
    const next = [...items, text].filter(Boolean).join(', ')
    setEditing(text ? { value: next, tags: items, draft: text } : null)
    onChange(next)
  }

  function commit(text: string) {
    change(parseTags([...tags, text].join(',')))
  }

  return (
    <div className="flex min-h-10 min-w-0 flex-wrap items-center gap-1.5 rounded-lg border border-[#dedede] bg-white px-2 py-1.5 focus-within:border-[#9461fc] focus-within:ring-2 focus-within:ring-[#9461fc]/10 dark:border-[#374151] dark:bg-cl-dark-panel">
      {tags.map(tag => (
        <span key={tag} className="inline-flex max-w-full items-center gap-1 rounded-md bg-violet-100 px-2 py-1 text-xs text-violet-800 dark:bg-violet-900/40 dark:text-violet-200">
          <span className="truncate" title={tag}>{tag}</span>
          {!disabled && (
            <button
              type="button"
              aria-label={`Remove tag ${tag}`}
              onMouseDown={event => event.preventDefault()}
              onClick={() => change(tags.filter(item => item !== tag), draft)}
              className="rounded p-0.5 hover:bg-violet-200 dark:hover:bg-violet-800"
            >
              <X size={12} />
            </button>
          )}
        </span>
      ))}
      <input
        aria-label={label || 'Add tag'}
        className="min-w-24 flex-1 bg-transparent px-1 py-1 text-[13px] text-[#272727] outline-none dark:text-white"
        value={draft}
        disabled={disabled}
        placeholder={tags.length ? 'Add another tag' : placeholder || 'Press Enter or comma to add a tag'}
        onChange={event => {
          const text = event.target.value
          if (tagSeparator.test(text)) commit(text)
          else change(tags, text)
        }}
        onPaste={event => {
          const text = event.clipboardData.getData('text')
          if (!tagSeparator.test(text)) return
          event.preventDefault()
          const { selectionStart, selectionEnd } = event.currentTarget
          commit(draft.slice(0, selectionStart ?? draft.length) + text + draft.slice(selectionEnd ?? draft.length))
        }}
        onKeyDown={event => {
          if (event.nativeEvent.isComposing) return
          if (event.key === 'Enter') {
            event.preventDefault()
            commit(draft)
          } else if (event.key === 'Backspace' && !draft && tags.length) {
            change(tags.slice(0, -1))
          }
        }}
        onBlur={() => { if (draft) commit(draft) }}
      />
    </div>
  )
}
