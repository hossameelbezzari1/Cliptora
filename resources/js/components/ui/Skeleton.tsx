import * as React from 'react';
import { cn } from '../../lib/utils';

/* ======================================================
   TYPES
====================================================== */

export type SkeletonAnimation =
    | 'pulse'
    | 'shimmer'
    | 'none';

export type SkeletonVariant =
    | 'auto'
    | 'block'
    | 'text'
    | 'title'
    | 'paragraph'
    | 'circle'
    | 'avatar'
    | 'icon'
    | 'button'
    | 'input'
    | 'badge'
    | 'image'
    | 'video'
    | 'card'
    | 'profile'
    | 'table'
    | 'list'
    | 'grid'
    | 'form'
    | 'chart'
    | 'sidebar'
    | 'editor'
    | 'timeline'
    | 'node';

export type SkeletonProps =
    React.HTMLAttributes<HTMLDivElement> & {
        loading?: boolean;
        auto?: boolean;
        cache?: boolean;
        cacheKey?: string;

        variant?: SkeletonVariant;

        animation?: SkeletonAnimation | boolean;

        custom?: React.ReactNode;
        fallback?: React.ReactNode;

        width?: number | string;
        height?: number | string;
        radius?: number | string;

        rows?: number;
        columns?: number;
        count?: number;
        gap?: number;

        minHeight?: number;
        maxShapes?: number;
    };

type SkeletonShape = {
    left: number;
    top: number;
    width: number;
    height: number;
    borderRadius: string;
};

type LayoutSnapshot = {
    width: number;
    height: number;
    shapes: SkeletonShape[];
};

/* ======================================================
   CONSTANTS
====================================================== */

const STORAGE_KEY = 'cliptora:skeleton-layouts:v1';

const MAX_CACHE_ENTRIES = 30;

const layoutCache = new Map<string, LayoutSnapshot>();

let storageHydrated = false;

const useSafeLayoutEffect =
    typeof window !== 'undefined'
        ? React.useLayoutEffect
        : React.useEffect;

const blockSelector = [
    'img',
    'svg',
    'canvas',
    'video',
    'iframe',
    'input',
    'button',
    'textarea',
    'select',
    'hr',
    '[role="button"]',
    '[role="checkbox"]',
    '[role="switch"]',
    '[role="slider"]',
    '[role="img"]',
    '[contenteditable="true"]',
    '[data-skeleton-block]',
].join(',');

/* ======================================================
   ANIMATION ENGINE
====================================================== */

function normalizeAnimation(
    animation: SkeletonProps['animation'],
): SkeletonAnimation {
    if (animation === true) return 'pulse';

    if (animation === false) return 'none';

    return animation ?? 'pulse';
}

function animationClass(
    animation: SkeletonProps['animation'],
) {
    switch (normalizeAnimation(animation)) {

        case 'shimmer':
            return [
                'overflow-hidden',
                'after:pointer-events-none',
                'after:absolute',
                'after:inset-0',
                "after:content-['']",
                'after:bg-gradient-to-r',
                'after:from-transparent',
                'after:via-white/35',
                'after:to-transparent',
                'dark:after:via-white/10',
                'motion-safe:after:animate-[cliptora-skeleton-shimmer_1.6s_ease-in-out_infinite]',
                'motion-reduce:after:hidden',
            ].join(' ');

        case 'none':
            return '';

        default:
            return 'motion-safe:animate-pulse';
    }
}

function installShimmerAnimation() {

    if (typeof document === 'undefined') return;

    const id = 'cliptora-skeleton-animation';

    if (document.getElementById(id)) return;

    const style = document.createElement('style');

    style.id = id;

    style.textContent = `
        @keyframes cliptora-skeleton-shimmer {
            0% {
                transform: translateX(-100%);
            }

            100% {
                transform: translateX(100%);
            }
        }
    `;

    document.head.appendChild(style);
}

/* ======================================================
   LAYOUT CACHE ENGINE
====================================================== */

