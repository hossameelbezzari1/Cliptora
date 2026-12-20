const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const ts = require('typescript')

const source = fs.readFileSync(path.join(__dirname, '../../resources/js/components/editor/preview/previewGeometry.ts'), 'utf8')
const js = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 } }).outputText
const exportsFromGeometry = {}
new Function('exports', 'require', js)(exportsFromGeometry, require)
const { getObjectTransform, getTransformDelta, resetTransform } = exportsFromGeometry
const fakeClip = { type: 'video', props: { x: 14, rotation: 20, scale: 1.3 } }

test('image and video objects default to whole canvas; text objects start with a smaller selection frame', () => {
  assert.deepEqual([getObjectTransform({ type: 'video' }).width, getObjectTransform({ type: 'image' }).height], [100, 100])
  const text = getObjectTransform({ type: 'text' })
  assert.deepEqual([text.x, text.y, text.width, text.height], [20, 35, 60, 22])
})

test('saved clip transform and drag preview merge without dropping other properties', () => {
  const result = getObjectTransform(fakeClip, { x: 40, width: 70 })
  assert.deepEqual([result.x, result.width, result.rotation, result.scale], [40, 70, 20, 1.3])
})

test('dragging a preview object changes only its X and Y percentages', () => {
  const gesture = { tool: 'move', startX: 100, startY: 100, centerX: 300, centerY: 200, initialAngle: 0, initial: getObjectTransform(fakeClip) }
  assert.deepEqual(getTransformDelta(gesture, 150, 75, 500, 250), { x: 24, y: -10 })
})

/**
 * Convert an object's local normalized point into stage pixels.
 * This matches the CSS rotate/scale transform around its center.
 */
function worldPoint(transform, u, v, sw, sh) {
  const width = transform.width / 100 * sw
  const height = transform.height / 100 * sh

  const cx = transform.x / 100 * sw + width / 2
  const cy = transform.y / 100 * sh + height / 2

  const angle = transform.rotation * Math.PI / 180

  const localX =
    (u - 0.5) * width *
    transform.scale *
    (transform.flip_x ? -1 : 1)

  const localY =
    (v - 0.5) * height *
    transform.scale *
    (transform.flip_y ? -1 : 1)

  return {
    x: cx + localX * Math.cos(angle) - localY * Math.sin(angle),
    y: cy + localX * Math.sin(angle) + localY * Math.cos(angle),
  }
}

function near(actual, expected, tolerance = 0.15) {
  assert.ok(
    Math.abs(actual - expected) <= tolerance,
    `Expected ${actual} near ${expected} (tolerance=${tolerance})`
  )
}

function nearPoint(actual, expected, tolerance = 0.15) {
  near(actual.x, expected.x, tolerance)
  near(actual.y, expected.y, tolerance)
}

function resizeGesture(initial, handle = 'se') {
  return {
    tool: 'resize',
    resizeHandle: handle,
    startX: 0,
    startY: 0,
    centerX: 0,
    centerY: 0,
    initialAngle: 0,
    initial,
  }
}

test('unrotated southeast resize preserves the top-left anchor', () => {
  const initial = getObjectTransform({
    type: 'video',
    props: {
      x: 14,
      y: 10,
      width: 50,
      height: 50,
      rotation: 0,
      scale: 1,
    },
  })

  const patch = getTransformDelta(
    resizeGesture(initial),
    50,
    25,
    500,
    250
  )

  assert.deepEqual(patch, {
    width: 60,
    height: 60,
    x: 14,
    y: 10,
  })
})

test('scaled resize converts screen pixels into local dimensions', () => {
  const initial = getObjectTransform({
    type: 'video',
    props: {
      width: 50,
      height: 50,
      rotation: 0,
      scale: 2,
    },
  })

  const result = getTransformDelta(
    resizeGesture(initial),
    50,
    25,
    500,
    250
  )

  assert.equal(result.width, 55)
  assert.equal(result.height, 55)

  const updated = { ...initial, ...result }

  nearPoint(
    worldPoint(updated, 0, 0, 500, 250),
    worldPoint(initial, 0, 0, 500, 250)
  )
})

test('rotated resize follows the pointer and preserves its opposite anchor', () => {
  const sw = 500
  const sh = 250

  const initial = getObjectTransform(fakeClip)

  const patch = getTransformDelta(
    resizeGesture(initial),
    50,
    25,
    sw,
    sh
  )

  const updated = { ...initial, ...patch }

  const oldAnchor = worldPoint(initial, 0, 0, sw, sh)
  const newAnchor = worldPoint(updated, 0, 0, sw, sh)

  nearPoint(newAnchor, oldAnchor)

  const oldHandle = worldPoint(initial, 1, 1, sw, sh)
  const newHandle = worldPoint(updated, 1, 1, sw, sh)

  nearPoint(newHandle, {
    x: oldHandle.x + 50,
    y: oldHandle.y + 25,
  })

  assert.ok(updated.width > initial.width)
  assert.ok(updated.height > initial.height)

  assert.equal(updated.rotation, initial.rotation)
  assert.equal(updated.scale, initial.scale)
})

