import {
    linear,
    quadraticBezier,
    cubicBezier,
    sampleCurve,
} from './Curves.js'

import {
    pathLength,
    boundingBox,
} from './Geometry.js'

export class PathBuilder {
    constructor() {
        this.points = []
    }

    moveTo(x, y) {
        this.points.push({ x, y })

        return this
    }

    getLastPoint() {
        if (!this.points.length) {
            throw new Error('Path is empty')
        }

        return this.points[this.points.length - 1]
    }

    lineTo(x, y, segments = 20) {
        const start = this.getLastPoint()
        const end = { x, y }

        const points = sampleCurve(
            t => linear(start, end, t),
            segments
        )

        this.points.push(...points.slice(1))

        return this
    }

    quadraticTo(control, end, segments = 30) {
        const start = this.getLastPoint()

        const points = sampleCurve(
            t => quadraticBezier(
                start,
                control,
                end,
                t
            ),
            segments
        )

        this.points.push(...points.slice(1))

        return this
    }

    cubicTo(control1, control2, end, segments = 40) {
        const start = this.getLastPoint()

        const points = sampleCurve(
            t => cubicBezier(
                start,
                control1,
                control2,
                end,
                t
            ),
            segments
        )

        this.points.push(...points.slice(1))

        return this
    }

    clear() {
        this.points = []

        return this
    }

    build() {
        return this.points.map(point => ({
            ...point,
        }))
    }

    length() {
        return pathLength(this.points)
    }

    bounds() {
        return boundingBox(this.points)
    }

    toSVG() {
        return this.points
            .map((point, index) =>
                `${index === 0 ? 'M' : 'L'} ${point.x} ${point.y}`
            )
            .join(' ')
    }
}