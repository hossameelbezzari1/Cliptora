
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
    Maximize2,
    Minimize2,
    Pencil,
    WrapText,
    ListOrdered,
    Search,
    ChevronUp,
    ChevronDown,
    X,
} from 'lucide-react'

/* =========================================
   Types
========================================= */

export type CodeLanguage =
    | 'json'
    | 'react'
    | 'jsx'
    | 'tsx'
    | 'javascript'
    | 'js'
    | 'typescript'
    | 'ts'
    | 'html'
    | 'xml'
    | 'css'
    | 'python'
    | 'sql'
    | 'bash'
    | 'text'

export type CodeEditorProps = {
    value: string

    onChange?: (value: string) => void

    label?: string
    description?: string
    placeholder?: string
    className?: string

    language?: CodeLanguage
    languageLabel?: string

    rows?: number
    height?: number
    minHeight?: number
    maxHeight?: number

    fontSize?: number
    lineHeight?: number
    tabSize?: number

    disabled?: boolean
    readOnly?: boolean

    wordWrap?: boolean
    autoIndent?: boolean

    // Loading and AI streaming

    loading?: boolean
    streaming?: boolean

    typingSpeed?: number
    typingChunkSize?: number

    showTypingCursor?: boolean
    autoScroll?: boolean
    lockWhileStreaming?: boolean

    loadingLabel?: string

    onTypingComplete?: () => void
    onStop?: () => void

    showHeader?: boolean
    showLanguage?: boolean
    showCopy?: boolean
    showEdit?: boolean
    showFormat?: boolean
    showWordWrap?: boolean

    showLineNumbers?: boolean
    showLineNumbersToggle?: boolean

    onLineNumbersChange?: (
        enabled: boolean,
    ) => void

    showSearch?: boolean
    searchPlaceholder?: string
    searchCaseSensitive?: boolean
    defaultSearchOpen?: boolean
    defaultSearchQuery?: string

    onSearchChange?: (query: string) => void
    showExpand?: boolean
    showValidation?: boolean

    headerActions?: ReactNode

    onWordWrapChange?: (
        enabled: boolean,
    ) => void

    onValidationChange?: (
        valid: boolean,
        message: string,
    ) => void

    onFormat?: (
        value: string,
        language: CodeLanguage,
    ) => string | Promise<string>
}

type TokenType =
    | 'plain'
    | 'comment'
    | 'keyword'
    | 'string'
    | 'number'
    | 'boolean'
    | 'property'
    | 'function'
    | 'variable'
    | 'tag'
    | 'attribute'
    | 'operator'
    | 'punctuation'
    | 'type'

type CodeToken = {
    type: TokenType
    value: string
}

/* =========================================
   Language configuration
========================================= */

const LANGUAGE_LABELS: Record<
    CodeLanguage,
    string
> = {
    json: 'JSON',
    react: 'React',
    jsx: 'React JSX',
    tsx: 'React TSX',
    javascript: 'JavaScript',
    js: 'JavaScript',
    typescript: 'TypeScript',
    ts: 'TypeScript',
    html: 'HTML',
    xml: 'XML',
    css: 'CSS',
    python: 'Python',
    sql: 'SQL',
    bash: 'Bash',
    text: 'Plain text',
}

/* =========================================
   Syntax colors
========================================= */

const TOKEN_COLORS: Record<
    TokenType,
    string
> = {
    plain:
        'text-[#171717] dark:text-[#e5e5e5]',

    comment:
        'text-[#858585] dark:text-[#929292]',

    keyword:
        'text-[#7541b5] dark:text-[#c4a0ff]',

    string:
        'text-[#267d37] dark:text-[#a8d8a0]',

    number:
        'text-[#2457a6] dark:text-[#9dc4ff]',

    boolean:
        'text-[#7541b5] dark:text-[#c4a0ff]',

    property:
        'text-[#b4781d] dark:text-[#e5b567]',

    function:
        'text-[#2457a6] dark:text-[#9dc4ff]',

    variable:
        'text-[#6842b8] dark:text-[#c4a0ff]',

    tag:
        'text-[#2457a6] dark:text-[#9dc4ff]',

    attribute:
        'text-[#b4781d] dark:text-[#e5b567]',

    operator:
        'text-[#b34378] dark:text-[#e69ac2]',

    punctuation:
        'text-[#171717] dark:text-[#dedede]',

    type:
        'text-[#a56b15] dark:text-[#e5b567]',
}

/* =========================================
   Language keywords
========================================= */

const JS_KEYWORDS = new Set(
    `
    import export default from as
    const let var function return
    async await yield
    if else switch case break continue
    for while do of in
    try catch finally throw
    new delete typeof instanceof void
    class extends super this
    interface type enum namespace
    public private protected readonly
    abstract implements declare
    keyof infer satisfies is
    static get set
    string number boolean any unknown
    never object undefined
    require debugger
    `.trim().split(/\s+/),
)

const PYTHON_KEYWORDS = new Set(
    `
    import from as def class return
    if elif else for while in
    try except finally raise
    with lambda pass break continue
    async await yield
    global nonlocal assert del
    and or not is
    `.trim().split(/\s+/),
)

const SQL_KEYWORDS = new Set(
    `
    SELECT FROM WHERE JOIN INNER LEFT RIGHT
    FULL OUTER ON AS
    INSERT INTO VALUES UPDATE SET DELETE
    CREATE TABLE ALTER DROP DATABASE
    PRIMARY KEY FOREIGN REFERENCES
    GROUP BY ORDER ASC DESC
    HAVING LIMIT OFFSET DISTINCT
    UNION ALL EXISTS BETWEEN IN LIKE
    AND OR NOT IS NULL
    CASE WHEN THEN ELSE END
    INDEX UNIQUE DEFAULT
    `.trim().split(/\s+/),
)

const BASH_KEYWORDS = new Set(
    `
    if then else elif fi
    for while until do done
    case esac function
    export local return exit
    echo cd source read
    `.trim().split(/\s+/),
)

/* =========================================
   JSON tokenizer
========================================= */

function tokenizeJson(
    source: string,
): CodeToken[] {
    const tokens: CodeToken[] = []

    const pattern =
        /"(?:\\[\s\S]|[^"\\])*"?|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|\b(?:true|false|null)\b|[{}[\],:]|\s+|[\s\S]/g

    for (const match of source.matchAll(pattern)) {
        const value = match[0]

        let type: TokenType = 'plain'

        if (value.startsWith('"')) {
            const end =
                (match.index ?? 0) +
                value.length

            const remaining =
                source.slice(end)

            type = /^\s*:/.test(remaining)
                ? 'property'
                : 'string'
        } else if (
            /^(true|false|null)$/.test(value)
        ) {
            type = 'boolean'
        } else if (
            /^-?\d/.test(value)
        ) {
            type = 'number'
        } else if (
            /^[{}[\],:]$/.test(value)
        ) {
            type = 'punctuation'
        }

        tokens.push({
            type,
            value,
        })
    }

    return tokens
}

