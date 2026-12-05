import { clamp } from './MathFunctions.js'

export const EASING = Object.freeze({
    linear: t => t,

    easeInQuad: t => t ** 2,
    easeOutQuad: t => 1 - (1 - t) ** 2,
    easeInOutQuad: t =>
        t < 0.5
            ? 2 * t ** 2
            : 1 - (-2 * t + 2) ** 2 / 2,

    easeInCubic: t => t ** 3,
    easeOutCubic: t => 1 - (1 - t) ** 3,
    easeInOutCubic: t =>
        t < 0.5
            ? 4 * t ** 3
            : 1 - (-2 * t + 2) ** 3 / 2,

    easeInQuart: t => t ** 4,
    easeOutQuart: t => 1 - (1 - t) ** 4,
    easeInOutQuart: t =>
        t < 0.5
            ? 8 * t ** 4
            : 1 - (-2 * t + 2) ** 4 / 2,

    easeInQuint: t => t ** 5,
    easeOutQuint: t => 1 - (1 - t) ** 5,
    easeInOutQuint: t =>
        t < 0.5
            ? 16 * t ** 5
            : 1 - (-2 * t + 2) ** 5 / 2,

    easeInSine: t =>
        1 - Math.cos(t * Math.PI / 2),

    easeOutSine: t =>
        Math.sin(t * Math.PI / 2),

    easeInOutSine: t =>
        (1 - Math.cos(Math.PI * t)) / 2,

    smoothStep: t =>
        t * t * (3 - 2 * t),

    smootherStep: t =>
        t ** 3 * (t * (6 * t - 15) + 10),

    easeInExpo: t =>
        t === 0 ? 0 : 2 ** (10 * t - 10),

    easeOutExpo: t =>
        t === 1 ? 1 : 1 - 2 ** (-10 * t),
})

export const EASING_NAMES = Object.freeze(
    Object.keys(EASING)
)

export function ease(name, progress) {
    if (!Object.hasOwn(EASING, name)) {
        throw new Error(`Unknown easing: ${name}`)
    }

    return EASING[name](clamp(progress))
}