function hydrateCache() {

    if (storageHydrated) return;

    if (typeof window === 'undefined') return;

    storageHydrated = true;

    try {

        const stored = sessionStorage.getItem(STORAGE_KEY);

        if (!stored) return;

        const entries = JSON.parse(stored) as [
            string,
            LayoutSnapshot,
        ][];

        if (!Array.isArray(entries)) return;

        entries
            .slice(-MAX_CACHE_ENTRIES)
            .forEach(([key, snapshot]) => {

                if (
                    snapshot &&
                    snapshot.width > 0 &&
                    snapshot.height > 0 &&
                    Array.isArray(snapshot.shapes)
                ) {
                    layoutCache.set(key, snapshot);
                }
            });

    } catch {
        // Storage may be unavailable.
    }
}

function getCacheKey(
    element: HTMLElement,
    customKey?: string,
) {

    const widthBucket =
        Math.round(element.clientWidth / 96);

    if (customKey) {
        return `${customKey}:${widthBucket}`;
    }

    const path: string[] = [];

    let current: HTMLElement | null = element;

    while (
        current &&
        current !== document.body &&
        path.length < 12
    ) {

        if (current.id) {
            path.unshift(`#${current.id}`);
            break;
        }

        const slot = current.getAttribute('data-slot');

        const tag = current.tagName.toLowerCase();

        const siblings = current.parentElement
            ? Array.from(current.parentElement.children)
                .filter(child =>
                    child.tagName === current?.tagName &&
                    !child.hasAttribute('data-auto-skeleton'),
                )
            : [];

        const position = siblings.indexOf(current);

        path.unshift(
            `${slot || tag}:${position}`,
        );

        current = current.parentElement;
    }

    return [
        window.location.pathname,
        path.join('/'),
        widthBucket,
    ].join(':');
}

function readLayout(
    key: string,
): LayoutSnapshot | undefined {

    hydrateCache();

    return layoutCache.get(key);
}

function saveLayout(
    key: string,
    snapshot: LayoutSnapshot,
) {

    if (
        snapshot.width <= 0 ||
        snapshot.height <= 0 ||
        snapshot.shapes.length === 0
    ) {
        return;
    }

    hydrateCache();

    const previous = layoutCache.get(key);

    if (
        previous &&
        JSON.stringify(previous) === JSON.stringify(snapshot)
    ) {
        return;
    }

    layoutCache.delete(key);

    layoutCache.set(key, snapshot);

    while (layoutCache.size > MAX_CACHE_ENTRIES) {

        const oldestKey =
            layoutCache.keys().next().value;

        if (oldestKey === undefined) break;

        layoutCache.delete(oldestKey);
    }

    try {

        sessionStorage.setItem(
            STORAGE_KEY,
            JSON.stringify(Array.from(layoutCache.entries())),
        );

    } catch {
        // The in-memory cache still works.
    }
}

function resizeSnapshot(
    snapshot: LayoutSnapshot,
    width: number,
): LayoutSnapshot {

    if (snapshot.width <= 0 || width <= 0) {
        return snapshot;
    }

    const scale = width / snapshot.width;

    return {
        width,
        height: snapshot.height,

        shapes: snapshot.shapes.map(shape => ({
            ...shape,
            left: shape.left * scale,
            width: shape.width * scale,
        })),
    };
}

/* ======================================================
   DOM ANALYZER
====================================================== */