const resizeHandles = [
  { id: 'nw', u: 0, v: 0 },
  { id: 'n',  u: 0.5, v: 0 },
  { id: 'ne', u: 1, v: 0 },
  { id: 'e',  u: 1, v: 0.5 },
  { id: 'se', u: 1, v: 1 },
  { id: 's',  u: 0.5, v: 1 },
  { id: 'sw', u: 0, v: 1 },
  { id: 'w',  u: 0, v: 0.5 },
]

for (const handle of resizeHandles) {
  test(`resize ${handle.id} preserves the opposite anchor`, () => {
    const sw = 640
    const sh = 360

    const initial = getObjectTransform({
      type: 'image',
      props: {
        x: 20,
        y: 15,
        width: 40,
        height: 35,
        rotation: 35,
        scale: 1.6,
      },
    })

    const patch = getTransformDelta(
      resizeGesture(initial, handle.id),
      18,
      12,
      sw,
      sh
    )

    const updated = { ...initial, ...patch }

    nearPoint(
      worldPoint(
        updated,
        1 - handle.u,
        1 - handle.v,
        sw,
        sh
      ),
      worldPoint(
        initial,
        1 - handle.u,
        1 - handle.v,
        sw,
        sh
      )
    )

    if (handle.u === 0.5) {
      assert.equal(updated.width, initial.width)
    }

    if (handle.v === 0.5) {
      assert.equal(updated.height, initial.height)
    }

    assert.ok(updated.width > 0)
    assert.ok(updated.height > 0)
  })
}

for (const flips of [
  { flip_x: true, flip_y: false },
  { flip_x: false, flip_y: true },
  { flip_x: true, flip_y: true },
]) {
  test(`resize preserves anchor with flips ${JSON.stringify(flips)}`, () => {
    const sw = 500
    const sh = 300

    const initial = getObjectTransform({
      type: 'image',
      props: {
        x: 10,
        y: 20,
        width: 45,
        height: 40,
        rotation: 25,
        scale: 1.4,
        ...flips,
      },
    })

    const patch = getTransformDelta(
      resizeGesture(initial),
      20,
      -15,
      sw,
      sh
    )

    const updated = { ...initial, ...patch }

    nearPoint(
      worldPoint(updated, 0, 0, sw, sh),
      worldPoint(initial, 0, 0, sw, sh)
    )

    const oldHandle = worldPoint(initial, 1, 1, sw, sh)

    nearPoint(
      worldPoint(updated, 1, 1, sw, sh),
      {
        x: oldHandle.x + 20,
        y: oldHandle.y - 15,
      }
    )
  })
}

test('resize respects minimum and maximum dimensions', () => {
  const initial = getObjectTransform({
    type: 'video',
    props: {
      width: 40,
      height: 40,
      rotation: 0,
      scale: 1,
    },
  })

  const gesture = resizeGesture(initial)

  const minimum = getTransformDelta(
    gesture, -100000, -100000, 500, 250
  )

  const maximum = getTransformDelta(
    gesture, 100000, 100000, 500, 250
  )

  assert.equal(minimum.width, 0.1)
  assert.equal(minimum.height, 0.1)

  assert.equal(maximum.width, 400)
  assert.equal(maximum.height, 400)
})

test('resize without pointer movement keeps the current transform', () => {
  const initial = getObjectTransform(fakeClip)

  const result = getTransformDelta(
    resizeGesture(initial),
    0,
    0,
    500,
    250
  )

  assert.deepEqual(result, {
    width: initial.width,
    height: initial.height,
    x: initial.x,
    y: initial.y,
  })
})

test('resize without an explicit handle defaults to southeast', () => {
  const initial = getObjectTransform(fakeClip)

  const gesture = resizeGesture(initial)

  const expected = getTransformDelta(
    gesture, 30, 20, 500, 250
  )

  delete gesture.resizeHandle

  assert.deepEqual(
    getTransformDelta(gesture, 30, 20, 500, 250),
    expected
  )
})

test('scale uses distance from center and rotation uses angle around center', () => {
  const initial = getObjectTransform({ type: 'text', props: { scale: 1 } })
  const common = { startX: 110, startY: 100, centerX: 100, centerY: 100, initialAngle: 0, initial }
  assert.equal(getTransformDelta({ ...common, tool: 'scale' }, 120, 100, 500, 300).scale, 2)
  assert.equal(getTransformDelta({ ...common, tool: 'rotate' }, 100, 110, 500, 300).rotation, 90)
})

test('reset values stay normalized to the canvas', () => {
  assert.deepEqual([resetTransform.x, resetTransform.y, resetTransform.width, resetTransform.height, resetTransform.scale, resetTransform.rotation], [0, 0, 100, 100, 1, 0])
})

test('crop can hide left, top, right and bottom edges without exceeding the visible source', () => {
  const { calculateCropMargin } = exportsFromGeometry
  assert.equal(calculateCropMargin('left', 0, 0, 10, 100), 10)
  assert.equal(calculateCropMargin('right', 0, 0, -10, 100), 10)
  assert.equal(calculateCropMargin('top', 15, 0, 20, 100), 35)
  assert.equal(calculateCropMargin('bottom', 0, 0, -20, 100), 20)
  assert.equal(calculateCropMargin('left', 80, 12, 50, 100), 83)
  assert.equal(calculateCropMargin('right', 5, 90, -25, 100), 5)
  assert.equal(calculateCropMargin('left', 20, 10, -80, 100), 0)
})
