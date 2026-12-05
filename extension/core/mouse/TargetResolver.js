export class TargetResolver {
    static center(rect) {
        if (
            !rect ||
            !Number.isFinite(rect.x) ||
            !Number.isFinite(rect.y) ||
            !Number.isFinite(rect.width) ||
            !Number.isFinite(rect.height) ||
            rect.width <= 0 ||
            rect.height <= 0
        ) {
            throw Object.assign(
                new Error('Invalid element rectangle'),
                { code: 'invalid_target' }
            )
        }

        return {
            x: rect.x + rect.width / 2,
            y: rect.y + rect.height / 2,
        }
    }

    static isInsideViewport(position, viewport) {
        return (
            position.x >= 0 &&
            position.y >= 0 &&
            position.x < viewport.viewport_width &&
            position.y < viewport.viewport_height
        )
    }

    static describe(rect, viewport) {
        const position = this.center(rect)

        return {
            position,
            rect,
            viewport,
            inside_viewport: this.isInsideViewport(
                position,
                viewport
            ),
        }
    }
}