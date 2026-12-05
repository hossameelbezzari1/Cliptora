export function cancelledError() {
    return Object.assign(
        new Error('Cancelled'),
        { code: 'cancelled' }
    )
}

export function assertNotCancelled(signal) {
    if (signal?.aborted) {
        throw cancelledError()
    }
}

export function sleep(ms, signal) {
    if (!Number.isFinite(ms) || ms < 0) {
        return Promise.reject(
            new RangeError('Invalid duration')
        )
    }

    return new Promise((resolve, reject) => {
        if (signal?.aborted) {
            reject(cancelledError())
            return
        }

        let timer

        const cleanup = () => {
            clearTimeout(timer)

            signal?.removeEventListener(
                'abort',
                onAbort
            )
        }

        const onAbort = () => {
            cleanup()
            reject(cancelledError())
        }

        timer = setTimeout(() => {
            cleanup()
            resolve()
        }, ms)

        signal?.addEventListener(
            'abort',
            onAbort,
            { once: true }
        )
    })
}

export function now() {
    return performance.now()
}

export class Stopwatch {
    constructor() {
        this.startedAt = null
        this.finishedAt = null
    }

    start() {
        this.startedAt = now()
        this.finishedAt = null

        return this
    }

    stop() {
        if (this.startedAt !== null) {
            this.finishedAt = now()
        }

        return this.elapsed()
    }

    elapsed() {
        if (this.startedAt === null) {
            return 0
        }

        return (
            (this.finishedAt ?? now())
            - this.startedAt
        )
    }

    reset() {
        this.startedAt = null
        this.finishedAt = null
    }
}