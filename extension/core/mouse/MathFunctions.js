export const PI = Math.PI
export const TAU = Math.PI * 2

export const clamp = (v, min = 0, max = 1) =>
    Math.min(max, Math.max(min, v))

export const lerp = (a, b, t) =>
    a + (b - a) * t

export const inverseLerp = (a, b, v) =>
    a === b ? 0 : (v - a) / (b - a)

export const mapRange = (v, a, b, c, d) =>
    lerp(c, d, inverseLerp(a, b, v))

export const radians = degrees =>
    degrees * PI / 180

export const degrees = radians =>
    radians * 180 / PI

export const square = x => x ** 2
export const cube = x => x ** 3
export const quartic = x => x ** 4
export const quintic = x => x ** 5

export const sine = x => Math.sin(x)
export const cosine = x => Math.cos(x)
export const tangent = x => Math.tan(x)

export const exponential = x => Math.exp(x)
export const logarithmic = x => Math.log(x)
export const squareRoot = x => Math.sqrt(x)
export const hyperbolic = x => Math.tanh(x)

export const gaussian = (x, mean = 0, sigma = 1) => {
    if (sigma <= 0) {
        throw new RangeError('Sigma must be positive')
    }

    return Math.exp(
        -((x - mean) ** 2) / (2 * sigma ** 2)
    )
}

export const smoothStep = t => {
    t = clamp(t)
    return t * t * (3 - 2 * t)
}

export const smootherStep = t => {
    t = clamp(t)
    return t ** 3 * (t * (6 * t - 15) + 10)
}

export function derivative(fn, x, h = 0.0001) {
    if (!Number.isFinite(h) || h <= 0) {
        throw new RangeError('Invalid step')
    }

    return (fn(x + h) - fn(x - h)) / (2 * h)
}

export function integrate(fn, a, b, steps = 100) {
    if (!Number.isInteger(steps) || steps < 1) {
        throw new RangeError('Invalid integration steps')
    }

    const h = (b - a) / steps

    let sum = (fn(a) + fn(b)) / 2

    for (let i = 1; i < steps; i++) {
        sum += fn(a + i * h)
    }

    return sum * h
}