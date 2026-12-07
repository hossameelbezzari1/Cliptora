
import {
    useEffect,
    useId,
    useLayoutEffect,
    useMemo,
    useRef,
    useState,
    type CSSProperties,
    type KeyboardEvent,
    type ReactNode,
} from 'react'

import {
    AlertCircle,
    Braces,
    Check,
    Code2,
    Copy,
    ListOrdered,
    Maximize2,
    Minimize2,
    Pencil,
    WrapText,
} from 'lucide-react'

export type JsonEditorProps = {
    label?: string
    value: string
    onChange: (value: string) => void

    rows?: number
    height?: number
    minHeight?: number
    maxHeight?: number

    disabled?: boolean
    readOnly?: boolean

    description?: string
    className?: string
    language?: string
    placeholder?: string

    fontSize?: number
    lineHeight?: number
    tabSize?: number

    wordWrap?: boolean
    autoIndent?: boolean

    showHeader?: boolean
    showLanguage?: boolean
    showCopy?: boolean
    showEdit?: boolean
    showFormat?: boolean
    showWordWrap?: boolean
    showExpand?: boolean
    showLineNumbers?: boolean
    showLineNumbersToggle?: boolean
    showValidation?: boolean

    onWordWrapChange?: (enabled: boolean) => void

    onValidationChange?: (
        valid: boolean,
        message: string,
    ) => void
}

const iconButton = `
    inline-flex size-8 shrink-0
    items-center justify-center
    rounded-lg

    text-[#252525]
    dark:text-[#dedede]

    transition-colors duration-150

    hover:bg-black/[0.07]
    dark:hover:bg-white/[0.08]

    active:bg-black/[0.12]
    dark:active:bg-white/[0.12]

    focus-visible:outline
    focus-visible:outline-2
    focus-visible:outline-violet-400

    disabled:cursor-not-allowed
    disabled:opacity-30
`

const activeButton = `
    bg-black/[0.08]
    dark:bg-white/[0.10]
`

const tokenPattern =
    /("(?:\\.|[^"\\])*")([ \t]*:)?|(-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)|\b(true|false|null)\b/g