/* =========================================
   HTML / JSX tag tokenizer
========================================= */

function tokenizeTag(
    source: string,
): CodeToken[] {
    const tokens: CodeToken[] = []

    const pattern =
        /"(?:\\[\s\S]|[^"\\])*"?|'(?:\\[\s\S]|[^'\\])*'?|<\/?|\/?>|[A-Za-z_$][\w$:.-]*|\d+(?:\.\d+)?|[={}()[\].,:]|\s+|[\s\S]/g

    let expectingTag = false
    let expectingValue = false

    for (const match of source.matchAll(pattern)) {
        const value = match[0]

        let type: TokenType = 'plain'

        if (
            value === '<' ||
            value === '</'
        ) {
            expectingTag = true
            expectingValue = false

            type = 'punctuation'
        } else if (
            value === '>' ||
            value === '/>'
        ) {
            type = 'punctuation'
        } else if (
            value.startsWith('"') ||
            value.startsWith("'")
        ) {
            type = 'string'
            expectingValue = false
        } else if (value === '=') {
            type = 'operator'
            expectingValue = true
        } else if (
            /^[A-Za-z_$]/.test(value)
        ) {
            if (expectingTag) {
                type = 'tag'
                expectingTag = false
            } else if (expectingValue) {
                type = 'variable'
                expectingValue = false
            } else {
                type = 'attribute'
            }
        } else if (
            /^\d/.test(value)
        ) {
            type = 'number'
        } else if (
            /^[={}()[\].,:]$/.test(value)
        ) {
            type = 'punctuation'
        }

        tokens.push({
            type,
            value,
        })
    }

    return tokens
}

/* =========================================
   HTML tokenizer
========================================= */

function tokenizeHtml(
    source: string,
): CodeToken[] {
    const tokens: CodeToken[] = []

    const pattern =
        /<!--[\s\S]*?(?:-->|$)|<!DOCTYPE[^>]*>|<\/?[A-Za-z][\w:.-]*(?:"[^"]*"|'[^']*'|[^'">])*>|[^<]+|</gi

    for (const match of source.matchAll(pattern)) {
        const value = match[0]

        if (
            value.startsWith('<!--')
        ) {
            tokens.push({
                type: 'comment',
                value,
            })

            continue
        }

        if (
            /^<!DOCTYPE/i.test(value)
        ) {
            tokens.push({
                type: 'keyword',
                value,
            })

            continue
        }

        if (
            /^<\/?[A-Za-z]/.test(value)
        ) {
            tokens.push(
                ...tokenizeTag(value),
            )

            continue
        }

        tokens.push({
            type: 'plain',
            value,
        })
    }

    return tokens
}

/* =========================================
   JavaScript / React / TypeScript tokenizer
========================================= */

function tokenizeJavaScript(
    source: string,
    jsx = false,
): CodeToken[] {
    const tokens: CodeToken[] = []

    const pattern = jsx
        ? /\/\/[^\n]*|\/\*[\s\S]*?(?:\*\/|$)|"(?:\\[\s\S]|[^"\\])*"?|'(?:\\[\s\S]|[^'\\])*'?|`(?:\\[\s\S]|[^`\\])*`?|<\/?[A-Za-z][\w.:-]*(?:"[^"]*"|'[^']*'|[^'">])*>|<\/?>|(?:0x[\da-fA-F]+|\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)|[A-Za-z_$][\w$]*|===|!==|=>|==|!=|&&|\|\||\?\?|[+\-*\/%=!<>?:&|^~]+|[{}()[\].,;]|\s+|[\s\S]/g

        : /\/\/[^\n]*|\/\*[\s\S]*?(?:\*\/|$)|"(?:\\[\s\S]|[^"\\])*"?|'(?:\\[\s\S]|[^'\\])*'?|`(?:\\[\s\S]|[^`\\])*`?|(?:0x[\da-fA-F]+|\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)|[A-Za-z_$][\w$]*|===|!==|=>|==|!=|&&|\|\||\?\?|[+\-*\/%=!<>?:&|^~]+|[{}()[\].,;]|\s+|[\s\S]/g

    for (const match of source.matchAll(pattern)) {
        const value = match[0]

        let type: TokenType = 'plain'

        const end =
            (match.index ?? 0) +
            value.length

        const remaining =
            source.slice(end)

        if (
            value.startsWith('//') ||
            value.startsWith('/*')
        ) {
            type = 'comment'
        } else if (
            value.startsWith('"') ||
            value.startsWith("'") ||
            value.startsWith('`')
        ) {
            type = 'string'
        } else if (
            jsx &&
            /^<\/?[A-Za-z]/.test(value) &&
            value.endsWith('>')
        ) {
            tokens.push(
                ...tokenizeTag(value),
            )

            continue
        } else if (
            /^(true|false|null)$/.test(value)
        ) {
            type = 'boolean'
        } else if (
            JS_KEYWORDS.has(value)
        ) {
            type = 'keyword'
        } else if (
            /^\d/.test(value)
        ) {
            type = 'number'
        } else if (
            /^[A-Za-z_$][\w$]*$/.test(value)
        ) {
            if (
                /^\s*\(/.test(remaining)
            ) {
                type = 'function'
            } else if (
                /^\s*:/.test(remaining)
            ) {
                type = 'property'
            } else if (
                /^[A-Z]/.test(value)
            ) {
                type = 'type'
            } else {
                type = 'variable'
            }
        } else if (
            /^[+\-*\/%=!<>?:&|^~]+$/.test(value)
        ) {
            type = 'operator'
        } else if (
            /^[{}()[\].,;]$/.test(value)
        ) {
            type = 'punctuation'
        }

        tokens.push({
            type,
            value,
        })
    }

    return tokens
}

/* =========================================
   CSS tokenizer
========================================= */

