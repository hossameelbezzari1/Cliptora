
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
    MoreHorizontal,
    Undo2,
    Redo2,
    Download,
    Upload,
    Replace,
    Hash,
    Pause,
    Play,
    SkipForward,
    RotateCcw,
    Save,
    GitCompare,
    ListTree,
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

    fillAvailable?: boolean

    showHeader?: boolean

    showMoreActions?: boolean
    showLanguageSelector?: boolean

    persistSettings?: boolean
    storageKey?: string

    autoCloseBrackets?: boolean
    filename?: string
    originalValue?: string

    historyLimit?: number
    maxImportSize?: number

    onSave?: (value: string) => void
    onRun?: (value: string, language: CodeLanguage) => void

    onRetry?: () => void
    onContinue?: () => void

    onChangeLanguage?: (language: CodeLanguage) => void

    onImport?: (value: string, file: File) => void
    onExport?: (value: string) => void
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

type CodeEditorPreferences = {
    fontSize?: number
    tabSize?: number
    wrap?: boolean
    lineNumbers?: boolean
    autoIndent?: boolean
    autoCloseBrackets?: boolean
}

type CodeHistory = {
    entries: string[]
    index: number
}

function readCodePreferences(
    key: string,
    enabled: boolean,
): CodeEditorPreferences {
    if (!enabled) return {}

    try {
        const data = JSON.parse(
            localStorage.getItem(key) ?? '{}',
        )

        if (!data || typeof data !== 'object') {
            return {}
        }

        return {
            fontSize:
                typeof data.fontSize === 'number'
                    ? Math.min(24, Math.max(10, data.fontSize))
                    : undefined,

            tabSize:
                typeof data.tabSize === 'number'
                    ? Math.min(8, Math.max(1, Math.floor(data.tabSize)))
                    : undefined,

            wrap:
                typeof data.wrap === 'boolean'
                    ? data.wrap
                    : undefined,

            lineNumbers:
                typeof data.lineNumbers === 'boolean'
                    ? data.lineNumbers
                    : undefined,

            autoIndent:
                typeof data.autoIndent === 'boolean'
                    ? data.autoIndent
                    : undefined,

            autoCloseBrackets:
                typeof data.autoCloseBrackets === 'boolean'
                    ? data.autoCloseBrackets
                    : undefined,
        }
    } catch {
        return {}
    }
}

const CODE_EXTENSIONS: Record<CodeLanguage, string> = {
    json: 'json',
    react: 'tsx',
    jsx: 'jsx',
    tsx: 'tsx',
    javascript: 'js',
    js: 'js',
    typescript: 'ts',
    ts: 'ts',
    html: 'html',
    xml: 'xml',
    css: 'css',
    python: 'py',
    sql: 'sql',
    bash: 'sh',
    text: 'txt',
}

const advancedMenuItem = `
    flex w-full min-w-0 items-center gap-2
    rounded-lg px-2.5 py-2
    text-left text-[11px]
    text-[#373737] dark:text-[#dedede]
    hover:bg-black/[0.06]
    dark:hover:bg-white/[0.07]
    transition-colors
    disabled:opacity-35
    disabled:cursor-not-allowed
`