function analyzeLayout(
    parent: HTMLElement,
    marker: HTMLElement,
    maxShapes: number,
): LayoutSnapshot {

    const shapes: SkeletonShape[] = [];

    const bounds = parent.getBoundingClientRect();

    const scaleX =
        bounds.width / (parent.offsetWidth || 1) || 1;

    const scaleY =
        bounds.height / (parent.offsetHeight || 1) || 1;

    const originLeft =
        bounds.left + parent.clientLeft * scaleX;

    const originTop =
        bounds.top + parent.clientTop * scaleY;

    const visibleRight =
        originLeft + parent.clientWidth * scaleX;

    const visibleBottom =
        originTop + parent.clientHeight * scaleY;

    function addShape(
        rect: DOMRect | DOMRectReadOnly,
        borderRadius = '6px',
        isText = false,
    ) {

        if (shapes.length >= maxShapes) return;

        if (rect.width < 2 || rect.height < 2) return;

        const height = isText
            ? Math.min(
                rect.height,
                Math.max(4, rect.height * 0.65),
            )
            : rect.height;

        const centeredTop =
            rect.top + (rect.height - height) / 2;

        const left = Math.max(
            rect.left,
            originLeft,
        );

        const top = Math.max(
            centeredTop,
            originTop,
        );

        const right = Math.min(
            rect.right,
            visibleRight,
        );

        const bottom = Math.min(
            centeredTop + height,
            visibleBottom,
        );

        if (right <= left || bottom <= top) return;

        shapes.push({
            left: (left - originLeft) / scaleX,
            top: (top - originTop) / scaleY,
            width: (right - left) / scaleX,
            height: (bottom - top) / scaleY,
            borderRadius,
        });
    }

    function walk(node: Node) {

        if (shapes.length >= maxShapes) return;

        /* Detect text and wrapped text lines */

        if (node.nodeType === Node.TEXT_NODE) {

            if (!node.textContent?.trim()) return;

            const range =
                node.ownerDocument?.createRange();

            if (!range) return;

            range.selectNodeContents(node);

            Array.from(range.getClientRects()).forEach(
                rect => addShape(rect, '4px', true),
            );

            return;
        }

        if (!(node instanceof Element)) return;

        /* Ignore internal and excluded elements */

        if (
            node === marker ||
            node.matches([
                '[data-auto-skeleton]',
                '[data-skeleton-ignore]',
                '[data-slot="skeleton"]',
                '[data-slot="skeleton-group"]',
                '[hidden]',
                'script',
                'style',
                'template',
            ].join(','))
        ) {
            return;
        }

        const computed = window.getComputedStyle(node);

        if (
            computed.display === 'none' ||
            computed.visibility === 'hidden' ||
            computed.opacity === '0'
        ) {
            return;
        }

        /* Detect complete components */

        if (node.matches(blockSelector)) {

            addShape(
                node.getBoundingClientRect(),
                computed.borderRadius === '0px'
                    ? '6px'
                    : computed.borderRadius,
            );

            return;
        }

        /* Detect empty visual blocks */

        if (
            node.children.length === 0 &&
            !node.textContent?.trim()
        ) {

            const hasBackground =
                computed.backgroundColor !== 'transparent' &&
                computed.backgroundColor !== 'rgba(0, 0, 0, 0)';

            const hasBorder =
                parseFloat(computed.borderTopWidth) > 0;

            if (hasBackground || hasBorder) {

                addShape(
                    node.getBoundingClientRect(),
                    computed.borderRadius || '6px',
                );

                return;
            }
        }

        /* Detect nested layouts recursively */

        Array.from(node.childNodes).forEach(walk);
    }

    Array.from(parent.childNodes).forEach(walk);

    return {
        width: parent.clientWidth,
        height: parent.clientHeight,
        shapes,
    };
}

/* ======================================================
   BASIC SKELETON BLOCK
====================================================== */

function SkeletonBlock({
    className,
    animation = 'pulse',
    width,
    height,
    radius,
    style,
    ...props
}: React.HTMLAttributes<HTMLDivElement> & {
    animation?: SkeletonAnimation | boolean;
    width?: number | string;
    height?: number | string;
    radius?: number | string;
}) {

    return (
        <div
            {...props}
            aria-hidden="true"
            data-slot="skeleton"
            className={cn(
                'relative shrink-0 rounded-md bg-[#e4e4e7] dark:bg-[#2a313d]',
                animationClass(animation),
                className,
            )}
            style={{
                ...style,
                width: width ?? style?.width,
                height: height ?? style?.height,
                borderRadius: radius ?? style?.borderRadius,
            }}
        />
    );
}

/* ======================================================
   MANUAL PRESET ENGINE
====================================================== */