function tokenizeCss(
    source: string,
): CodeToken[] {
    const tokens: CodeToken[] = []

    const pattern =
        /\/\*[\s\S]*?(?:\*\/|$)|"(?:\\[\s\S]|[^"\\])*"?|'(?:\\[\s\S]|[^'\\])*'?|#[\da-fA-F]{3,8}\b|@[\w-]+|-?\d+(?:\.\d+)?(?:px|rem|em|vh|vw|%|s|ms|deg)?|--[\w-]+|[.#]?[\w-]+|[{}()[\]:;,]|\s+|[\s\S]/g

    for (const match of source.matchAll(pattern)) {
        const value = match[0]

        const end =
            (match.index ?? 0) +
            value.length

        let type: TokenType = 'plain'

        if (
            value.startsWith('/*')
        ) {
            type = 'comment'
        } else if (
            value.startsWith('"') ||
            value.startsWith("'")
        ) {
            type = 'string'
        } else if (
            value.startsWith('@')
        ) {
            type = 'keyword'
        } else if (
            /^-?\d/.test(value) ||
            /^#[\da-fA-F]{3,8}$/.test(value)
        ) {
            type = 'number'
        } else if (
            /^\s*:/.test(source.slice(end))
        ) {
            type = 'property'
        } else if (
            value.startsWith('.') ||
            value.startsWith('#')
        ) {
            type = 'tag'
        } else if (
            /^[{}()[\]:;,]$/.test(value)
        ) {
            type = 'punctuation'
        }

        tokens.push({
            type,
            value,
        })
    }

    return tokens
}

/* =========================================
   Python / SQL / Bash tokenizer
========================================= */

function tokenizeGeneric(
    source: string,
    language: 'python' | 'sql' | 'bash',
): CodeToken[] {
    const tokens: CodeToken[] = []

    const keywords =
        language === 'python'
            ? PYTHON_KEYWORDS
            : language === 'sql'
                ? SQL_KEYWORDS
                : BASH_KEYWORDS

    const pattern =
        language === 'sql'
            ? /--[^\n]*|\/\*[\s\S]*?(?:\*\/|$)|'(?:''|[^'])*'?|"(?:\\.|[^"\\])*"?|\d+(?:\.\d+)?|[A-Za-z_$][\w$]*|[+\-*\/%=!<>?:&|]+|[{}()[\].,;]|\s+|[\s\S]/g

            : /#[^\n]*|"""[\s\S]*?(?:"""|$)|'''[\s\S]*?(?:'''|$)|"(?:\\[\s\S]|[^"\\])*"?|'(?:\\[\s\S]|[^'\\])*'?|\d+(?:\.\d+)?|[A-Za-z_$][\w$]*|[+\-*\/%=!<>?:&|]+|[{}()[\].,;]|\s+|[\s\S]/g

    for (const match of source.matchAll(pattern)) {
        const value = match[0]

        const lookup =
            language === 'sql'
                ? value.toUpperCase()
                : value

        let type: TokenType = 'plain'

        if (
            language === 'sql'
                ? (
                    value.startsWith('--') ||
                    value.startsWith('/*')
                )
                : value.startsWith('#')
        ) {
            type = 'comment'
        } else if (
            value.startsWith('"') ||
            value.startsWith("'")
        ) {
            type = 'string'
        } else if (
            /^(true|false|null|none)$/i.test(value)
        ) {
            type = 'boolean'
        } else if (
            keywords.has(lookup)
        ) {
            type = 'keyword'
        } else if (
            /^\d/.test(value)
        ) {
            type = 'number'
        } else if (
            /^[+\-*\/%=!<>?:&|]+$/.test(value)
        ) {
            type = 'operator'
        } else if (
            /^[{}()[\].,;]$/.test(value)
        ) {
            type = 'punctuation'
        }

        tokens.push({
            type,
            value,
        })
    }

    return tokens
}

/* =========================================
   Language dispatcher
========================================= */

function tokenize(
    source: string,
    language: CodeLanguage,
): CodeToken[] {
    switch (language) {
        case 'json':
            return tokenizeJson(source)

        case 'react':
        case 'jsx':
        case 'tsx':
            return tokenizeJavaScript(
                source,
                true,
            )

        case 'javascript':
        case 'js':
        case 'typescript':
        case 'ts':
            return tokenizeJavaScript(source)

        case 'html':
        case 'xml':
            return tokenizeHtml(source)

        case 'css':
            return tokenizeCss(source)

        case 'python':
        case 'sql':
        case 'bash':
            return tokenizeGeneric(
                source,
                language,
            )

        default:
            return [{
                type: 'plain',
                value: source,
            }]
    }
}

/* =========================================
   Render highlighted code
========================================= */

function highlightCode(
    source: string,
    language: CodeLanguage,
): ReactNode {
    const tokens = tokenize(
        source,
        language,
    )

    // Never display incomplete tokenization.
    if (
        tokens.map(token => token.value).join('') !== source
    ) {
        return source
    }

    return tokens.map((token, index) => (
        <span
            key={index}
            className={TOKEN_COLORS[token.type]}
        >
            {token.value}
        </span>
    ))
}

/* =========================================
   JSON validation
========================================= */

function validateCode(
    value: string,
    language: CodeLanguage,
) {
    if (language !== 'json') {
        return {
            supported: false,
            valid: true,
            message: '',
        }
    }

    try {
        JSON.parse(value)

        return {
            supported: true,
            valid: true,
            message: '',
        }
    } catch (error) {
        return {
            supported: true,
            valid: false,
            message:
                error instanceof Error
                    ? error.message
                    : 'Invalid JSON',
        }
    }
}

/* =========================================
   Toolbar button
========================================= */