function highlightJson(source: string): ReactNode[] {
    const tokens: ReactNode[] = []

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
                ? 'text-[#a15c00] dark:text-[#e5b567]'
                : 'text-[#267d37] dark:text-[#a8d8a0]'
            : match[3]
                ? 'text-[#2457a6] dark:text-[#9dc4ff]'
                : 'text-[#6842b8] dark:text-[#c4a0ff]'

        tokens.push(
            <span key={`token-${index}`}>
                <span className={color}>
                    {match[1] || match[0]}
                </span>

                {match[2] && (
                    <span className="text-[#242424] dark:text-[#dedede]">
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

function validateJson(value: string) {
    if (!value.trim()) {
        return {
            valid: false,
            message: 'JSON is empty.',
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
                    : 'Invalid JSON.',
        }
    }
}

function ToolbarButton({
    title,
    children,
    onClick,
    disabled = false,
    active,
}: {
    title: string
    children: ReactNode
    onClick: () => void
    disabled?: boolean
    active?: boolean
}) {
    return (
        <button
            type="button"
            title={title}
            aria-label={title}
            aria-pressed={active}
            disabled={disabled}
            onClick={onClick}
            className={`
                ${iconButton}
                ${active ? activeButton : ''}
            `}
        >
            {children}
        </button>
    )
}

export function JsonEditor({
    label,
    value,
    onChange,

    rows = 6,
    height,
    minHeight = 100,
    maxHeight = 600,

    disabled = false,
    readOnly = false,

    description,
    className = '',

    language = 'JSON',
    placeholder = 'Enter JSON...',

    fontSize = 12,
    lineHeight,
    tabSize = 2,

    wordWrap = false,
    autoIndent = true,

    showHeader = true,
    showLanguage = true,
    showCopy = true,
    showEdit = true,
    showFormat = true,
    showWordWrap = true,
    showExpand = true,
    showLineNumbers = false,
    showLineNumbersToggle = false,
    showValidation = true,

    onWordWrapChange,
    onValidationChange,
}: JsonEditorProps) {
    const id = useId()

    const textareaRef =
        useRef<HTMLTextAreaElement>(null)

    const highlightRef =
        useRef<HTMLPreElement>(null)

    const copyTimer =
        useRef<ReturnType<typeof setTimeout> | null>(
            null,
        )

    const [copied, setCopied] =
        useState(false)

    const [feedback, setFeedback] =
        useState('')

    const [focused, setFocused] =
        useState(false)

    const [wrap, setWrap] =
        useState(wordWrap)

    const [expanded, setExpanded] =
        useState(false)

    const [lineNumbers, setLineNumbers] =
        useState(showLineNumbers)

    const [viewport, setViewport] = useState<{
        width: number
        height: number
    } | null>(null)

    const locked = disabled || readOnly

    const safeTabSize = Math.max(
        1,
        Math.min(8, Math.floor(tabSize) || 2),
    )

    const actualLineHeight =
        lineHeight ?? Math.ceil(fontSize * 1.65)

    const lines = useMemo(
        () => value.split('\n'),
        [value],
    )

    const highlightedLines = useMemo(
        () => lines.map(highlightJson),
        [lines],
    )

    const validation = useMemo(
        () => validateJson(value),
        [value],
    )

    const gutterWidth = lineNumbers
        ? Math.max(
            36,
            String(lines.length).length * fontSize * 0.65 + 18,
        )
        : 0

    const editorHeight = expanded
        ? 'min(70dvh, 900px)'
        : Math.min(
            maxHeight,
            Math.max(
                minHeight,
                height ??
                    Math.max(rows, lines.length) *
                        actualLineHeight +
                        24,
            ),
        )

    const typography: CSSProperties = {
        fontSize,
        lineHeight: `${actualLineHeight}px`,
        tabSize: safeTabSize,

        fontFamily:
            'ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace',

        fontWeight: 400,
        letterSpacing: 0,
        fontVariantLigatures: 'none',

        paddingTop: 12,
        paddingBottom: 12,
        paddingRight: 16,
        paddingLeft: 16 + gutterWidth,

        whiteSpace: wrap ? 'pre-wrap' : 'pre',

        overflowWrap: wrap
            ? 'anywhere'
            : 'normal',

        wordBreak: 'normal',
        textAlign: 'left',
    }

    const sharedEditorClass = `
        m-0 box-border border-0
        absolute left-0 top-0
        min-w-0 rounded-none
        tracking-normal
    `

    useEffect(() => {
        setWrap(wordWrap)
    }, [wordWrap])

    useEffect(() => {
        setLineNumbers(showLineNumbers)
    }, [showLineNumbers])

    useEffect(() => {
        setCopied(false)
        setFeedback('')
    }, [value])

    useEffect(() => {
        onValidationChange?.(
            validation.valid,
            validation.message,
        )
    }, [
        validation.valid,
        validation.message,
        onValidationChange,
    ])

    useEffect(() => {
        return () => {
            if (copyTimer.current) {
                clearTimeout(copyTimer.current)
            }
        }
    }, [])

    function syncScroll() {
        const textarea = textareaRef.current
        const highlight = highlightRef.current

        if (!textarea || !highlight) return

        highlight.scrollTop =
            textarea.scrollTop

        highlight.scrollLeft =
            textarea.scrollLeft
    }

    /*
     * Keep the highlighted layer aligned with the
     * real textarea, including scrollbar dimensions.
     */

    useLayoutEffect(() => {
        const textarea = textareaRef.current

        if (!textarea) return

        const measure = () => {
            const nextWidth = textarea.clientWidth
            const nextHeight = textarea.clientHeight

            setViewport(previous => {
                if (
                    previous?.width === nextWidth &&
                    previous?.height === nextHeight
                ) {
                    return previous
                }

                return {
                    width: nextWidth,
                    height: nextHeight,
                }
            })
        }

        measure()

        const observer =
            new ResizeObserver(measure)

        observer.observe(textarea)

        return () => observer.disconnect()
    }, [
        value,
        wrap,
        expanded,
        editorHeight,
        lineNumbers,
    ])

    useLayoutEffect(() => {
        syncScroll()
    }, [value, viewport, wrap, expanded])

    function updateValue(next: string) {
        if (locked) return

        onChange(next)
        setCopied(false)
        setFeedback('')
    }

    function toggleWordWrap() {
        const next = !wrap

        setWrap(next)
        onWordWrapChange?.(next)

        if (textareaRef.current && next) {
            textareaRef.current.scrollLeft = 0
        }
    }

    function formatJson() {
        if (locked || !validation.valid) {
            return
        }

        updateValue(
            JSON.stringify(
                JSON.parse(value),
                null,
                safeTabSize,
            ),
        )
    }

    async function copyJson() {
        try {
            await navigator.clipboard.writeText(value)

            setCopied(true)
            setFeedback('')

            if (copyTimer.current) {
                clearTimeout(copyTimer.current)
            }

            copyTimer.current = setTimeout(() => {
                setCopied(false)
            }, 1800)
        } catch {
            setCopied(false)

            setFeedback(
                'Clipboard access is unavailable.',
            )
        }
    }

    function replaceSelection(
        textarea: HTMLTextAreaElement,
        replacement: string,
        cursorOffset = replacement.length,
    ) {
        const start = textarea.selectionStart
        const end = textarea.selectionEnd

        const next =
            value.slice(0, start) +
            replacement +
            value.slice(end)

        updateValue(next)

        requestAnimationFrame(() => {
            textarea.setSelectionRange(
                start + cursorOffset,
                start + cursorOffset,
            )

            syncScroll()
        })
    }

    function handleKeyDown(
        event: KeyboardEvent<HTMLTextAreaElement>,
    ) {
        // Prevent workflow shortcuts from
        // interfering with code editing.

        event.stopPropagation()

        if (locked) return

        const textarea = event.currentTarget

        const start = textarea.selectionStart
        const end = textarea.selectionEnd

        const indent = ' '.repeat(safeTabSize)

        // Format: Shift + Alt + F

        if (
            event.shiftKey &&
            event.altKey &&
            event.key.toLowerCase() === 'f'
        ) {
            event.preventDefault()
            formatJson()
            return
        }

        // Toggle word wrap: Alt + Z

        if (
            event.altKey &&
            !event.ctrlKey &&
            !event.metaKey &&
            event.key.toLowerCase() === 'z'
        ) {
            event.preventDefault()
            toggleWordWrap()
            return
        }

        // Tab indentation

        if (
            event.key === 'Tab' &&
            !event.shiftKey &&
            !event.ctrlKey &&
            !event.metaKey &&
            !event.altKey
        ) {
            event.preventDefault()

            replaceSelection(
                textarea,
                indent + value.slice(start, end),
            )

            return
        }

        // Automatic indentation

        if (
            autoIndent &&
            event.key === 'Enter' &&
            !event.ctrlKey &&
            !event.metaKey &&
            !event.altKey
        ) {
            event.preventDefault()

            const before = value.slice(0, start)
            const after = value.slice(end)

            const currentLine =
                before.split('\n').at(-1) ?? ''

            const currentIndent =
                currentLine.match(/^[ \t]*/)?.[0] ?? ''

            const previous =
                before.trimEnd().slice(-1)

            const next =
                after.trimStart().slice(0, 1)

            const opensBlock =
                previous === '{' ||
                previous === '['

            const closesBlock =
                (previous === '{' && next === '}') ||
                (previous === '[' && next === ']')

            const nextIndent =
                currentIndent +
                (opensBlock ? indent : '')

            if (opensBlock && closesBlock) {
                const replacement =
                    '\n' +
                    nextIndent +
                    '\n' +
                    currentIndent

                replaceSelection(
                    textarea,
                    replacement,
                    nextIndent.length + 1,
                )
            } else {
                replaceSelection(
                    textarea,
                    '\n' + nextIndent,
                )
            }
        }
    }

    const validationMessage =
        feedback ||
        (
            showValidation &&
            value.trim() &&
            !validation.valid
                ? validation.message
                : ''
        )

    return (
        <div
            className={`
                min-w-0 space-y-1.5
                ${className}
            `}
        >
            {/* Optional external label */}

            {label && (
                <label
                    htmlFor={id}
                    title={description ?? label}
                    className="
                        block text-[11px] font-medium
                        text-gray-600
                        dark:text-gray-300
                    "
                >
                    {label}
                </label>
            )}

            {/* Code block container */}

            <div
                className={`
                    relative min-w-0
                    overflow-hidden
                    rounded-2xl border

                    bg-[#e6e6e6]
                    dark:bg-[#242424]

                    transition-colors duration-150

                    ${
                        focused
                            ? `
                                border-black/20
                                dark:border-white/20
                            `
                            : `
                                border-[#d5d5d5]
                                dark:border-white/10
                            `
                    }

                    ${disabled ? 'opacity-50' : ''}
                `}
                onPointerDown={event =>
                    event.stopPropagation()
                }
                onDoubleClick={event =>
                    event.stopPropagation()
                }
            >
                {/* Unified header */}

                {showHeader && (
                    <div
                        role="toolbar"
                        aria-label="JSON editor actions"
                        className="
                            flex min-h-11 min-w-0
                            flex-wrap items-center
                            gap-1 px-2.5 py-1.5
                        "
                    >
                        {/* Edit */}

                        {showEdit && !locked && (
                            <ToolbarButton
                                title="Edit JSON"
                                active={focused}
                                onClick={() => {
                                    textareaRef.current?.focus()
                                }}
                            >
                                <Pencil
                                    size={16}
                                    strokeWidth={1.9}
                                />
                            </ToolbarButton>
                        )}

                        {/* Copy */}

                        {showCopy && (
                            <ToolbarButton
                                title={
                                    copied
                                        ? 'Copied!'
                                        : 'Copy code'
                                }
                                disabled={!value}
                                onClick={() =>
                                    void copyJson()
                                }
                            >
                                {copied ? (
                                    <Check
                                        size={18}
                                        strokeWidth={2}
                                        className="text-emerald-600 dark:text-emerald-400"
                                    />
                                ) : (
                                    <Copy
                                        size={18}
                                        strokeWidth={1.8}
                                    />
                                )}
                            </ToolbarButton>
                        )}

                        {/* Word wrap */}

                        {showWordWrap && (
                            <ToolbarButton
                                title={
                                    wrap
                                        ? 'Disable word wrap (Alt + Z)'
                                        : 'Enable word wrap (Alt + Z)'
                                }
                                active={wrap}
                                onClick={toggleWordWrap}
                            >
                                <WrapText
                                    size={18}
                                    strokeWidth={1.8}
                                />
                            </ToolbarButton>
                        )}

                        {/* Format */}

                        {showFormat && !locked && (
                            <ToolbarButton
                                title="Format JSON (Shift + Alt + F)"
                                disabled={!validation.valid}
                                onClick={formatJson}
                            >
                                <Braces
                                    size={18}
                                    strokeWidth={1.8}
                                />
                            </ToolbarButton>
                        )}

                        {/* Toggle line numbers */}

                        {showLineNumbersToggle && (
                            <ToolbarButton
                                title={
                                    lineNumbers
                                        ? 'Hide line numbers'
                                        : 'Show line numbers'
                                }
                                active={lineNumbers}
                                onClick={() =>
                                    setLineNumbers(current => !current)
                                }
                            >
                                <ListOrdered
                                    size={17}
                                    strokeWidth={1.8}
                                />
                            </ToolbarButton>
                        )}

                        {/* Expand / Restore */}

                        {showExpand && (
                            <ToolbarButton
                                title={
                                    expanded
                                        ? 'Restore editor size'
                                        : 'Expand editor'
                                }
                                active={expanded}
                                onClick={() =>
                                    setExpanded(current => !current)
                                }
                            >
                                {expanded ? (
                                    <Minimize2
                                        size={17}
                                        strokeWidth={1.8}
                                    />
                                ) : (
                                    <Maximize2
                                        size={17}
                                        strokeWidth={1.8}
                                    />
                                )}
                            </ToolbarButton>
                        )}

                        {/* Header feedback */}

                        {validationMessage && (
                            <span
                                role={feedback ? 'status' : 'alert'}
                                title={validationMessage}
                                className="
                                    flex min-w-0 flex-1
                                    items-center gap-1.5
                                    px-1

                                    text-[10px]
                                    text-rose-600
                                    dark:text-rose-400
                                "
                            >
                                <AlertCircle
                                    size={14}
                                    className="shrink-0"
                                />

                                <span
                                    className="
                                        hidden truncate
                                        sm:inline
                                    "
                                >
                                    {validationMessage}
                                </span>

                                <span className="sr-only">
                                    {validationMessage}
                                </span>
                            </span>
                        )}

                        {!validationMessage && (
                            <div className="flex-1" />
                        )}

                        {/* Language indicator */}

                        {showLanguage && (
                            <div
                                className="
                                    ml-auto flex shrink-0
                                    items-center gap-2
                                    px-2

                                    text-[12px]
                                    font-medium

                                    text-[#242424]
                                    dark:text-[#e5e5e5]
                                "
                            >
                                <span>
                                    {language}
                                </span>

                                <Code2
                                    size={18}
                                    strokeWidth={2}
                                />
                            </div>
                        )}
                    </div>
                )}

                {/* Editor body */}

                <div
                    className="
                        relative min-w-0
                        overflow-hidden
                    "
                    style={{
                        height: editorHeight,
                    }}
                >
                    {/* Highlighted code layer */}

                    <pre
                        ref={highlightRef}
                        aria-hidden="true"
                        className={`
                            ${sharedEditorClass}

                            pointer-events-none
                            overflow-hidden

                            text-[#202020]
                            dark:text-[#dedede]
                        `}
                        style={{
                            ...typography,

                            width:
                                viewport?.width ??
                                '100%',

                            height:
                                viewport?.height ??
                                '100%',
                        }}
                    >
                        {highlightedLines.map(
                            (line, index) => (
                                <span
                                    key={index}
                                    className="
                                        relative block
                                    "
                                    style={{
                                        minHeight:
                                            actualLineHeight,
                                    }}
                                >
                                    {lineNumbers && (
                                        <span
                                            className="
                                                pointer-events-none
                                                absolute top-0

                                                select-none
                                                text-right
                                                tabular-nums

                                                text-[#999]
                                                dark:text-[#737373]
                                            "
                                            style={{
                                                left: -gutterWidth,
                                                width: gutterWidth - 10,
                                            }}
                                        >
                                            {index + 1}
                                        </span>
                                    )}

                                    {line.length
                                        ? line
                                        : '\u200b'}
                                </span>
                            ),
                        )}
                    </pre>

                    {/* Actual editable textarea */}

                    <textarea
                        ref={textareaRef}
                        id={id}

                        aria-label={
                            label ?? 'JSON editor'
                        }

                        aria-invalid={
                            !validation.valid
                        }

                        aria-describedby={
                            description
                                ? `${id}-description`
                                : undefined
                        }

                        value={value}

                        disabled={disabled}
                        readOnly={readOnly}

                        placeholder={placeholder}

                        spellCheck={false}
                        autoComplete="off"
                        autoCapitalize="off"

                        wrap={wrap ? 'soft' : 'off'}
                        dir="ltr"

                        onFocus={() =>
                            setFocused(true)
                        }

                        onBlur={() =>
                            setFocused(false)
                        }

                        onScroll={syncScroll}
                        onKeyDown={handleKeyDown}

                        onChange={event =>
                            updateValue(
                                event.target.value,
                            )
                        }

                        style={typography}

                        className={`
                            ${sharedEditorClass}

                            h-full w-full
                            resize-none

                            bg-transparent
                            text-transparent

                            caret-[#202020]
                            dark:caret-white

                            outline-none

                            placeholder:text-[#999]
                            dark:placeholder:text-[#737373]

                            selection:bg-blue-500/20

                            overflow-y-auto

                            ${
                                wrap
                                    ? 'overflow-x-hidden'
                                    : 'overflow-x-auto'
                            }

                            [scrollbar-width:thin]

                            [scrollbar-color:var(--cl-scrollbar-thumb,#a3a3a3)_transparent]

                            disabled:cursor-not-allowed
                        `}
                    />
                </div>
            </div>

            {description && (
                <span
                    id={`${id}-description`}
                    className="sr-only"
                >
                    {description}
                </span>
            )}
        </div>
    )
}

export default JsonEditor