function PresetSkeleton({
    variant = 'block',
    animation = 'pulse',
    rows = 4,
    columns = 3,
    count = 3,
    gap = 8,
    className,
    width,
    height,
    radius,
    style,
    ...props
}: SkeletonProps) {

    const rowCount =
        Math.min(100, Math.max(1, Math.floor(rows)));

    const columnCount =
        Math.min(20, Math.max(1, Math.floor(columns)));

    const itemCount =
        Math.min(100, Math.max(1, Math.floor(count)));

    function repeat(
        length: number,
        render: (index: number) => React.ReactNode,
    ) {
        return Array.from(
            { length },
            (_, index) => render(index),
        );
    }

    function block(
        classes?: string,
        key?: React.Key,
        blockStyle?: React.CSSProperties,
    ) {
        return (
            <SkeletonBlock
                key={key}
                animation={animation}
                className={classes}
                style={blockStyle}
            />
        );
    }

    function textLines(length = rowCount) {

        return (
            <div
                className="flex min-w-0 flex-col"
                style={{ gap }}
            >
                {repeat(length, index =>
                    block(
                        'h-3',
                        index,
                        {
                            width:
                                index === length - 1
                                    ? '65%'
                                    : '100%',
                        },
                    ),
                )}
            </div>
        );
    }

    const simpleShapes: Record<string, string> = {

        block: '',

        text: 'h-3 w-full',

        title: 'h-6 w-2/3',

        circle: 'size-12 rounded-full',

        avatar: 'size-10 rounded-full',

        icon: 'size-5 rounded-md',

        button: 'h-9 w-28 rounded-lg',

        input: 'h-10 w-full rounded-lg',

        badge: 'h-5 w-20 rounded-full',

        image: 'aspect-[4/3] w-full rounded-lg',

        video: 'aspect-video w-full rounded-lg',
    };

    if (variant in simpleShapes) {

        return (
            <SkeletonBlock
                {...props}
                animation={animation}
                className={cn(
                    simpleShapes[variant],
                    className,
                )}
                width={width}
                height={height}
                radius={radius}
                style={style}
            />
        );
    }

    let content: React.ReactNode;

    switch (variant) {

        /* ======================================
           PARAGRAPH
        ====================================== */

        case 'paragraph':

            content = textLines();

            break;

        /* ======================================
           PROFILE
        ====================================== */

        case 'profile':

            content = (
                <div className="flex items-center gap-3">

                    {block('size-12 rounded-full')}

                    <div className="min-w-0 flex-1 space-y-2">

                        {block('h-4 w-2/3')}

                        {block('h-3 w-full')}

                    </div>

                </div>
            );

            break;

        /* ======================================
           CARD
        ====================================== */

        case 'card':

            content = (
                <div className="space-y-3 rounded-xl border border-[#e5e7eb] p-3 dark:border-[#374151]">

                    {block('aspect-video w-full rounded-lg')}

                    {block('h-4 w-3/4')}

                    {textLines(2)}

                    {block('h-8 w-24 rounded-lg')}

                </div>
            );

            break;

        /* ======================================
           DATATABLE
        ====================================== */

        case 'table':

            content = (
                <div className="overflow-hidden rounded-xl border border-[#e5e7eb] dark:border-[#374151]">

                    <div
                        className="grid border-b border-[#e5e7eb] bg-[#f4f4f5] p-3 dark:border-[#374151] dark:bg-[#1f2937]/60"
                        style={{
                            gridTemplateColumns:
                                `repeat(${columnCount}, minmax(0, 1fr))`,
                            gap,
                        }}
                    >
                        {repeat(columnCount, index =>
                            block('h-4 w-2/3', index),
                        )}
                    </div>

                    {repeat(rowCount, row => (

                        <div
                            key={row}
                            className="grid border-b border-[#e5e7eb] p-3 last:border-b-0 dark:border-[#374151]"
                            style={{
                                gridTemplateColumns:
                                    `repeat(${columnCount}, minmax(0, 1fr))`,
                                gap,
                            }}
                        >

                            {repeat(columnCount, column =>
                                block(
                                    'h-3',
                                    column,
                                    {
                                        width:
                                            column === 0
                                                ? '80%'
                                                : '65%',
                                    },
                                ),
                            )}

                        </div>

                    ))}

                </div>
            );

            break;

        /* ======================================
           LIST
        ====================================== */

        case 'list':

            content = (
                <div className="space-y-3">

                    {repeat(rowCount, index => (

                        <div
                            key={index}
                            className="flex items-center gap-3 border-b border-[#e5e7eb] pb-3 last:border-b-0 dark:border-[#374151]"
                        >

                            {block('size-9 rounded-lg')}

                            <div className="min-w-0 flex-1 space-y-2">

                                {block('h-3 w-3/4')}

                                {block('h-2.5 w-1/2')}

                            </div>

                            {block('size-5')}

                        </div>

                    ))}

                </div>
            );

            break;

        /* ======================================
           GRID
        ====================================== */

        case 'grid':

            content = (
                <div
                    className="grid"
                    style={{
                        gap,
                        gridTemplateColumns:
                            `repeat(auto-fit, minmax(min(100%, max(140px, calc((100% - ${gap * (columnCount - 1)}px) / ${columnCount}))), 1fr))`,
                    }}
                >

                    {repeat(itemCount, index => (

                        <PresetSkeleton
                            key={index}
                            variant="card"
                            animation={animation}
                        />

                    ))}

                </div>
            );

            break;

        /* ======================================
           FORM
        ====================================== */

        case 'form':

            content = (
                <div className="space-y-4">

                    {repeat(rowCount, index => (

                        <div
                            key={index}
                            className="space-y-2"
                        >

                            {block('h-3 w-1/3')}

                            {block('h-10 w-full rounded-lg')}

                        </div>

                    ))}

                    <div className="flex justify-end">

                        {block('h-9 w-28 rounded-lg')}

                    </div>

                </div>
            );

            break;

        /* ======================================
           CHART
        ====================================== */

        case 'chart':

            content = (
                <div className="space-y-4 rounded-xl border p-4">

                    {block('h-4 w-1/3')}

                    <div className="flex h-40 items-end gap-2">

                        {repeat(10, index =>
                            block(
                                'min-w-0 flex-1 rounded-t-md',
                                index,
                                {
                                    height: `${
                                        [
                                            35, 60, 45, 80, 65,
                                            95, 72, 55, 85, 68,
                                        ][index]
                                    }%`,
                                },
                            ),
                        )}

                    </div>

                </div>
            );

            break;

        /* ======================================
           SIDEBAR
        ====================================== */

        case 'sidebar':

            content = (
                <div className="space-y-4">

                    {block('h-8 w-2/3 rounded-lg')}

                    {repeat(rowCount, index => (

                        <div
                            key={index}
                            className="flex items-center gap-3"
                        >

                            {block('size-5')}

                            {block('h-3 flex-1')}

                        </div>

                    ))}

                </div>
            );

            break;

        /* ======================================
           CODE / JSON EDITOR
        ====================================== */

        case 'editor':

            content = (
                <div className="space-y-3 rounded-xl border border-[#e5e7eb] p-3 dark:border-[#374151]">

                    {repeat(rowCount, index => (

                        <div
                            key={index}
                            className="flex items-center gap-3"
                        >

                            {block('h-3 w-4')}

                            {block(
                                'h-3',
                                undefined,
                                {
                                    width: `${
                                        [80, 65, 90, 40, 75][index % 5]
                                    }%`,
                                },
                            )}

                        </div>

                    ))}

                </div>
            );

            break;

        /* ======================================
           VIDEO TIMELINE
        ====================================== */

        case 'timeline':

            content = (
                <div className="space-y-2">

                    {block('h-5 w-full')}

                    {repeat(rowCount, index => (

                        <div
                            key={index}
                            className="flex h-12 items-center gap-2 rounded-lg border p-2"
                        >

                            {block('h-7 w-16')}

                            <div className="flex min-w-0 flex-1 gap-2">

                                {block('h-8 w-2/5')}

                                {block('h-8 w-1/4')}

                            </div>

                        </div>

                    ))}

                </div>
            );

            break;

        /* ======================================
           WORKFLOW NODE
        ====================================== */

        case 'node':

            content = (
                <div className="flex flex-col items-center gap-3">

                    {block('size-24 rounded-2xl')}

                    {block('h-4 w-28')}

                    {block('h-3 w-20')}

                    {block('h-5 w-16 rounded-full')}

                </div>
            );

            break;

        default:

            content = textLines(3);
    }

    return (
        <div
            aria-hidden="true"
            data-slot="skeleton-group"
            className={cn(
                'min-w-0',
                className,
            )}
            style={{
                ...style,
                width: width ?? style?.width,
                height: height ?? style?.height,
                borderRadius: radius ?? style?.borderRadius,
            }}
        >
            {content}
        </div>
    );
}