function ToolbarButton({
    title,
    children,
    onClick,
    active,
    disabled = false,
}: {
    title: string
    children: ReactNode
    onClick: () => void
    active?: boolean
    disabled?: boolean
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
                inline-flex size-8 shrink-0
                items-center justify-center

                rounded-lg

                text-[#171717]
                dark:text-[#e5e5e5]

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

                ${active
                    ? 'bg-black/[0.08] dark:bg-white/10'
                    : ''
                }
            `}
        >
            {children}
        </button>
    )
}

/* =========================================
   Main CodeEditor component
========================================= */

export function CodeEditor({
    value,
    onChange,

    label,
    description,

    placeholder = 'Enter code...',
    className = '',

    language = 'text',
    languageLabel,

    rows = 6,
    height,
    minHeight = 100,
    maxHeight = 600,

    fontSize = 13,
    lineHeight,
    tabSize = 2,

    disabled = false,
    readOnly = false,

    wordWrap = false,
    autoIndent = true,

    loading = false,
    streaming = false,

    typingSpeed = 20,
    typingChunkSize = 3,

    showTypingCursor = true,
    autoScroll = true,
    lockWhileStreaming = true,

    loadingLabel = 'Generating code...',

    onTypingComplete,
    onStop,

    showHeader = true,
    showLanguage = true,
    showCopy = true,
    showEdit = true,
    showFormat = true,
    showWordWrap = true,

    showLineNumbers = false,
    showLineNumbersToggle = true,

    onLineNumbersChange,

    showSearch = true,
    searchPlaceholder = 'Find in code...',
    searchCaseSensitive = false,
    defaultSearchOpen = false,
    defaultSearchQuery = '',

    onSearchChange,
    showExpand = true,
    showValidation = true,

    headerActions,

    onWordWrapChange,
    onValidationChange,
    onFormat,
}: CodeEditorProps) {
    const id = useId()

    const lineNumbersRef =
        useRef<HTMLDivElement>(null)

    const lineMeasureRef =
        useRef<HTMLDivElement>(null)

    const [lineNumbers, setLineNumbers] =
        useState(showLineNumbers)

    const [lineHeights, setLineHeights] =
        useState<number[]>([])

    useEffect(() => {
        setLineNumbers(showLineNumbers)
    }, [showLineNumbers])

    function toggleLineNumbers() {
        const next = !lineNumbers

        setLineNumbers(next)
        onLineNumbersChange?.(next)
    }

    const searchInputRef =
        useRef<HTMLInputElement>(null)

    const [searchOpen, setSearchOpen] =
        useState(defaultSearchOpen)

    const [searchQuery, setSearchQuery] =
        useState(defaultSearchQuery)

    const [searchIndex, setSearchIndex] =
        useState(0)

    const [matchCase, setMatchCase] =
        useState(searchCaseSensitive)



    const textareaRef =
        useRef<HTMLTextAreaElement>(null)

    const highlightRef =
        useRef<HTMLPreElement>(null)

    const copyTimer =
        useRef<ReturnType<typeof setTimeout> | null>(
            null,
        )

    const latestValueRef = useRef(value)

    const streamingSessionRef = useRef(streaming)

    const typingCompleteRef = useRef(
        onTypingComplete,
    )

    const [displayValue, setDisplayValue] =
        useState(
            streaming ? '' : value,
        )

    const hasStreamingSession =
        streaming || streamingSessionRef.current

    const visibleValue = hasStreamingSession
        ? displayValue
        : value

    const isTyping =
        hasStreamingSession &&
        visibleValue !== value

    const isGenerating =
        loading || streaming || isTyping

    const safeTypingSpeed =
        Math.max(
            1,
            Number.isFinite(typingSpeed)
                ? Math.floor(typingSpeed)
                : 20,
        )

    const safeTypingChunkSize =
        Math.max(
            1,
            Number.isFinite(typingChunkSize)
                ? Math.floor(typingChunkSize)
                : 3,
        )

    useEffect(() => {
        typingCompleteRef.current =
            onTypingComplete
    }, [onTypingComplete])

    /*
     * Animate incoming code without restarting
     * previously displayed content.
     */

    useEffect(() => {
        if (streaming) {
            streamingSessionRef.current = true
        }

        if (!streamingSessionRef.current) {
            setDisplayValue(value)
            return
        }

        /*
         * Handle a new generation or replacement
         * of the incoming source.
         */

        if (!value.startsWith(displayValue)) {
            setDisplayValue('')
            return
        }

        /*
         * All available characters are displayed.
         */

        if (displayValue === value) {
            if (!streaming) {
                streamingSessionRef.current = false

                typingCompleteRef.current?.()
            }

            return
        }

        /*
         * Reveal new characters progressively.
         * Continue draining buffered characters
         * even after streaming becomes false.
         */

        const timer = window.setTimeout(() => {
            const remaining =
                value.slice(displayValue.length)

            const nextChunk = Array.from(remaining)
                .slice(0, safeTypingChunkSize)
                .join('')

            setDisplayValue(current =>
                current + nextChunk,
            )
        }, safeTypingSpeed)

        return () => {
            window.clearTimeout(timer)
        }
    }, [
        value,
        streaming,
        displayValue,
        safeTypingSpeed,
        safeTypingChunkSize,
    ])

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

    const [formatting, setFormatting] =
        useState(false)

    const [viewport, setViewport] =
        useState<{
            width: number
            height: number
        } | null>(null)

    const locked =
        disabled ||
        readOnly ||
        !onChange ||
        isTyping ||
        (
            lockWhileStreaming &&
            (loading || streaming)
        )

    const safeTabSize = Math.max(
        1,
        Math.min(
            8,
            Math.floor(tabSize) || 2,
        ),
    )

    const actualLineHeight =
        lineHeight ??
        Math.ceil(fontSize * 1.7)

    const highlighted = useMemo(
        () => highlightCode(
            visibleValue,
            language,
        ),
        [visibleValue, language],
    )

    const searchSource = visibleValue

    const searchMatches = useMemo(() => {
        if (!searchOpen || !searchQuery) {
            return []
        }

        const source = matchCase
            ? searchSource
            : searchSource.toLowerCase()

        const query = matchCase
            ? searchQuery
            : searchQuery.toLowerCase()

        const matches: {
            start: number
            end: number
        }[] = []

        let cursor = 0

        while (cursor < source.length) {
            const index =
                source.indexOf(query, cursor)

            if (index === -1) break

            matches.push({
                start: index,
                end: index + query.length,
            })

            cursor = index + query.length
        }

        return matches
    }, [
        searchSource,
        searchOpen,
        searchQuery,
        matchCase,
    ])

    const activeSearchIndex =
        searchMatches.length
            ? Math.min(
                searchIndex,
                searchMatches.length - 1,
            )
            : 0

    const searchMatchCount =
        searchMatches.length

    function openSearch() {
        setSearchOpen(true)

        requestAnimationFrame(() => {
            searchInputRef.current?.focus()
            searchInputRef.current?.select()
        })
    }

    function closeSearch() {
        setSearchOpen(false)
        setSearchIndex(0)
        setSearchQuery('')

        onSearchChange?.('')
    }

    function toggleSearch() {
        if (searchOpen) {
            closeSearch()
        } else {
            openSearch()
        }
    }

    function updateSearch(query: string) {
        setSearchQuery(query)
        setSearchIndex(0)

        onSearchChange?.(query)
    }

    function navigateSearch(direction: number) {
        if (!searchMatchCount) return

        setSearchIndex(current => (
            (
                current +
                direction +
                searchMatchCount
            ) % searchMatchCount
        ))
    }

    const searchHighlighted = useMemo(() => {
        if (
            !searchOpen ||
            !searchQuery ||
            !searchMatches.length
        ) {
            return highlighted
        }

        const tokens = tokenize(
            visibleValue,
            language,
        )

        const safeTokens =
            tokens.map(token => token.value).join('') === visibleValue
                ? tokens
                : [{
                    type: 'plain' as TokenType,
                    value: visibleValue,
                }]

        const output: ReactNode[] = []

        let offset = 0
        let key = 0
        let matchCursor = 0

        for (const token of safeTokens) {
            const start = offset
            const end = offset + token.value.length

            let cursor = start

            while (
                matchCursor < searchMatches.length &&
                searchMatches[matchCursor].end <= start
            ) {
                matchCursor++
            }

            let i = matchCursor

            while (i < searchMatches.length) {
                const match = searchMatches[i]

                if (match.start >= end) {
                    break
                }

                const from = Math.max(
                    start,
                    match.start,
                )

                const to = Math.min(
                    end,
                    match.end,
                )

                if (from > cursor) {
                    output.push(
                        <span
                            key={key++}
                            className={TOKEN_COLORS[token.type]}
                        >
                            {visibleValue.slice(
                                cursor,
                                from,
                            )}
                        </span>,
                    )
                }

                if (to > from) {
                    output.push(
                        <span
                            key={key++}
                            className={`
                                ${TOKEN_COLORS[token.type]}

                                ${i === activeSearchIndex
                                    ? 'bg-orange-400/60 dark:bg-orange-500/50'
                                    : 'bg-yellow-300/60 dark:bg-yellow-500/30'
                                }
                            `}
                        >
                            {visibleValue.slice(
                                from,
                                to,
                            )}
                        </span>,
                    )

                    cursor = to
                }

                i++
            }

            if (cursor < end) {
                output.push(
                    <span
                        key={key++}
                        className={TOKEN_COLORS[token.type]}
                    >
                        {visibleValue.slice(
                            cursor,
                            end,
                        )}
                    </span>,
                )
            }

            offset = end
        }

        return output
    }, [
        highlighted,
        visibleValue,
        language,
        searchOpen,
        searchQuery,
        searchMatches,
        activeSearchIndex,
    ])

    const validation = useMemo(
        () => validateCode(
            value,
            language,
        ),
        [value, language],
    )

    const lines = useMemo(
        () => visibleValue.split('\n').length,
        [visibleValue],
    )

    const canFormat =
        language === 'json' ||
        Boolean(onFormat)

    const numberedLines = useMemo(
        () => visibleValue.split('\n'),
        [visibleValue],
    )

    const gutterWidth = Math.max(
        34,
        String(numberedLines.length).length *
            fontSize * 0.65 + 18,
    )

    const editorHeight = expanded
        ? '75dvh'
        : Math.min(
            maxHeight,
            Math.max(
                minHeight,
                height ??
                Math.max(rows, lines) *
                actualLineHeight +
                32,
            ),
        )

    /* =====================================
       Shared typography
    ===================================== */

    const typography: CSSProperties = {
        fontFamily:
            'ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace',

        fontSize,

        lineHeight:
            `${actualLineHeight}px`,

        tabSize: safeTabSize,

        fontWeight: 400,

        letterSpacing: 0,

        fontVariantLigatures: 'none',

        fontKerning: 'none',

        padding: '16px 20px',

        whiteSpace:
            wrap ? 'pre-wrap' : 'pre',

        overflowWrap:
            wrap ? 'anywhere' : 'normal',

        wordBreak: 'normal',

        textAlign: 'left',

        direction: 'ltr',

        textIndent: 0,
    }

    const layerClass = `
        absolute left-0 top-0

        m-0 box-border min-w-0

        rounded-none border-0

        bg-transparent

        tracking-normal
    `

    /* =====================================
       Effects
    ===================================== */

    useEffect(() => {
        setWrap(wordWrap)
    }, [wordWrap])

    useEffect(() => {
        latestValueRef.current = value

        setCopied(false)
        setFeedback('')
    }, [value, language])

    useEffect(() => {
        if (validation.supported) {
            onValidationChange?.(
                validation.valid,
                validation.message,
            )
        }
    }, [
        validation.valid,
        validation.message,
        validation.supported,
        onValidationChange,
    ])

    useEffect(() => {
        return () => {
            if (copyTimer.current) {
                clearTimeout(
                    copyTimer.current,
                )
            }
        }
    }, [])

    /* =====================================
       Scroll synchronization
    ===================================== */

    function syncScroll() {
        const textarea =
            textareaRef.current

        const highlight =
            highlightRef.current

        if (!textarea || !highlight) {
            return
        }

        highlight.scrollTop =
            textarea.scrollTop

        highlight.scrollLeft =
            textarea.scrollLeft

        if (lineNumbersRef.current) {
            lineNumbersRef.current.scrollTop =
                textarea.scrollTop
        }
    }

    useLayoutEffect(() => {
        const textarea =
            textareaRef.current

        if (!textarea) return

        const measure = () => {
            const width =
                textarea.clientWidth

            const height =
                textarea.clientHeight

            setViewport(previous => {
                if (
                    previous?.width === width &&
                    previous?.height === height
                ) {
                    return previous
                }

                return {
                    width,
                    height,
                }
            })
        }

        measure()

        const observer =
            new ResizeObserver(measure)

        observer.observe(textarea)

        return () => {
            observer.disconnect()
        }
    }, [
        value,
        wrap,
        expanded,
        editorHeight,
        fontSize,
        actualLineHeight,
    ])

    useLayoutEffect(() => {
        syncScroll()
    }, [
        visibleValue,
        wrap,
        viewport,
        expanded,
    ])

    /* =====================================
       Streaming auto-scroll
    ===================================== */

    useLayoutEffect(() => {
        if (!autoScroll || !isGenerating) {
            return
        }

        const textarea = textareaRef.current

        if (!textarea) return

        textarea.scrollTop =
            textarea.scrollHeight

        syncScroll()
    }, [
        visibleValue,
        autoScroll,
        isGenerating,
    ])

    /* =====================================
       Update value
    ===================================== */

    function updateValue(
        next: string,
    ) {
        if (locked) return

        latestValueRef.current = next

        onChange?.(next)

        setCopied(false)
        setFeedback('')
    }

    /* =====================================
       Word wrap
    ===================================== */

    useLayoutEffect(() => {
        if (
            !searchOpen ||
            !searchMatches.length ||
            isGenerating
        ) {
            return
        }

        const textarea = textareaRef.current

        if (!textarea) return

        const match =
            searchMatches[activeSearchIndex]

        if (!match) return

        const mirror =
            document.createElement('div')

        const marker =
            document.createElement('span')

        Object.assign(
            mirror.style,
            {
                ...typography,

                fontSize: `${fontSize}px`,

                position: 'fixed',
                left: '-100000px',
                top: '0',
                visibility: 'hidden',

                boxSizing: 'border-box',
                width: `${textarea.clientWidth}px`,

                overflow: 'hidden',

                border: '0',
                margin: '0',
            },
        )

        mirror.textContent =
            visibleValue.slice(0, match.start)

        marker.textContent = '\u200b'

        mirror.appendChild(marker)

        mirror.appendChild(
            document.createTextNode(
                visibleValue.slice(match.start),
            ),
        )

        document.body.appendChild(mirror)

        const markerRect =
            marker.getBoundingClientRect()

        const mirrorRect =
            mirror.getBoundingClientRect()

        const top =
            markerRect.top - mirrorRect.top

        const left =
            markerRect.left - mirrorRect.left

        mirror.remove()

        textarea.scrollTop = Math.max(
            0,
            top - textarea.clientHeight / 2,
        )

        if (!wrap) {
            textarea.scrollLeft = Math.max(
                0,
                left - textarea.clientWidth / 2,
            )
        }

        syncScroll()
    }, [
        searchOpen,
        searchMatches,
        activeSearchIndex,
        wrap,
        isGenerating,
        visibleValue,
        viewport,
        fontSize,
        actualLineHeight,
    ])

    /*
     * Calculate actual visual height of each
     * logical line when word wrap is enabled.
     */

    useLayoutEffect(() => {
        if (!lineNumbers || !wrap) {
            setLineHeights([])
            return
        }

        const textarea = textareaRef.current
        const measure = lineMeasureRef.current

        if (!textarea || !measure) return

        const update = () => {
            const width = Math.max(
                1,
                textarea.clientWidth - 40,
            )

            measure.style.width = `${width}px`

            const heights = Array.from(
                measure.children,
            ).map(element =>
                Math.max(
                    actualLineHeight,
                    element.getBoundingClientRect().height,
                ),
            )

            setLineHeights(previous => {
                if (
                    previous.length === heights.length &&
                    previous.every(
                        (height, index) =>
                            height === heights[index],
                    )
                ) {
                    return previous
                }

                return heights
            })
        }

        update()

        const observer =
            new ResizeObserver(update)

        observer.observe(textarea)

        return () => {
            observer.disconnect()
        }
    }, [
        numberedLines,
        lineNumbers,
        wrap,
        fontSize,
        actualLineHeight,
        safeTabSize,
        viewport,
    ])

    function toggleWordWrap() {
        const next = !wrap

        setWrap(next)

        onWordWrapChange?.(next)

        if (
            textareaRef.current &&
            next
        ) {
            textareaRef.current.scrollLeft = 0
        }
    }

    /* =====================================
       Copy
    ===================================== */

    async function copyCode() {
        try {
            await navigator.clipboard.writeText(
                value,
            )

            setCopied(true)
            setFeedback('')

            if (copyTimer.current) {
                clearTimeout(
                    copyTimer.current,
                )
            }

            copyTimer.current = setTimeout(
                () => {
                    setCopied(false)
                },
                1800,
            )
        } catch {
            setCopied(false)

            setFeedback(
                'Clipboard access is unavailable.',
            )
        }
    }

    /* =====================================
       Format
    ===================================== */

    async function formatCode() {
        if (
            locked ||
            formatting ||
            !canFormat
        ) {
            return
        }

        const original = value

        try {
            setFormatting(true)

            const formatted = onFormat
                ? await onFormat(
                    original,
                    language,
                )
                : JSON.stringify(
                    JSON.parse(original),
                    null,
                    safeTabSize,
                )

            if (
                latestValueRef.current === original
            ) {
                updateValue(formatted)
            }
        } catch (error) {
            setFeedback(
                error instanceof Error
                    ? error.message
                    : 'Could not format code.',
            )
        } finally {
            setFormatting(false)
        }
    }

    /* =====================================
       Insert text at cursor
    ===================================== */

    function replaceSelection(
        textarea: HTMLTextAreaElement,
        replacement: string,
        cursorOffset = replacement.length,
    ) {
        const start =
            textarea.selectionStart

        const end =
            textarea.selectionEnd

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

    /* =====================================
       Keyboard shortcuts
    ===================================== */

    function handleKeyDown(
        event: KeyboardEvent<HTMLTextAreaElement>,
    ) {
        event.stopPropagation()

        if (
            event.nativeEvent.isComposing
        ) {
            return
        }

        // Find in code: Ctrl / Cmd + F

        if (
            showSearch &&
            (event.ctrlKey || event.metaKey) &&
            event.key.toLowerCase() === 'f'
        ) {
            event.preventDefault()
            openSearch()

            return
        }

        if (
            searchOpen &&
            event.key === 'Escape'
        ) {
            event.preventDefault()
            closeSearch()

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

        if (locked || formatting) return

        const textarea =
            event.currentTarget

        const start =
            textarea.selectionStart

        const end =
            textarea.selectionEnd

        const indent =
            ' '.repeat(safeTabSize)

        // Format: Shift + Alt + F

        if (
            event.shiftKey &&
            event.altKey &&
            event.key.toLowerCase() === 'f' &&
            canFormat &&
            !isGenerating
        ) {
            event.preventDefault()

            void formatCode()

            return
        }

        // Escape leaves editor focus.

        if (event.key === 'Escape') {
            textarea.blur()

            return
        }

        // Tab indentation

        if (
            event.key === 'Tab' &&
            !event.shiftKey &&
            !event.altKey &&
            !event.ctrlKey &&
            !event.metaKey
        ) {
            event.preventDefault()

            replaceSelection(
                textarea,
                indent +
                value.slice(start, end),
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

            const before =
                value.slice(0, start)

            const after =
                value.slice(end)

            const currentLine =
                before.split('\n').at(-1) ??
                ''

            const currentIndent =
                currentLine.match(
                    /^[ \t]*/,
                )?.[0] ?? ''

            const previous =
                before.trimEnd().slice(-1)

            const next =
                after.trimStart().slice(0, 1)

            const opensBlock =
                previous === '{' ||
                previous === '[' ||
                previous === '('

            const closesBlock =
                (previous === '{' && next === '}') ||
                (previous === '[' && next === ']') ||
                (previous === '(' && next === ')')

            const nextIndent =
                currentIndent +
                (opensBlock ? indent : '')

            if (
                opensBlock &&
                closesBlock
            ) {
                replaceSelection(
                    textarea,

                    '\n' +
                    nextIndent +
                    '\n' +
                    currentIndent,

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

    /* =====================================
       Header feedback
    ===================================== */

    const validationMessage =
        feedback ||
        (
            showValidation &&
                validation.supported &&
                !validation.valid &&
                value.trim()
                ? validation.message
                : ''
        )

    /* =====================================
       Render
    ===================================== */

    return (
        <div
            className={`
                min-w-0 space-y-1.5
                ${className}
            `}
        >
            {/* Optional label */}

            {label && (
                <label
                    htmlFor={id}
                    title={description ?? label}
                    className="
                        block

                        text-[11px]
                        font-medium

                        text-gray-600
                        dark:text-gray-300
                    "
                >
                    {label}
                </label>
            )}

            {/* Main code block */}

            <div
                className={`
                    nodrag nopan nowheel

                    relative min-w-0
                    overflow-hidden

                    rounded-2xl border

                    bg-[#e6e6e6]
                    dark:bg-[#242424]

                    transition-colors
                    duration-150

                    ${focused
                        ? 'border-black/20 dark:border-white/20'
                        : 'border-[#d5d5d5] dark:border-white/10'
                    }

                    ${disabled
                        ? 'opacity-50'
                        : ''
                    }
                `}
                onPointerDown={event =>
                    event.stopPropagation()
                }
                onDoubleClick={event =>
                    event.stopPropagation()
                }
            >
                {/* =========================
                    Header
                ========================= */}

                {showHeader && (
                    <div
                        role="toolbar"
                        aria-label="Code editor actions"
                        aria-busy={isGenerating}
                        className="
                            flex min-h-12
                            min-w-0 flex-wrap

                            items-center
                            gap-1

                            px-3 py-2
                        "
                    >
                        {/* Loading / Streaming indicator */}

                        {isGenerating && (
                            <div
                                role="status"
                                aria-label={loadingLabel}
                                title={loadingLabel}
                                className="
                                    flex size-8 shrink-0
                                    items-center justify-center
                                "
                            >
                                <span
                                    aria-hidden="true"
                                    className="
                                        block size-[17px]
                                        animate-spin
                                        rounded-full
                                        border-[2.5px]
                                        border-black/20
                                        border-t-[#171717]
                                        border-r-[#171717]
                                        dark:border-white/20
                                        dark:border-t-white
                                        dark:border-r-white
                                        motion-reduce:animate-none
                                    "
                                />
                            </div>
                        )}

                        {/* Optional stop generation */}

                        {isGenerating && onStop && (
                            <ToolbarButton
                                title="Stop generating"
                                onClick={onStop}
                            >
                                <span
                                    aria-hidden="true"
                                    className="
                                        block size-3
                                        rounded-[3px]
                                        bg-current
                                    "
                                />
                            </ToolbarButton>
                        )}

                        {/* Edit */}

                        {showEdit &&
                            !locked &&
                            !isGenerating && (
                            <ToolbarButton
                                title="Edit code"
                                active={focused}
                                disabled={formatting}
                                onClick={() => {
                                    textareaRef.current?.focus()
                                }}
                            >
                                <Pencil
                                    size={18}
                                    strokeWidth={1.8}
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
                                disabled={
                                    !value || isGenerating
                                }
                                onClick={() =>
                                    void copyCode()
                                }
                            >
                                {copied ? (
                                    <Check
                                        size={18}
                                        strokeWidth={2}
                                        className="
                                            text-emerald-600
                                            dark:text-emerald-400
                                        "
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

                        {showFormat &&
                            canFormat &&
                            !isGenerating &&
                            !locked && (
                                <ToolbarButton
                                    title="Format code"
                                    disabled={
                                        formatting ||
                                        (
                                            !onFormat &&
                                            !validation.valid
                                        )
                                    }
                                    onClick={() =>
                                        void formatCode()
                                    }
                                >
                                    <Braces
                                        size={18}
                                        strokeWidth={1.8}
                                    />
                                </ToolbarButton>
                            )}

                        {/* Expand */}

                        {showExpand && (
                            <ToolbarButton
                                title={
                                    expanded
                                        ? 'Restore editor size'
                                        : 'Expand editor'
                                }
                                active={expanded}
                                onClick={() =>
                                    setExpanded(
                                        current => !current,
                                    )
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

                        {/* Custom header actions */}

                        {headerActions}

                        {/* Toggle line numbers */}

                        {showLineNumbersToggle && (
                            <ToolbarButton
                                title={
                                    lineNumbers
                                        ? 'Hide line numbers'
                                        : 'Show line numbers'
                                }
                                active={lineNumbers}
                                onClick={toggleLineNumbers}
                            >
                                <ListOrdered
                                    size={18}
                                    strokeWidth={1.8}
                                />
                            </ToolbarButton>
                        )}

                        {/* Search icon - last toolbar action */}

                        {showSearch && (
                            <ToolbarButton
                                title="Find in code (Ctrl + F)"
                                active={searchOpen}
                                onClick={toggleSearch}
                            >
                                <Search
                                    size={18}
                                    strokeWidth={1.8}
                                />
                            </ToolbarButton>
                        )}

                        {/* Inline search input */}

                        {showSearch && searchOpen && (
                            <div
                                role="search"
                                className="
                                    flex min-w-0 flex-1
                                    basis-40 items-center
                                    gap-0.5 px-1
                                "
                                onPointerDown={event =>
                                    event.stopPropagation()
                                }
                                onKeyDown={event => {
                                    event.stopPropagation()

                                    if (event.key === 'Enter') {
                                        event.preventDefault()

                                        navigateSearch(
                                            event.shiftKey ? -1 : 1,
                                        )
                                    }

                                    if (event.key === 'Escape') {
                                        event.preventDefault()

                                        closeSearch()

                                        textareaRef.current?.focus()
                                    }
                                }}
                            >
                                <input
                                    ref={searchInputRef}
                                    type="text"

                                    aria-label="Find in code"

                                    value={searchQuery}

                                    placeholder={searchPlaceholder}

                                    autoComplete="off"
                                    spellCheck={false}

                                    onChange={event =>
                                        updateSearch(
                                            event.target.value,
                                        )
                                    }

                                    className="
                                        h-8 min-w-0 flex-1

                                        border-0
                                        bg-transparent

                                        px-1

                                        text-[13px]
                                        font-medium

                                        text-[#171717]
                                        dark:text-[#ededed]

                                        caret-[#171717]
                                        dark:caret-white

                                        outline-none
                                        ring-0

                                        placeholder:font-normal
                                        placeholder:text-[#999]
                                        dark:placeholder:text-[#777]

                                        focus:outline-none
                                        focus:ring-0
                                    "
                                />

                                {searchQuery && (
                                    <span
                                        aria-live="polite"
                                        className="
                                            shrink-0 px-1

                                            text-[10px]
                                            tabular-nums

                                            text-[#777]
                                            dark:text-[#aaa]
                                        "
                                    >
                                        {searchMatchCount
                                            ? activeSearchIndex + 1
                                            : 0
                                        }
                                        /
                                        {searchMatchCount}
                                    </span>
                                )}

                                {/* Match case */}

                                <ToolbarButton
                                    title="Match case"
                                    active={matchCase}
                                    onClick={() => {
                                        setMatchCase(current => !current)
                                        setSearchIndex(0)
                                    }}
                                >
                                    <span className="font-mono text-[12px]">
                                        Aa
                                    </span>
                                </ToolbarButton>

                                {/* Previous match */}

                                <ToolbarButton
                                    title="Previous match"
                                    disabled={!searchMatchCount}
                                    onClick={() => navigateSearch(-1)}
                                >
                                    <ChevronUp size={16} />
                                </ToolbarButton>

                                {/* Next match */}

                                <ToolbarButton
                                    title="Next match"
                                    disabled={!searchMatchCount}
                                    onClick={() => navigateSearch(1)}
                                >
                                    <ChevronDown size={16} />
                                </ToolbarButton>

                                {/* Close search */}

                                <ToolbarButton
                                    title="Close search"
                                    onClick={closeSearch}
                                >
                                    <X size={15} />
                                </ToolbarButton>
                            </div>
                        )}

                        {/* Validation */}

                        {validationMessage && (
                            <div
                                role={
                                    feedback
                                        ? 'status'
                                        : 'alert'
                                }
                                title={validationMessage}
                                className="
                                    flex min-w-0
                                    max-w-full

                                    items-center
                                    gap-1.5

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

                                <span className="max-w-40 truncate">
                                    {validationMessage}
                                </span>
                            </div>
                        )}

                        {!searchOpen && (
                            <div className="flex-1" />
                        )}

                        {/* Language */}

                        {showLanguage && (
                            <div
                                className="
                                    ml-auto flex shrink-0

                                    items-center gap-2

                                    px-1

                                    text-[13px]
                                    font-medium

                                    text-[#171717]
                                    dark:text-[#ededed]
                                "
                            >
                                <span>
                                    {languageLabel ??
                                        LANGUAGE_LABELS[language]}
                                </span>

                                <Code2
                                    size={19}
                                    strokeWidth={2}
                                />
                            </div>
                        )}
                    </div>
                )}

                {/* =========================
                    Editor body
                ========================= */}

                <div
                    className="
                        relative flex min-w-0
                        overflow-hidden
                    "
                    style={{
                        height: editorHeight,
                    }}
                >
                    {/* Optional line numbers gutter */}

                    {lineNumbers && (
                        <div
                            ref={lineNumbersRef}
                            aria-hidden="true"
                            className="
                                h-full shrink-0
                                overflow-hidden
                                select-none

                                text-right
                                tabular-nums

                                text-[#999999]
                                dark:text-[#858585]

                                border-r
                                border-black/[0.06]
                                dark:border-white/[0.06]
                            "
                            style={{
                                width: gutterWidth,
                                fontFamily: typography.fontFamily,
                                fontSize: Math.max(10, fontSize - 1),
                                lineHeight: `${actualLineHeight}px`,
                                paddingTop: 16,
                                paddingBottom: 16,
                                paddingRight: 9,
                            }}
                        >
                            {numberedLines.map((_, index) => (
                                <div
                                    key={index}
                                    style={{
                                        height:
                                            wrap
                                                ? lineHeights[index] ??
                                                    actualLineHeight
                                                : actualLineHeight,
                                    }}
                                >
                                    {index + 1}
                                </div>
                            ))}

                            {/* Allow scrolling with the code layer */}

                            <div
                                style={{
                                    height: editorHeight,
                                }}
                            />
                        </div>
                    )}

                    {/* Hidden word-wrap measurement layer */}

                    {lineNumbers && wrap && (
                        <div
                            ref={lineMeasureRef}
                            aria-hidden="true"
                            className="
                                pointer-events-none
                                invisible absolute
                                left-0 top-0
                            "
                            style={{
                                ...typography,
                                padding: 0,
                                margin: 0,
                                whiteSpace: 'pre-wrap',
                                overflowWrap: 'anywhere',
                                wordBreak: 'normal',
                            }}
                        >
                            {numberedLines.map((line, index) => (
                                <div key={index}>
                                    {line || '\u200b'}
                                </div>
                            ))}
                        </div>
                    )}

                    {/* Code layers container */}

                    <div className="relative h-full min-w-0 flex-1">
                    {/* Highlighted code */}

                    <pre
                        ref={highlightRef}
                        aria-hidden="true"
                        className={`
                            ${layerClass}

                            pointer-events-none
                            overflow-hidden

                            text-[#171717]
                            dark:text-[#e5e5e5]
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
                        {searchHighlighted}

                        {showTypingCursor &&
                            isGenerating && (
                                <span
                                    aria-hidden="true"
                                    className="
                                        inline-block
                                        w-0
                                        animate-pulse
                                        border-l-2
                                        border-[#171717]
                                        dark:border-white
                                        align-middle
                                        motion-reduce:animate-none
                                    "
                                    style={{
                                        height:
                                            actualLineHeight * 0.85,
                                    }}
                                />
                            )}

                        {'\n'}
                    </pre>

                    {/* Editable textarea */}

                    <textarea
                        ref={textareaRef}
                        id={id}

                        aria-label={
                            label ??
                            `${LANGUAGE_LABELS[language]} editor`
                        }

                        aria-invalid={
                            !isGenerating &&
                            validation.supported &&
                            !validation.valid
                        }

                        aria-describedby={
                            description
                                ? `${id}-description`
                                : undefined
                        }

                        value={visibleValue}

                        disabled={disabled}

                        readOnly={
                            locked || formatting
                        }

                        placeholder={
                            isGenerating
                                ? ''
                                : placeholder
                        }

                        spellCheck={false}
                        autoComplete="off"
                        autoCapitalize="off"

                        wrap={
                            wrap
                                ? 'soft'
                                : 'off'
                        }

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
                            ${layerClass}

                            h-full w-full

                            resize-none

                            text-transparent

                            caret-[#171717]
                            dark:caret-white

                            outline-none

                            placeholder:text-[#999]
                            dark:placeholder:text-[#737373]

                            selection:bg-blue-500/20

                            overflow-y-auto

                            ${wrap
                                ? 'overflow-x-hidden'
                                : 'overflow-x-auto'
                            }

                            [scrollbar-width:thin]

                            [scrollbar-color:var(--cl-scrollbar-thumb,#a3a3a3)_transparent]

                            [&::-webkit-scrollbar]:w-[7px]
                            [&::-webkit-scrollbar]:h-[7px]

                            [&::-webkit-scrollbar-track]:bg-transparent

                            [&::-webkit-scrollbar-thumb]:rounded-full

                            [&::-webkit-scrollbar-thumb]:bg-[#a3a3a3]

                            dark:[&::-webkit-scrollbar-thumb]:bg-[#595959]

                            [&::-webkit-scrollbar-corner]:bg-transparent

                            disabled:cursor-not-allowed
                        `}
                    />

                    </div>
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

export default CodeEditor
