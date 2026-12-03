import {
    useId,
    useMemo,
    useRef,
    useState,
} from 'react'

import {
    Braces,
    Check,
    Copy,
    AlertCircle,
} from 'lucide-react'

type JsonEditorProps = {
    label?: string
    value: string
    onChange: (value: string) => void
    rows?: number
    disabled?: boolean
    readOnly?: boolean
    description?: string
    className?: string
}

const iconButton = `
  inline-flex h-6 w-6 shrink-0
  items-center justify-center
  rounded-md
  text-gray-500
  dark:text-gray-400
  hover:bg-gray-500/10
  hover:text-violet-600
  dark:hover:text-violet-300
  disabled:opacity-40
  disabled:cursor-not-allowed
`

const tokenPattern =
    /("(?:\\.|[^"\\])*")(\s*:)?|(-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)|\b(true|false|null)\b/g

function highlightJson(source: string) {
    const tokens = []
    let cursor = 0

    const regex = new RegExp(
        tokenPattern.source,
        'g',
    )

    for (const match of source.matchAll(regex)) {
        const index = match.index ?? 0

        if (index > cursor) {
            tokens.push(
                <span key={`text-${cursor}`}>
                    {source.slice(cursor, index)}
                </span>,
            )
        }

        const color = match[1]
            ? match[2]
                ? 'text-rose-600 dark:text-[#f0a0a0]'
                : 'text-blue-700 dark:text-[#9dc4ff]'
            : match[3]
                ? 'text-emerald-700 dark:text-[#a8d8a0]'
                : 'text-violet-600 dark:text-violet-300'

        tokens.push(
            <span
                key={`token-${index}`}
                className={color}
            >
                {match[1] || match[0]}
                {match[2] && (
                    <span className="text-gray-700 dark:text-gray-300">
                        {match[2]}
                    </span>
                )}
            </span>,
        )

        cursor = index + match[0].length
    }

    if (cursor < source.length) {
        tokens.push(
            <span key={`text-${cursor}`}>
                {source.slice(cursor)}
            </span>,
        )
    }

    return tokens
}