/* ======================================================
   AUTOMATIC SKELETON ENGINE
====================================================== */

function AutomaticSkeleton({
    loading = true,
    cache = true,
    cacheKey,
    fallback,
    animation = 'pulse',
    className,
    style,
    radius,
    minHeight = 64,
    maxShapes = 500,
}: SkeletonProps) {

    const markerRef =
        React.useRef<HTMLDivElement>(null);

    const [snapshot, setSnapshot] =
        React.useState<LayoutSnapshot | null>(null);

    useSafeLayoutEffect(() => {

        const marker = markerRef.current;

        const parent = marker?.parentElement;

        if (!marker || !parent) return;

        let frame = 0;

        let timer = 0;

        let destroyed = false;

        const previousPosition =
            parent.style.position;

        const previousMinHeight =
            parent.style.minHeight;

        const previousBusy =
            parent.getAttribute('aria-busy');

        let changedPosition = false;

        let changedMinHeight = false;

        const siblingStates =
            new Map<Element, boolean>();

        const observedElements =
            new Set<Element>();

        /* Prepare parent while loading */

        if (loading) {

            if (
                window.getComputedStyle(parent).position === 'static'
            ) {
                parent.style.position = 'relative';

                changedPosition = true;
            }

            parent.setAttribute('aria-busy', 'true');
        }

        /* Observe responsive layout */

        const resizeObserver =
            typeof ResizeObserver !== 'undefined'
                ? new ResizeObserver(schedule)
                : null;

        resizeObserver?.observe(parent);

        /* Manage siblings and interaction */

        function syncSiblings() {

            if (!parent || !marker) return;

            for (const element of observedElements) {

                if (element.parentElement !== parent) {

                    resizeObserver?.unobserve(element);

                    observedElements.delete(element);
                }
            }

            for (const [element, wasInert] of siblingStates) {

                if (element.parentElement !== parent) {

                    if (!wasInert) {
                        element.removeAttribute('inert');
                    }

                    siblingStates.delete(element);
                }
            }

            Array.from(parent.children).forEach(element => {

                if (element === marker) return;

                if (!observedElements.has(element)) {

                    observedElements.add(element);

                    resizeObserver?.observe(element);
                }

                if (
                    loading &&
                    !siblingStates.has(element)
                ) {

                    siblingStates.set(
                        element,
                        element.hasAttribute('inert'),
                    );

                    element.setAttribute('inert', '');
                }
            });
        }

        /* Prevent unnecessary React renders */

        function updateSnapshot(
            next: LayoutSnapshot | null,
        ) {

            setSnapshot(previous => {

                if (
                    JSON.stringify(previous) ===
                    JSON.stringify(next)
                ) {
                    return previous;
                }

                return next;
            });
        }

        /* Measure current layout */

        function measure() {

            if (
                destroyed ||
                !parent ||
                !marker
            ) {
                return;
            }

            syncSiblings();

            /* Remove marker from normal document flow
               before calculating actual content dimensions. */

            if (loading) {

                marker.style.position = 'absolute';

                marker.style.inset = '0';

                marker.style.width = 'auto';

                marker.style.height = 'auto';

                marker.style.minHeight = '0px';

                if (changedMinHeight) {

                    parent.style.minHeight =
                        previousMinHeight;
                }
            }

            const live = analyzeLayout(
                parent,
                marker,
                Math.max(1, maxShapes),
            );

            const key = getCacheKey(
                parent,
                cacheKey,
            );

            /* CONTENT READY:
               Capture the real layout automatically. */

            if (!loading) {

                if (
                    cache &&
                    live.shapes.length > 0
                ) {
                    saveLayout(key, live);
                }

                return;
            }

            /* Restore cached layout */

            const cached = cache
                ? readLayout(key)
                : undefined;

            let selected: LayoutSnapshot | null = null;

            /* Priority 1: Real DOM layout */

            if (
                live.shapes.length > 0 &&
                (
                    !cached ||
                    live.shapes.length >=
                        cached.shapes.length * 0.6
                )
            ) {
                selected = live;
            }

            /* Priority 2: Cached layout */

            else if (cached) {

                selected = resizeSnapshot(
                    cached,
                    parent.clientWidth,
                );
            }

            /* Partial DOM layout */

            else if (live.shapes.length > 0) {

                selected = live;
            }

            /* Render detected shapes */

            if (selected) {

                if (
                    parent.clientHeight <
                    selected.height
                ) {

                    parent.style.minHeight =
                        `${selected.height}px`;

                    changedMinHeight = true;
                }

                marker.style.position = 'absolute';

                marker.style.inset = 'auto';

                marker.style.left =
                    `${parent.scrollLeft}px`;

                marker.style.top =
                    `${parent.scrollTop}px`;

                marker.style.width =
                    `${parent.clientWidth}px`;

                marker.style.height =
                    `${parent.clientHeight}px`;

                updateSnapshot(selected);

                return;
            }

            /* Initial fallback:
               No DOM and no previously cached layout. */

            updateSnapshot(null);

            if (live.height >= minHeight) {

                marker.style.position = 'absolute';

                marker.style.inset = '0';

                marker.style.width = 'auto';

                marker.style.height = 'auto';

            } else {

                /* Reserve normal layout space when
                   the parent is still empty. */

                marker.style.position = 'relative';

                marker.style.inset = 'auto';

                marker.style.width = '100%';

                marker.style.height = 'auto';

                marker.style.minHeight =
                    `${minHeight}px`;
            }
        }

        /* Throttled detection */

        function schedule() {

            cancelAnimationFrame(frame);

            window.clearTimeout(timer);

            if (loading) {

                frame =
                    requestAnimationFrame(measure);

            } else if (cache) {

                // Avoid continuously writing the cache
                // while the user is editing the UI.

                timer = window.setTimeout(
                    measure,
                    150,
                );
            }
        }

        /* Observe DOM changes */

        const mutationObserver =
            new MutationObserver(mutations => {

                const changed = mutations.some(
                    mutation =>
                        mutation.target !== marker &&
                        !marker.contains(mutation.target) &&
                        !(
                            mutation.target === parent &&
                            mutation.attributeName === 'style'
                        ),
                );

                if (changed) schedule();
            });

        mutationObserver.observe(parent, {
            subtree: true,
            childList: true,
            characterData: true,
            attributes: true,
            attributeFilter: [
                'class',
                'style',
                'hidden',
            ],
        });

        window.addEventListener('resize', schedule);

        parent.addEventListener(
            'scroll',
            schedule,
            true,
        );

        measure();

        /* Cleanup */

        return () => {

            destroyed = true;

            cancelAnimationFrame(frame);

            window.clearTimeout(timer);

            resizeObserver?.disconnect();

            mutationObserver.disconnect();

            window.removeEventListener(
                'resize',
                schedule,
            );

            parent.removeEventListener(
                'scroll',
                schedule,
                true,
            );

            for (const [element, wasInert] of siblingStates) {

                if (!wasInert) {
                    element.removeAttribute('inert');
                }
            }

            if (changedPosition) {

                parent.style.position =
                    previousPosition;
            }

            if (changedMinHeight) {

                parent.style.minHeight =
                    previousMinHeight;
            }

            if (loading) {

                if (previousBusy === null) {

                    parent.removeAttribute('aria-busy');

                } else {

                    parent.setAttribute(
                        'aria-busy',
                        previousBusy,
                    );
                }
            }
        };

    }, [
        loading,
        cache,
        cacheKey,
        minHeight,
        maxShapes,
    ]);

    return (
        <div
            ref={markerRef}
            hidden={!loading}
            data-auto-skeleton
            data-slot="auto-skeleton"
            role={loading ? 'status' : undefined}
            className={cn(
                'z-50 overflow-hidden',
                'rounded-[inherit] bg-[#fafafa] dark:bg-[#1f2937]',
                className,
            )}
            style={{
                ...style,
                borderRadius:
                    radius ?? style?.borderRadius,
            }}
        >

            {loading && (
                <>
                    <span className="sr-only">
                        Loading content
                    </span>

                    {/* Automatically generated shapes */}

                    <div
                        aria-hidden="true"
                        className="pointer-events-none"
                    >

                        {snapshot &&
                        snapshot.shapes.length > 0 ? (

                            snapshot.shapes.map(
                                (shape, index) => (

                                    <SkeletonBlock
                                        key={index}
                                        animation={animation}
                                        className="absolute"
                                        style={{
                                            position: 'absolute',
                                            ...shape,
                                        }}
                                    />

                                ),
                            )

                        ) : (

                            /* Custom or default fallback */

                            fallback ?? (

                                <div
                                    className="space-y-2 p-3"
                                    style={{
                                        minHeight,
                                    }}
                                >

                                    {[100, 85, 60].map(
                                        (width, index) => (

                                            <SkeletonBlock
                                                key={index}
                                                animation={animation}
                                                className="h-3"
                                                width={`${width}%`}
                                            />

                                        ),
                                    )}

                                </div>

                            )
                        )}

                    </div>
                </>
            )}

        </div>
    );
}

