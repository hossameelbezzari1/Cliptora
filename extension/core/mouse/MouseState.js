export const MOUSE_STATUS = Object.freeze({
    IDLE: 'idle',
    RUNNING: 'running',
    PAUSED: 'paused',
    COMPLETED: 'completed',
    CANCELLED: 'cancelled',
    FAILED: 'failed',
})

export class MouseState {
    constructor() {
        this.reset()
    }

    reset() {
        this.x = 0
        this.y = 0

        this.status = MOUSE_STATUS.IDLE

        this.progress = 0
        this.currentStep = 0
        this.totalSteps = 0

        this.startedAt = null
        this.finishedAt = null

        this.error = null
    }

    setPosition(x, y) {
        if (
            !Number.isFinite(x) ||
            !Number.isFinite(y)
        ) {
            throw new Error('Invalid position')
        }

        this.x = x
        this.y = y
    }

    getPosition() {
        return {
            x: this.x,
            y: this.y,
        }
    }

    start(totalSteps = 0) {
        this.status = MOUSE_STATUS.RUNNING
        this.totalSteps = totalSteps
        this.currentStep = 0
        this.progress = 0
        this.startedAt = Date.now()
        this.finishedAt = null
        this.error = null
    }

    pause() {
        if (this.status === MOUSE_STATUS.RUNNING) {
            this.status = MOUSE_STATUS.PAUSED
        }
    }

    resume() {
        if (this.status === MOUSE_STATUS.PAUSED) {
            this.status = MOUSE_STATUS.RUNNING
        }
    }

    setProgress(step) {
        this.currentStep = step

        this.progress = this.totalSteps > 0
            ? Math.min(
                100,
                Math.max(
                    0,
                    step / this.totalSteps * 100
                )
            )
            : 0
    }

    complete() {
        this.status = MOUSE_STATUS.COMPLETED
        this.progress = 100
        this.finishedAt = Date.now()
    }

    cancel() {
        this.status = MOUSE_STATUS.CANCELLED
        this.finishedAt = Date.now()
    }

    fail(error) {
        this.status = MOUSE_STATUS.FAILED
        this.error = error?.message ?? String(error)
        this.finishedAt = Date.now()
    }

    isPaused() {
        return this.status === MOUSE_STATUS.PAUSED
    }

    isRunning() {
        return this.status === MOUSE_STATUS.RUNNING
    }

    snapshot() {
        return {
            position: this.getPosition(),
            status: this.status,
            progress: this.progress,
            currentStep: this.currentStep,
            totalSteps: this.totalSteps,
            startedAt: this.startedAt,
            finishedAt: this.finishedAt,
            error: this.error,
        }
    }
}