export function JsonEditor({
    label,
    value,
    onChange,
    rows = 3,
    disabled = false,
    readOnly = false,
    description,
    className = '',
}: JsonEditorProps) {
    const id = useId()

    const textareaRef =
        useRef<HTMLTextAreaElement>(null)

    const highlightRef =
        useRef<HTMLPreElement>(null)

    const lineNumbersRef =
        useRef<HTMLDivElement>(null)

    const [copied, setCopied] =
        useState(false)

    const [feedback, setFeedback] =
        useState('')

    const validation = useMemo(() => {
        if (!value.trim()) {
            return {
                valid: false,
                message: 'JSON is empty',
            }
        }

        try {
            JSON.parse(value)

            return {
                valid: true,
                message: '',
            }
        } catch (error) {
            return {
                valid: false,
                message:
                    error instanceof Error
                        ? error.message
                        : 'Invalid JSON',
            }
        }
    }, [value])

    const highlighted = useMemo(
        () => highlightJson(value),
        [value],
    )

    const lines = useMemo(
        () => value.split('\n'),
        [value],
    )

    const syncScroll = () => {
        const textarea = textareaRef.current

        if (!textarea) return

        if (highlightRef.current) {
            highlightRef.current.scrollTop =
                textarea.scrollTop

            highlightRef.current.scrollLeft =
                textarea.scrollLeft
        }

        if (lineNumbersRef.current) {
            lineNumbersRef.current.scrollTop =
                textarea.scrollTop
        }
    }

    function formatJson() {
        if (
            disabled ||
            readOnly ||
            !validation.valid
        ) {
            return
        }

        onChange(
            JSON.stringify(
                JSON.parse(value),
                null,
                2,
            ),
        )

        setFeedback('')
        setCopied(false)
    }

    async function copyJson() {
        try {
            await navigator.clipboard.writeText(
                value,
            )

            setCopied(true)
            setFeedback('')
        } catch {
            setCopied(false)

            setFeedback(
                'Clipboard access is unavailable.',
            )
        }
    }

    const editorTypography = `
    m-0 border-0
    font-mono
    text-[11px]
    leading-[18px]
    tracking-normal
    [tab-size:2]
    whitespace-pre
    [overflow-wrap:normal]
    [word-break:normal]
  `

    return (
        <div className={`min-w-0 space-y-1 ${className}`}>

            {/* Header */}

            <div className="flex h-6 min-w-0 items-center gap-1">

                {label && (
                    <label
                        htmlFor={id}
                        title={description ?? label}
                        className="
              min-w-0 flex-1 truncate
              text-[11px]
              font-medium
              text-gray-600
              dark:text-gray-300
            "
                    >
                        {label}
                    </label>
                )}

                {!label && <div className="flex-1" />}

                {value.trim() && !validation.valid && (
                    <span
                        title={validation.message}
                        className="text-rose-500"
                    >
                        <AlertCircle size={12} />
                    </span>
                )}

                <button
                    type="button"
                    title="Format JSON"
                    aria-label="Format JSON"
                    disabled={
                        disabled ||
                        readOnly ||
                        !validation.valid
                    }
                    onClick={formatJson}
                    className={iconButton}
                >
                    <Braces size={14} />
                </button>

                <button
                    type="button"
                    title={copied ? 'Copied' : 'Copy JSON'}
                    aria-label="Copy JSON"
                    disabled={!value}
                    onClick={() => void copyJson()}
                    className={iconButton}
                >
                    {copied
                        ? <Check size={13} className="text-emerald-500" />
                        : <Copy size={13} />
                    }
                </button>

            </div>

            {/* Editor */}

            <div
                className={`
          flex min-w-0 overflow-hidden
          rounded-md border

          ${value.trim() && !validation.valid
                        ? 'border-rose-500/50'
                        : 'border-gray-300/70 dark:border-white/10'
                    }

          bg-gray-500/[0.025]
          dark:bg-black/15

          focus-within:border-violet-500/70
          transition-colors

          ${disabled ? 'opacity-50' : ''}
        `}
            >

                {/* Line numbers */}

                <div
                    ref={lineNumbersRef}
                    aria-hidden="true"
                    className="
            w-8 shrink-0
            overflow-hidden
            border-r border-gray-300/40
            dark:border-white/[0.06]
            bg-gray-500/[0.035]
            py-1.5 pr-2
            text-right
            font-mono
            text-[10px]
            leading-[18px]
            tabular-nums
            text-gray-400
            dark:text-gray-500
          "
                    style={{
                        height: rows * 18 + 24,
                    }}
                >
                    {lines.map((_, index) => (
                        <div key={index}>
                            {index + 1}
                        </div>
                    ))}
                </div>

                {/* Text and highlighting */}

                <div
                    className="relative min-w-0 flex-1"
                    style={{
                        height: rows * 18 + 24,
                    }}
                >

                    <pre
                        ref={highlightRef}
                        aria-hidden="true"
                        className={`
              ${editorTypography}
              pointer-events-none
              absolute inset-0
              overflow-hidden
              px-2 py-1.5
              text-gray-800
              dark:text-gray-200
            `}
                    >
                        {highlighted}
                        {'\n'}
                    </pre>

                    <textarea
                        ref={textareaRef}
                        id={id}
                        aria-label={label ?? 'JSON editor'}
                        aria-invalid={!validation.valid}
                        value={value}
                        disabled={disabled}
                        readOnly={readOnly}
                        rows={rows}
                        wrap="off"
                        spellCheck={false}
                        autoComplete="off"
                        autoCapitalize="off"
                        onScroll={syncScroll}
                        onChange={event => {
                            onChange(event.target.value)
                            setCopied(false)
                            setFeedback('')
                        }}
                        className={`
              ${editorTypography}

              absolute inset-0
              h-full w-full
              resize-none overflow-auto

              bg-transparent

              px-2 py-1.5

              text-transparent

              caret-gray-900
              dark:caret-white

              outline-none

              selection:bg-violet-500/20

              [scrollbar-width:thin]
              [scrollbar-color:var(--cl-scrollbar-thumb,#9ca3af)_transparent]

              disabled:cursor-not-allowed
            `}
                    />

                </div>

            </div>

            {value.trim() && !validation.valid && (
                <p
                    role="alert"
                    className="
            break-words
            text-[10px]
            leading-4
            text-rose-600
            dark:text-rose-400
          "
                >
                    {validation.message}
                </p>
            )}

            {feedback && (
                <p
                    role="status"
                    className="text-[10px] text-gray-500"
                >
                    {feedback}
                </p>
            )}

        </div>
    )
}