/* ======================================================
   PUBLIC UNIVERSAL SKELETON
====================================================== */

function SkeletonRoot({
    loading = true,
    auto,
    cache = true,
    cacheKey,
    variant,
    custom,
    fallback,
    animation = 'pulse',
    className,
    style,
    width,
    height,
    radius,
    rows,
    columns,
    count,
    gap,
    minHeight,
    maxShapes,
    ...props
}: SkeletonProps) {

    const normalizedAnimation =
        normalizeAnimation(animation);

    React.useEffect(() => {

        if (
            loading &&
            normalizedAnimation === 'shimmer'
        ) {
            installShimmerAnimation();
        }

    }, [
        loading,
        normalizedAnimation,
    ]);

    /* ======================================
       MODE 1: CUSTOM
    ====================================== */

    if (custom !== undefined) {

        if (!loading) return null;

        return (
            <div
                {...props}
                role="status"
                data-slot="skeleton-group"
                className={className}
                style={{
                    ...style,
                    width: width ?? style?.width,
                    height: height ?? style?.height,
                    borderRadius:
                        radius ?? style?.borderRadius,
                }}
            >

                <span className="sr-only">
                    Loading content
                </span>

                <div
                    aria-hidden="true"
                    className="pointer-events-none"
                >
                    {custom}
                </div>

            </div>
        );
    }

    /* ======================================
       MODE 2: EXPLICIT PRESET
    ====================================== */

    if (variant && variant !== 'auto') {

        if (!loading) return null;

        return (
            <PresetSkeleton
                {...props}
                variant={variant}
                animation={normalizedAnimation}
                className={className}
                style={style}
                width={width}
                height={height}
                radius={radius}
                rows={rows}
                columns={columns}
                count={count}
                gap={gap}
            />
        );
    }

    /* ======================================
       DETECT AUTOMATIC OR LEGACY MODE
    ====================================== */

    const automatic = auto ?? (
        variant === 'auto' ||
        fallback !== undefined ||
        cacheKey !== undefined ||
        (
            !className &&
            !style &&
            width === undefined &&
            height === undefined
        )
    );

    /* ======================================
       MODE 3: AUTOMATIC
    ====================================== */

    if (automatic) {

        if (!loading && !cache) return null;

        return (
            <AutomaticSkeleton
                loading={loading}
                cache={cache}
                cacheKey={cacheKey}
                fallback={fallback}
                animation={normalizedAnimation}
                className={className}
                style={style}
                radius={radius}
                minHeight={minHeight}
                maxShapes={maxShapes}
            />
        );
    }

    /* ======================================
       MODE 4: LEGACY SKELETON
    ====================================== */

    if (!loading) return null;

    return (
        <SkeletonBlock
            {...props}
            animation={normalizedAnimation}
            className={className}
            style={style}
            width={width}
            height={height}
            radius={radius}
        />
    );
}

/* ======================================================
   EXPORTS
====================================================== */

function SkeletonAuto(props: SkeletonProps) {

    return (
        <SkeletonRoot
            {...props}
            auto
            variant="auto"
        />
    );
}

const Skeleton = Object.assign(SkeletonRoot, {
    Auto: SkeletonAuto,
});

export { Skeleton };

export default Skeleton;