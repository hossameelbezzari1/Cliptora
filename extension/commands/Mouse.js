const target = ['target', 'x', 'y']
const timed = ['timeout_ms']

export const MOUSE_SCHEMAS = Object.freeze({

    mouse_locate: [
        ['target'],
        [...timed],
    ],

    mouse_move: [
        [],
        [...target, 'steps', ...timed],
    ],

    mouse_click: [
        [],
        [...target, 'button', ...timed],
    ],

    mouse_down: [
        [],
        [...target, 'button', ...timed],
    ],

    mouse_up: [
        [],
        [...target, 'button', ...timed],
    ],

    mouse_drag: [
        [],
        [
            'target',
            'destination',
            'start_x',
            'start_y',
            'end_x',
            'end_y',
            'steps',
            ...timed,
        ],
    ],

    scroll: [
        [],
        [
            'target',
            'pixels',
            'delta_x',
            'delta_y',
            ...timed,
        ],
    ],
})

export const MOUSE_COMMANDS = new Set(
    Object.keys(MOUSE_SCHEMAS)
)

export const MOUSE_ALIASES = Object.freeze({
    MOUSELOCATE: 'mouse_locate',
    MOUSEMOVE: 'mouse_move',
    MOUSECLICK: 'mouse_click',
    MOUSEDOWN: 'mouse_down',
    MOUSEUP: 'mouse_up',
    MOUSEDRAG: 'mouse_drag',
})

export { executeMouse } from '../core/MouseManager.js'