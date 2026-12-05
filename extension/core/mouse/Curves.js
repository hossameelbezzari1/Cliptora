import { clamp } from './MathFunctions.js'
import { interpolate } from './Geometry.js'

export function linear(p0, p1, t) {
    return interpolate(p0, p1, clamp(t))
}

export function quadraticBezier(p0, p1, p2, t) {
    t = clamp(t)

    const u = 1 - t

    return {
        x: u ** 2 * p0.x
            + 2 * u * t * p1.x
            + t ** 2 * p2.x,

        y: u ** 2 * p0.y
            + 2 * u * t * p1.y
            + t ** 2 * p2.y,
    }
}

export function cubicBezier(p0, p1, p2, p3, t) {
    t = clamp(t)

    const u = 1 - t

    return {
        x: u ** 3 * p0.x
            + 3 * u ** 2 * t * p1.x
            + 3 * u * t ** 2 * p2.x
            + t ** 3 * p3.x,

        y: u ** 3 * p0.y
            + 3 * u ** 2 * t * p1.y
            + 3 * u * t ** 2 * p2.y
            + t ** 3 * p3.y,
    }
}

export function catmullRom(p0, p1, p2, p3, t) {
    t = clamp(t)

    const t2 = t * t
    const t3 = t2 * t

    const calculate = (a, b, c, d) =>
        0.5 * (
            2 * b
            + (-a + c) * t
            + (2 * a - 5 * b + 4 * c - d) * t2
            + (-a + 3 * b - 3 * c + d) * t3
        )

    return {
        x: calculate(p0.x, p1.x, p2.x, p3.x),
        y: calculate(p0.y, p1.y, p2.y, p3.y),
    }
}

export function circle(center, radius, angle) {
    return {
        x: center.x + radius * Math.cos(angle),
        y: center.y + radius * Math.sin(angle),
    }
}

export function ellipse(center, rx, ry, angle) {
    return {
        x: center.x + rx * Math.cos(angle),
        y: center.y + ry * Math.sin(angle),
    }
}

export function sampleCurve(fn, segments = 100) {
    if (
        !Number.isInteger(segments) ||
        segments < 1 ||
        segments > 10000
    ) {
        throw new RangeError('Invalid segments')
    }

    return Array.from(
        { length: segments + 1 },
        (_, index) => fn(index / segments)
    )
}