export class Random {
    constructor(seed = 12345) {
        this.seed = Number(seed) >>> 0
        this.state = this.seed
    }

    next() {
        this.state = (
            Math.imul(1664525, this.state)
            + 1013904223
        ) >>> 0

        return this.state / 4294967296
    }

    float(min = 0, max = 1) {
        if (
            !Number.isFinite(min) ||
            !Number.isFinite(max) ||
            min > max
        ) {
            throw new RangeError('Invalid range')
        }

        return min + this.next() * (max - min)
    }

    integer(min, max) {
        if (
            !Number.isInteger(min) ||
            !Number.isInteger(max) ||
            min > max
        ) {
            throw new RangeError('Invalid integer range')
        }

        return Math.floor(
            this.float(min, max + 1)
        )
    }

    boolean(probability = 0.5) {
        if (
            !Number.isFinite(probability) ||
            probability < 0 ||
            probability > 1
        ) {
            throw new RangeError('Invalid probability')
        }

        return this.next() < probability
    }

    pick(values) {
        if (!Array.isArray(values) || !values.length) {
            throw new Error('Empty collection')
        }

        return values[
            this.integer(0, values.length - 1)
        ]
    }

    shuffle(values) {
        const result = [...values]

        for (let i = result.length - 1; i > 0; i--) {
            const j = this.integer(0, i)

            ;[result[i], result[j]] = [
                result[j],
                result[i],
            ]
        }

        return result
    }

    reset() {
        this.state = this.seed
    }

    getState() {
        return {
            seed: this.seed,
            state: this.state,
        }
    }
}