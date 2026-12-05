import { MouseState } from './MouseState.js'
import { PathBuilder } from './PathBuilder.js'
import { Stopwatch, sleep, assertNotCancelled } from './Timing.js'
import { ease } from './Easing.js'
import { clamp } from './MathFunctions.js'
import { interpolate, pathLength, boundingBox } from './Geometry.js'

export class MotionRunner {
    constructor() {
        this.state = new MouseState()
        this.stopwatch = new Stopwatch()
        this.controller = null
    }

    getState() {
        return this.state.snapshot()
    }

    pause() {
        this.state.pause()
        return this.getState()
    }

    resume() {
        this.state.resume()
        return this.getState()
    }

    cancel() {
        this.controller?.abort()
        return this.getState()
    }

    createPreview({
        start,
        end,
        control1,
        control2,
        segments = 60,
    }) {
        const builder = new PathBuilder()

        builder.moveTo(start.x, start.y)

        if (control1 && control2) {
            builder.cubicTo(
                control1,
                control2,
                end,
                segments
            )
        } else if (control1) {
            builder.quadraticTo(
                control1,
                end,
                segments
            )
        } else {
            builder.lineTo(
                end.x,
                end.y,
                segments
            )
        }

        const points = builder.build()

        return {
            points,
            length: pathLength(points),
            bounds: boundingBox(points),
            svg: builder.toSVG(),
        }
    }

    async waitWhilePaused(signal) {
        while (this.state.isPaused()) {
            assertNotCancelled(signal)
            await sleep(50, signal)
        }

        assertNotCancelled(signal)
    }

    async preview({
        start,
        end,
        duration_ms = 1000,
        easing = 'easeInOutCubic',
        frames = 60,
        onFrame = () => {},
        signal,
    }) {
        if (this.controller) {
            throw new Error('Preview already running')
        }

        if (
            !Number.isInteger(frames) ||
            frames < 1 ||
            frames > 1000
        ) {
            throw new Error('Invalid frames')
        }

        if (
            !Number.isFinite(duration_ms) ||
            duration_ms < 0 ||
            duration_ms > 60000
        ) {
            throw new Error('Invalid duration')
        }

        for (const point of [start, end]) {
            if (
                !point ||
                !Number.isFinite(point.x) ||
                !Number.isFinite(point.y)
            ) {
                throw new Error('Invalid point')
            }
        }

        ease(easing, 0)

        const controller = new AbortController()
        this.controller = controller

        const abort = () => controller.abort()

        signal?.addEventListener(
            'abort',
            abort,
            { once: true }
        )

        if (signal?.aborted) abort()

        const activeSignal = controller.signal

        this.state.start(frames)
        this.stopwatch.start()

        try {
            for (let i = 0; i <= frames; i++) {
                await this.waitWhilePaused(activeSignal)

                const progress = clamp(i / frames)

                const value = ease(
                    easing,
                    progress
                )

                const position = interpolate(
                    start,
                    end,
                    value
                )

                this.state.setPosition(
                    position.x,
                    position.y
                )

                this.state.setProgress(i)

                await onFrame({
                    ...this.state.snapshot(),
                    elapsed_ms: this.stopwatch.elapsed(),
                })

                assertNotCancelled(activeSignal)

                if (i < frames) {
                    await sleep(
                        duration_ms / frames,
                        activeSignal
                    )
                }
            }

            this.state.complete()

            return this.state.snapshot()

        } catch (error) {
            if (activeSignal.aborted) {
                this.state.cancel()
            } else {
                this.state.fail(error)
            }

            throw error

        } finally {
            this.stopwatch.stop()

            signal?.removeEventListener(
                'abort',
                abort
            )

            this.controller = null
        }
    }
}