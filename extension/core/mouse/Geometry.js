import {
    clamp,
    lerp,
} from './MathFunctions.js'

export function point(x = 0, y = 0) {
    return { x, y }
}

export function add(a, b) {
    return point(a.x + b.x, a.y + b.y)
}

export function subtract(a, b) {
    return point(a.x - b.x, a.y - b.y)
}

export function multiply(p, value) {
    return point(p.x * value, p.y * value)
}

export function distance(a, b) {
    return Math.hypot(
        b.x - a.x,
        b.y - a.y
    )
}

export function magnitude(p) {
    return Math.hypot(p.x, p.y)
}

export function normalize(p) {
    const length = magnitude(p)

    if (length === 0) {
        return point()
    }

    return multiply(p, 1 / length)
}

export function midpoint(a, b) {
    return point(
        (a.x + b.x) / 2,
        (a.y + b.y) / 2
    )
}

export function angle(a, b) {
    return Math.atan2(
        b.y - a.y,
        b.x - a.x
    )
}

export function dot(a, b) {
    return a.x * b.x + a.y * b.y
}

export function cross(a, b) {
    return a.x * b.y - a.y * b.x
}

export function rotate(p, radians) {
    const c = Math.cos(radians)
    const s = Math.sin(radians)

    return point(
        p.x * c - p.y * s,
        p.x * s + p.y * c
    )
}

export function interpolate(a, b, t) {
    t = clamp(t)

    return point(
        lerp(a.x, b.x, t),
        lerp(a.y, b.y, t)
    )
}

export function pathLength(points) {
    let length = 0

    for (let i = 1; i < points.length; i++) {
        length += distance(
            points[i - 1],
            points[i]
        )
    }

    return length
}

export function boundingBox(points) {
    if (!points.length) {
        return null
    }

    const xs = points.map(p => p.x)
    const ys = points.map(p => p.y)

    const minX = Math.min(...xs)
    const maxX = Math.max(...xs)

    const minY = Math.min(...ys)
    const maxY = Math.max(...ys)

    return {
        minX,
        maxX,
        minY,
        maxY,
        width: maxX - minX,
        height: maxY - minY,
    }
}