function JsonTreeItem({
    name,
    data,
    depth = 0,
}: {
    name: string
    data: unknown
    depth?: number
}) {
    const isObject =
        data !== null &&
        typeof data === 'object'

    if (!isObject) {
        return (
            <div className="flex min-w-0 items-start gap-2 py-0.5 font-mono text-[11px]">
                <span className="shrink-0 text-amber-700 dark:text-amber-300">
                    {name}:
                </span>

                <span className="min-w-0 break-all text-emerald-700 dark:text-emerald-300">
                    {JSON.stringify(data)}
                </span>
            </div>
        )
    }

    if (depth >= 12) {
        return (
            <div className="text-[11px] text-gray-500">
                {name}: Nested object
            </div>
        )
    }

    const entries = Object.entries(
        data as Record<string, unknown>,
    )

    return (
        <details
            open={depth < 2}
            className="min-w-0 py-0.5"
        >
            <summary className="cursor-pointer select-none font-mono text-[11px]">
                <span className="text-blue-700 dark:text-blue-300">
                    {name}
                </span>

                <span className="ml-2 text-gray-500">
                    {Array.isArray(data)
                        ? `Array(${entries.length})`
                        : `Object(${entries.length})`}
                </span>
            </summary>

            <div className="ml-2 border-l border-black/10 pl-3 dark:border-white/10">
                {entries.slice(0, 300).map(([key, item]) => (
                    <JsonTreeItem
                        key={key}
                        name={key}
                        data={item}
                        depth={depth + 1}
                    />
                ))}

                {entries.length > 300 && (
                    <div className="py-1 text-[10px] text-gray-500">
                        {entries.length - 300} additional entries
                    </div>
                )}
            </div>
        </details>
    )
}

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

    fontSize: initialFontSize = 13,
    lineHeight,
    tabSize: initialTabSize = 2,

    disabled = false,
    readOnly = false,

    wordWrap = false,
    autoIndent: initialAutoIndent = true,

    autoCloseBrackets: initialAutoCloseBrackets = true,

    showMoreActions = true,
    showLanguageSelector = true,

    persistSettings = true,
    storageKey = 'cliptora.code-editor.preferences.v1',

    filename,
    originalValue,

    historyLimit = 60,
    maxImportSize = 5_000_000,

    onSave,
    onRun,

    onRetry,
    onContinue,

    onChangeLanguage,

    onImport,
    onExport,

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

    fillAvailable = false,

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

    const editorRootRef =
        useRef<HTMLDivElement>(null)

    const advancedFileRef =
        useRef<HTMLInputElement>(null)

    const [savedPreferences] = useState(() =>
        readCodePreferences(storageKey, persistSettings),
    )

    const [fontSize, setFontSize] = useState(
        savedPreferences.fontSize ?? initialFontSize,
    )

    const [tabSize, setTabSize] = useState(
        savedPreferences.tabSize ?? initialTabSize,
    )

    const [autoIndent, setAutoIndent] = useState(
        savedPreferences.autoIndent ?? initialAutoIndent,
    )

    const [autoCloseBrackets, setAutoCloseBrackets] =
        useState(
            savedPreferences.autoCloseBrackets ??
                initialAutoCloseBrackets,
        )

    const [moreOpen, setMoreOpen] =
        useState(false)

    const [replaceOpen, setReplaceOpen] =
        useState(false)

    const [replaceQuery, setReplaceQuery] =
        useState('')

    const [gotoLine, setGotoLine] =
        useState('')

    const [fullscreen, setFullscreen] =
        useState(false)

    const [treeOpen, setTreeOpen] =
        useState(false)

    const [diffOpen, setDiffOpen] =
        useState(false)

    const [typingPaused, setTypingPaused] =
        useState(false)

    const [skipTyping, setSkipTyping] =
        useState(false)

    const [, setHistoryVersion] =
        useState(0)

    const baselineRef = useRef(value)

    const historyRef = useRef<CodeHistory>({
        entries: [value],
        index: 0,
    })

    const previousWrapProp = useRef(wordWrap)

    const previousLineNumbersProp =
        useRef(showLineNumbers)

    const lineNumbersRef =
        useRef<HTMLDivElement>(null)

    const lineMeasureRef =
        useRef<HTMLDivElement>(null)

    const [lineNumbers, setLineNumbers] =
        useState(
            savedPreferences.lineNumbers ??
                showLineNumbers,
        )

    const [lineHeights, setLineHeights] =
        useState<number[]>([])

    useEffect(() => {
        if (
            previousLineNumbersProp.current !==
            showLineNumbers
        ) {
            previousLineNumbersProp.current =
                showLineNumbers

            setLineNumbers(showLineNumbers)
        }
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

        if (skipTyping && displayValue !== value) {
            setDisplayValue(value)
            return
        }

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

                setTypingPaused(false)
                setSkipTyping(false)

                typingCompleteRef.current?.()
            }

            return
        }

        /*
         * Reveal new characters progressively.
         * Continue draining buffered characters
         * even after streaming becomes false.
         */

        if (typingPaused && !skipTyping) {
            return
        }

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
        typingPaused,
        skipTyping,
    ])

    const [copied, setCopied] =
        useState(false)

    const [feedback, setFeedback] =
        useState('')

    const [focused, setFocused] =
        useState(false)

    const [wrap, setWrap] =
        useState(savedPreferences.wrap ?? wordWrap)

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

        const escaped = searchQuery.replace(
            /[.*+?^${}()|[\]\\]/g,
            '\\$&',
        )

        const pattern = new RegExp(
            escaped,
            matchCase ? 'gu' : 'giu',
        )

        return Array.from(
            searchSource.matchAll(pattern),
            match => ({
                start: match.index ?? 0,
                end:
                    (match.index ?? 0) +
                    match[0].length,
            }),
        )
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
        setReplaceOpen(false)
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

    const fitContainer =
        fillAvailable && !fullscreen && !expanded

    const editorHeight = fitContainer
        ? undefined
        : fullscreen
        ? 'calc(100dvh - 110px)'
        : expanded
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
        if (previousWrapProp.current !== wordWrap) {
            previousWrapProp.current = wordWrap
            setWrap(wordWrap)
        }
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
        saveHistory = true,
    ) {
        if (locked) return

        if (saveHistory) {
            recordHistory(next)
        }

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

    const advancedLocked =
        locked || isGenerating || formatting

    const comparisonValue =
        originalValue ?? baselineRef.current

    const canUndo =
        historyRef.current.index > 0

    const canRedo =
        historyRef.current.index <
            historyRef.current.entries.length - 1

    const treeData = useMemo(() => {
        if (
            !treeOpen ||
            language !== 'json'
        ) {
            return { ok: false, data: null }
        }

        try {
            return {
                ok: true,
                data: JSON.parse(visibleValue) as unknown,
            }
        } catch {
            return { ok: false, data: null }
        }
    }, [treeOpen, language, visibleValue])

    const diffData = useMemo(() => {
        if (!diffOpen) return null

        const before = comparisonValue.split('\n')
        const after = visibleValue.split('\n')

        let prefix = 0

        while (
            prefix < before.length &&
            prefix < after.length &&
            before[prefix] === after[prefix]
        ) {
            prefix++
        }

        let suffix = 0

        while (
            suffix < before.length - prefix &&
            suffix < after.length - prefix &&
            before[before.length - 1 - suffix] ===
                after[after.length - 1 - suffix]
        ) {
            suffix++
        }

        return {
            prefix,
            removed: before.slice(
                prefix,
                before.length - suffix,
            ),
            added: after.slice(
                prefix,
                after.length - suffix,
            ),
        }
    }, [
        diffOpen,
        comparisonValue,
        visibleValue,
    ])

    useEffect(() => {
        if (!persistSettings) return

        try {
            localStorage.setItem(
                storageKey,
                JSON.stringify({
                    fontSize,
                    tabSize,
                    wrap,
                    lineNumbers,
                    autoIndent,
                    autoCloseBrackets,
                }),
            )
        } catch {
            // Storage is optional.
        }
    }, [
        persistSettings,
        storageKey,
        fontSize,
        tabSize,
        wrap,
        lineNumbers,
        autoIndent,
        autoCloseBrackets,
    ])

    useEffect(() => {
        const handleFullscreen = () => {
            setFullscreen(
                document.fullscreenElement ===
                    editorRootRef.current,
            )
        }

        document.addEventListener(
            'fullscreenchange',
            handleFullscreen,
        )

        return () => {
            document.removeEventListener(
                'fullscreenchange',
                handleFullscreen,
            )
        }
    }, [])

    useEffect(() => {
        if (isGenerating) {
            historyRef.current = {
                entries: [value],
                index: 0,
            }

            setHistoryVersion(current => current + 1)
            return
        }

        const history = historyRef.current

        if (
            history.entries[history.index] !== value
        ) {
            recordHistory(value)
        }
    }, [value, isGenerating])

    function recordHistory(next: string) {
        const history = historyRef.current

        if (
            history.entries[history.index] === next
        ) {
            return
        }

        const limit = Math.max(
            2,
            Math.min(300, Math.floor(historyLimit) || 60),
        )

        const entries = [
            ...history.entries.slice(0, history.index + 1),
            next,
        ].slice(-limit)

        historyRef.current = {
            entries,
            index: entries.length - 1,
        }

        setHistoryVersion(current => current + 1)
    }

    function undoCode() {
        if (advancedLocked) return

        const history = historyRef.current

        if (history.index <= 0) return

        history.index--

        updateValue(
            history.entries[history.index],
            false,
        )

        setHistoryVersion(current => current + 1)
    }

    function redoCode() {
        if (advancedLocked) return

        const history = historyRef.current

        if (
            history.index >=
            history.entries.length - 1
        ) {
            return
        }

        history.index++

        updateValue(
            history.entries[history.index],
            false,
        )

        setHistoryVersion(current => current + 1)
    }

    async function toggleFullscreen() {
        try {
            if (
                document.fullscreenElement ===
                editorRootRef.current
            ) {
                await document.exitFullscreen()
            } else {
                const root = editorRootRef.current

                if (!root?.requestFullscreen) {
                    throw new Error(
                        'Fullscreen is not supported.',
                    )
                }

                await root.requestFullscreen()
            }

            setMoreOpen(false)
        } catch (error) {
            setFeedback(
                error instanceof Error
                    ? error.message
                    : 'Fullscreen is unavailable.',
            )
        }
    }

    function openReplace() {
        if (advancedLocked) return

        setMoreOpen(false)
        setReplaceOpen(true)

        openSearch()
    }

    function replaceCurrentMatch() {
        if (advancedLocked) return

        const match =
            searchMatches[activeSearchIndex]

        if (!match) return

        updateValue(
            value.slice(0, match.start) +
            replaceQuery +
            value.slice(match.end),
        )

        setSearchIndex(0)
    }

    function replaceAllMatches() {
        if (
            advancedLocked ||
            !searchMatches.length
        ) {
            return
        }

        let next = ''
        let offset = 0

        for (const match of searchMatches) {
            next +=
                value.slice(offset, match.start) +
                replaceQuery

            offset = match.end
        }

        next += value.slice(offset)

        updateValue(next)

        setSearchIndex(0)
    }

    function jumpToLine() {
        const textarea = textareaRef.current

        if (!textarea || !gotoLine.trim()) {
            return
        }

        const lines = visibleValue.split('\n')

        const requested = Number(gotoLine)

        if (!Number.isFinite(requested)) return

        const index = Math.max(
            0,
            Math.min(
                lines.length - 1,
                Math.floor(requested) - 1,
            ),
        )

        const offset = lines
            .slice(0, index)
            .reduce(
                (total, line) =>
                    total + line.length + 1,
                0,
            )

        setMoreOpen(false)

        textarea.focus()
        textarea.setSelectionRange(offset, offset)

        requestAnimationFrame(() => {
            let top = index * actualLineHeight

            if (wrap) {
                const mirror =
                    document.createElement('div')

                Object.assign(mirror.style, {
                    ...typography,
                    fontSize: `${fontSize}px`,
                    position: 'fixed',
                    left: '-100000px',
                    visibility: 'hidden',
                    width: `${textarea.clientWidth}px`,
                    boxSizing: 'border-box',
                })

                mirror.textContent =
                    visibleValue.slice(0, offset)

                const marker =
                    document.createElement('span')

                marker.textContent = '\u200b'
                mirror.appendChild(marker)

                document.body.appendChild(mirror)

                top =
                    marker.getBoundingClientRect().top -
                    mirror.getBoundingClientRect().top

                mirror.remove()
            }

            textarea.scrollTop = Math.max(
                0,
                top - textarea.clientHeight / 3,
            )

            syncScroll()
        })
    }

    function downloadCode() {
        const blob = new Blob(
            [visibleValue],
            {
                type: 'text/plain;charset=utf-8',
            },
        )

        const url = URL.createObjectURL(blob)

        const link = document.createElement('a')

        link.href = url

        link.download =
            filename ??
            `code.${CODE_EXTENSIONS[language]}`

        document.body.appendChild(link)

        link.click()
        link.remove()

        window.setTimeout(() => {
            URL.revokeObjectURL(url)
        }, 1000)

        onExport?.(visibleValue)

        setMoreOpen(false)
    }

    async function importCode(file: File) {
        if (advancedLocked) return

        try {
            if (file.size > maxImportSize) {
                throw new Error(
                    'The selected file is too large.',
                )
            }

            const source = await file.text()

            updateValue(source)
            onImport?.(source, file)

            setMoreOpen(false)
        } catch (error) {
            setFeedback(
                error instanceof Error
                    ? error.message
                    : 'Could not import code.',
            )
        }
    }

    function minifyJson() {
        if (
            advancedLocked ||
            language !== 'json' ||
            !validation.valid
        ) {
            return
        }

        updateValue(
            JSON.stringify(JSON.parse(value)),
        )

        setMoreOpen(false)
    }

    function resetPreferences() {
        setFontSize(initialFontSize)
        setTabSize(initialTabSize)

        setWrap(wordWrap)
        setLineNumbers(showLineNumbers)

        setAutoIndent(initialAutoIndent)

        setAutoCloseBrackets(
            initialAutoCloseBrackets,
        )

        onWordWrapChange?.(wordWrap)

        onLineNumbersChange?.(showLineNumbers)
    }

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

        const modifier =
            event.ctrlKey || event.metaKey

        const key = event.key.toLowerCase()

        if (
            modifier &&
            key === 's' &&
            onSave
        ) {
            event.preventDefault()

            if (!advancedLocked) {
                onSave(value)
            }

            return
        }

        if (
            modifier &&
            key === 'h' &&
            showSearch &&
            !advancedLocked
        ) {
            event.preventDefault()
            openReplace()
            return
        }

        if (
            modifier &&
            key === 'g' &&
            showMoreActions
        ) {
            event.preventDefault()
            setMoreOpen(true)
            return
        }

        if (
            modifier &&
            (key === 'z' || key === 'y') &&
            !advancedLocked
        ) {
            event.preventDefault()

            if (key === 'y' || event.shiftKey) {
                redoCode()
            } else {
                undoCode()
            }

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

        /*
         * Basic automatic bracket pairing.
         */

        if (
            autoCloseBrackets &&
            !event.ctrlKey &&
            !event.metaKey &&
            !event.altKey
        ) {
            const pairs: Record<string, string> = {
                '{': '}',
                '[': ']',
                '(': ')',
            }

            const closing =
                pairs[event.key]

            if (closing) {
                event.preventDefault()

                const selected =
                    value.slice(start, end)

                replaceSelection(
                    textarea,
                    event.key + selected + closing,
                    selected.length + 1,
                )

                return
            }

            if (
                start === end &&
                ['}', ']', ')'].includes(event.key) &&
                value[start] === event.key
            ) {
                event.preventDefault()

                textarea.setSelectionRange(
                    start + 1,
                    start + 1,
                )

                return
            }

            if (
                event.key === 'Backspace' &&
                start === end &&
                start > 0 &&
                pairs[value[start - 1]] === value[start]
            ) {
                event.preventDefault()

                updateValue(
                    value.slice(0, start - 1) +
                    value.slice(start + 1),
                )

                requestAnimationFrame(() => {
                    textarea.setSelectionRange(
                        start - 1,
                        start - 1,
                    )
                })

                return
            }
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
            ref={editorRootRef}
            className={`
                min-w-0
                ${fitContainer
                    ? 'flex min-h-0 flex-1 flex-col'
                    : 'space-y-1.5'
                }
                ${fullscreen
                    ? 'h-full w-full overflow-auto bg-white p-4 dark:bg-[#171717]'
                    : ''
                }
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

                    ${fitContainer
                        ? 'flex min-h-0 flex-1 flex-col'
                        : ''
                    }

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
                            flex min-h-12 shrink-0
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

                        {/* AI streaming controls */}

                        {isGenerating &&
                            (streaming || isTyping) && (
                            <>
                                <ToolbarButton
                                    title={
                                        typingPaused
                                            ? 'Resume typing'
                                            : 'Pause typing'
                                    }
                                    active={typingPaused}
                                    disabled={skipTyping}
                                    onClick={() =>
                                        setTypingPaused(current => !current)
                                    }
                                >
                                    {typingPaused
                                        ? <Play size={16} />
                                        : <Pause size={16} />
                                    }
                                </ToolbarButton>

                                <ToolbarButton
                                    title="Show available code immediately"
                                    active={skipTyping}
                                    onClick={() => {
                                        setTypingPaused(false)
                                        setSkipTyping(true)
                                    }}
                                >
                                    <SkipForward size={17} />
                                </ToolbarButton>
                            </>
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

                        {/* More actions */}

                        {showMoreActions && (
                            <ToolbarButton
                                title="More actions"
                                active={moreOpen}
                                onClick={() =>
                                    setMoreOpen(current => !current)
                                }
                            >
                                <MoreHorizontal size={19} />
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

                        {/* Find and replace panel */}

                        {searchOpen && replaceOpen && (
                            <div className="order-last flex w-full min-w-0 flex-wrap items-center gap-1 px-1">
                                <input
                                    aria-label="Replace with"
                                    value={replaceQuery}
                                    onChange={event =>
                                        setReplaceQuery(event.target.value)
                                    }
                                    placeholder="Replace with..."
                                    spellCheck={false}
                                    className="h-8 min-w-24 flex-1 border-0 bg-transparent px-2 text-xs outline-none"
                                    onKeyDown={event => {
                                        event.stopPropagation()

                                        if (event.key === 'Enter') {
                                            event.preventDefault()
                                            replaceCurrentMatch()
                                        }

                                        if (event.key === 'Escape') {
                                            setReplaceOpen(false)
                                        }
                                    }}
                                />

                                <button
                                    type="button"
                                    disabled={
                                        advancedLocked ||
                                        !searchMatchCount
                                    }
                                    onClick={replaceCurrentMatch}
                                    className="rounded-lg px-2 py-1.5 text-[11px] hover:bg-black/5 dark:hover:bg-white/10 disabled:opacity-30"
                                >
                                    Replace
                                </button>

                                <button
                                    type="button"
                                    disabled={
                                        advancedLocked ||
                                        !searchMatchCount
                                    }
                                    onClick={replaceAllMatches}
                                    className="rounded-lg px-2 py-1.5 text-[11px] hover:bg-black/5 dark:hover:bg-white/10 disabled:opacity-30"
                                >
                                    Replace All
                                </button>

                                <ToolbarButton
                                    title="Close replace"
                                    onClick={() => setReplaceOpen(false)}
                                >
                                    <X size={15} />
                                </ToolbarButton>
                            </div>
                        )}

                        {/* Advanced settings and actions */}

                        {moreOpen && showMoreActions && (
                            <div
                                className="
                                    order-last w-full min-w-0
                                    rounded-xl border border-black/10
                                    bg-white/70 p-2
                                    dark:border-white/10
                                    dark:bg-black/15
                                "
                                onKeyDown={event =>
                                    event.stopPropagation()
                                }
                            >
                                <input
                                    ref={advancedFileRef}
                                    type="file"
                                    hidden
                                    onChange={event => {
                                        const file =
                                            event.target.files?.[0]

                                        if (file) {
                                            void importCode(file)
                                        }

                                        event.target.value = ''
                                    }}
                                />

                                <div className="grid grid-cols-1 gap-0.5 sm:grid-cols-2">

                                    <button
                                        type="button"
                                        disabled={!canUndo || advancedLocked}
                                        onClick={undoCode}
                                        className={advancedMenuItem}
                                    >
                                        <Undo2 size={15} />
                                        <span className="flex-1">Undo</span>
                                        <small className="text-gray-400">Ctrl+Z</small>
                                    </button>

                                    <button
                                        type="button"
                                        disabled={!canRedo || advancedLocked}
                                        onClick={redoCode}
                                        className={advancedMenuItem}
                                    >
                                        <Redo2 size={15} />
                                        <span className="flex-1">Redo</span>
                                        <small className="text-gray-400">Ctrl+Y</small>
                                    </button>

                                    {showSearch && (
                                        <button
                                            type="button"
                                            disabled={advancedLocked}
                                            onClick={openReplace}
                                            className={advancedMenuItem}
                                        >
                                            <Replace size={15} />
                                            <span className="flex-1">Find and replace</span>
                                            <small className="text-gray-400">Ctrl+H</small>
                                        </button>
                                    )}

                                    <button
                                        type="button"
                                        onClick={() => void toggleFullscreen()}
                                        className={advancedMenuItem}
                                    >
                                        {fullscreen
                                            ? <Minimize2 size={15} />
                                            : <Maximize2 size={15} />
                                        }

                                        {fullscreen
                                            ? 'Exit fullscreen'
                                            : 'Fullscreen'
                                        }
                                    </button>

                                    <button
                                        type="button"
                                        disabled={advancedLocked}
                                        onClick={() =>
                                            advancedFileRef.current?.click()
                                        }
                                        className={advancedMenuItem}
                                    >
                                        <Upload size={15} />
                                        Import file
                                    </button>

                                    <button
                                        type="button"
                                        disabled={!visibleValue}
                                        onClick={downloadCode}
                                        className={advancedMenuItem}
                                    >
                                        <Download size={15} />
                                        Download code
                                    </button>

                                    {language === 'json' && (
                                        <>
                                            <button
                                                type="button"
                                                disabled={
                                                    advancedLocked ||
                                                    !validation.valid
                                                }
                                                onClick={minifyJson}
                                                className={advancedMenuItem}
                                            >
                                                <Braces size={15} />
                                                Minify JSON
                                            </button>

                                            <button
                                                type="button"
                                                onClick={() => {
                                                    setTreeOpen(current => !current)
                                                    setDiffOpen(false)
                                                    setMoreOpen(false)
                                                }}
                                                className={advancedMenuItem}
                                            >
                                                <ListTree size={15} />

                                                {treeOpen
                                                    ? 'Hide JSON tree'
                                                    : 'JSON tree'
                                                }
                                            </button>
                                        </>
                                    )}

                                    <button
                                        type="button"
                                        onClick={() => {
                                            setDiffOpen(current => !current)
                                            setTreeOpen(false)
                                            setMoreOpen(false)
                                        }}
                                        className={advancedMenuItem}
                                    >
                                        <GitCompare size={15} />

                                        {diffOpen
                                            ? 'Hide changes'
                                            : 'Compare changes'
                                        }
                                    </button>

                                    {onSave && (
                                        <button
                                            type="button"
                                            disabled={advancedLocked}
                                            onClick={() => onSave(value)}
                                            className={advancedMenuItem}
                                        >
                                            <Save size={15} />
                                            Save code
                                        </button>
                                    )}

                                    {onRun && (
                                        <button
                                            type="button"
                                            disabled={isGenerating || disabled}
                                            onClick={() =>
                                                onRun(value, language)
                                            }
                                            className={advancedMenuItem}
                                        >
                                            <Play size={15} />
                                            Run code
                                        </button>
                                    )}

                                    {onRetry && (
                                        <button
                                            type="button"
                                            disabled={isGenerating || disabled}
                                            onClick={onRetry}
                                            className={advancedMenuItem}
                                        >
                                            <RotateCcw size={15} />
                                            Retry generation
                                        </button>
                                    )}

                                    {onContinue && (
                                        <button
                                            type="button"
                                            disabled={isGenerating || disabled}
                                            onClick={onContinue}
                                            className={advancedMenuItem}
                                        >
                                            <Play size={15} />
                                            Continue generation
                                        </button>
                                    )}
                                </div>

                                {/* Go to line */}

                                <div className="mt-2 flex items-center gap-2 border-t border-black/10 pt-2 dark:border-white/10">
                                    <Hash size={15} />

                                    <input
                                        type="number"
                                        min={1}
                                        aria-label="Go to line"
                                        value={gotoLine}
                                        onChange={event =>
                                            setGotoLine(event.target.value)
                                        }
                                        placeholder="Go to line..."
                                        onKeyDown={event => {
                                            if (event.key === 'Enter') {
                                                event.preventDefault()
                                                jumpToLine()
                                            }
                                        }}
                                        className="h-8 min-w-0 flex-1 rounded-lg bg-black/[0.04] px-2 text-xs outline-none dark:bg-white/5"
                                    />

                                    <button
                                        type="button"
                                        onClick={jumpToLine}
                                        className="rounded-lg px-3 py-1.5 text-xs hover:bg-black/5 dark:hover:bg-white/10"
                                    >
                                        Go
                                    </button>
                                </div>

                                {/* Preferences */}

                                <div className="mt-2 space-y-2 border-t border-black/10 pt-3 dark:border-white/10">

                                    <div className="flex items-center justify-between gap-3">
                                        <span className="text-xs">
                                            Font size
                                        </span>

                                        <div className="flex items-center gap-2">
                                            <button
                                                type="button"
                                                aria-label="Decrease font size"
                                                onClick={() =>
                                                    setFontSize(current =>
                                                        Math.max(10, current - 1)
                                                    )
                                                }
                                                className="grid size-7 place-items-center rounded-md hover:bg-black/5 dark:hover:bg-white/10"
                                            >
                                                -
                                            </button>

                                            <span className="w-6 text-center text-xs tabular-nums">
                                                {fontSize}
                                            </span>

                                            <button
                                                type="button"
                                                aria-label="Increase font size"
                                                onClick={() =>
                                                    setFontSize(current =>
                                                        Math.min(24, current + 1)
                                                    )
                                                }
                                                className="grid size-7 place-items-center rounded-md hover:bg-black/5 dark:hover:bg-white/10"
                                            >
                                                +
                                            </button>
                                        </div>
                                    </div>

                                    <div className="flex items-center justify-between gap-3">
                                        <span className="text-xs">Tab size</span>

                                        <div className="flex gap-1">
                                            {[2, 4, 8].map(size => (
                                                <button
                                                    key={size}
                                                    type="button"
                                                    aria-pressed={tabSize === size}
                                                    onClick={() => setTabSize(size)}
                                                    className={`
                                                        rounded-md px-3 py-1.5 text-xs
                                                        ${tabSize === size
                                                            ? 'bg-black/10 dark:bg-white/15'
                                                            : 'hover:bg-black/5 dark:hover:bg-white/5'
                                                        }
                                                    `}
                                                >
                                                    {size}
                                                </button>
                                            ))}
                                        </div>
                                    </div>

                                    <label className="flex items-center justify-between gap-2 py-1 text-xs">
                                        Auto indentation

                                        <input
                                            type="checkbox"
                                            checked={autoIndent}
                                            onChange={event =>
                                                setAutoIndent(event.target.checked)
                                            }
                                            className="accent-violet-500"
                                        />
                                    </label>

                                    <label className="flex items-center justify-between gap-2 py-1 text-xs">
                                        Auto-close brackets

                                        <input
                                            type="checkbox"
                                            checked={autoCloseBrackets}
                                            onChange={event =>
                                                setAutoCloseBrackets(
                                                    event.target.checked,
                                                )
                                            }
                                            className="accent-violet-500"
                                        />
                                    </label>

                                    {showLanguageSelector &&
                                        onChangeLanguage && (
                                        <label className="flex items-center justify-between gap-2 text-xs">
                                            Language

                                            <select
                                                value={language}
                                                onChange={event =>
                                                    onChangeLanguage(
                                                        event.target.value as CodeLanguage,
                                                    )
                                                }
                                                className="rounded-lg border border-black/10 bg-white px-2 py-1.5 text-xs outline-none dark:border-white/10 dark:bg-[#303030]"
                                            >
                                                {Object.entries(LANGUAGE_LABELS)
                                                    .map(([key, label]) => (
                                                        <option
                                                            key={key}
                                                            value={key}
                                                        >
                                                            {label}
                                                        </option>
                                                    ))}
                                            </select>
                                        </label>
                                    )}

                                    <button
                                        type="button"
                                        onClick={resetPreferences}
                                        className={advancedMenuItem}
                                    >
                                        <RotateCcw size={14} />
                                        Reset preferences
                                    </button>

                                </div>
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

                {/* JSON Tree View */}

                {treeOpen && language === 'json' && (
                    <div className="mx-3 mb-2 rounded-xl border border-black/10 bg-white/60 dark:border-white/10 dark:bg-black/15">
                        <div className="flex items-center justify-between px-3 py-2">
                            <span className="flex items-center gap-2 text-xs font-medium">
                                <ListTree size={15} />
                                JSON Tree
                            </span>

                            <ToolbarButton
                                title="Close JSON tree"
                                onClick={() => setTreeOpen(false)}
                            >
                                <X size={15} />
                            </ToolbarButton>
                        </div>

                        <div className="max-h-80 overflow-auto px-3 pb-3">
                            {treeData.ok ? (
                                <JsonTreeItem
                                    name="root"
                                    data={treeData.data}
                                />
                            ) : (
                                <p className="text-xs text-rose-500">
                                    Invalid JSON
                                </p>
                            )}
                        </div>
                    </div>
                )}

                {/* Changed region comparison */}

                {diffOpen && diffData && (
                    <div className="mx-3 mb-2 rounded-xl border border-black/10 bg-white/60 dark:border-white/10 dark:bg-black/15">
                        <div className="flex items-center justify-between gap-2 px-3 py-2">
                            <span className="flex items-center gap-2 text-xs font-medium">
                                <GitCompare size={15} />
                                Compare changed region
                            </span>

                            <span className="ml-auto text-[10px] text-gray-500">
                                Line {diffData.prefix + 1}
                            </span>

                            <ToolbarButton
                                title="Close comparison"
                                onClick={() => setDiffOpen(false)}
                            >
                                <X size={15} />
                            </ToolbarButton>
                        </div>

                        <div className="grid max-h-80 grid-cols-1 gap-2 overflow-auto p-2 sm:grid-cols-2">

                            <div className="min-w-0">
                                <div className="px-2 py-1 text-[10px] font-medium text-rose-600 dark:text-rose-300">
                                    Previous
                                </div>

                                <pre className="m-0 overflow-auto rounded-lg bg-rose-500/10 p-2 font-mono text-[11px] leading-5 text-rose-700 dark:text-rose-300">
                                    {diffData.removed.join('\n') || '(empty)'}
                                </pre>
                            </div>

                            <div className="min-w-0">
                                <div className="px-2 py-1 text-[10px] font-medium text-emerald-600 dark:text-emerald-300">
                                    Current
                                </div>

                                <pre className="m-0 overflow-auto rounded-lg bg-emerald-500/10 p-2 font-mono text-[11px] leading-5 text-emerald-700 dark:text-emerald-300">
                                    {diffData.added.join('\n') || '(empty)'}
                                </pre>
                            </div>
                        </div>
                    </div>
                )}

                {/* =========================
                    Editor body
                ========================= */}

                <div
                    className={`
                        relative flex min-w-0
                        overflow-hidden
                        ${fitContainer
                            ? 'min-h-0 flex-1'
                            : ''
                        }
                    `}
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
                                    height: fitContainer
                                        ? viewport?.height ?? 0
                                        : editorHeight,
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

                            [scrollbar-width:auto]
[scrollbar-color:auto]
[&::-webkit-scrollbar]:!w-[6px]
[&::-webkit-scrollbar]:!h-[6px]
[&::-webkit-scrollbar-track]:!bg-transparent
[&::-webkit-scrollbar-thumb]:!rounded-full
[&::-webkit-scrollbar-thumb]:!bg-black/20
[&::-webkit-scrollbar-thumb:hover]:!bg-black/35
dark:[&::-webkit-scrollbar-thumb]:!bg-white/20
dark:[&::-webkit-scrollbar-thumb:hover]:!bg-white/35
[&::-webkit-scrollbar-button]:!hidden
[&::-webkit-scrollbar-button]:!w-0
[&::-webkit-scrollbar-button]:!h-0
[&::-webkit-scrollbar-corner]:!bg-transparent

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
