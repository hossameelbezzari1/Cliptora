import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import {
  extractPageComponent,
  isInertiaPagePayload,
  mergeInertiaProps,
  resolvePageModuleKey,
  sanitizeInternalUrl,
} from '../../resources/js/lib/inertiaCore.ts'

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const repoRoot = path.resolve(__dirname, '../..')

function listPageKeys(dir: string, prefix = '../pages'): string[] {
  const keys: string[] = []
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name)
    if (entry.isDirectory()) {
      keys.push(...listPageKeys(full, `${prefix}/${entry.name}`))
    } else if (entry.name.endsWith('.tsx')) {
      keys.push(`${prefix}/${entry.name}`)
    }
  }
  return keys
}

test('resolvePageModuleKey resolves exact pages, index shorthands, and blocks traversal', () => {
  const keys = [
    '../pages/HomePage.tsx',
    '../pages/auth/LoginPage.tsx',
    '../pages/workflows/index.tsx',
  ]
  assert.equal(resolvePageModuleKey('HomePage', keys), '../pages/HomePage.tsx')
  assert.equal(resolvePageModuleKey('auth/LoginPage', keys), '../pages/auth/LoginPage.tsx')
  assert.equal(resolvePageModuleKey('workflows/index', keys), '../pages/workflows/index.tsx')
  assert.equal(resolvePageModuleKey('workflows', keys), '../pages/workflows/index.tsx')
  assert.equal(resolvePageModuleKey('auth/loginpage', keys), '../pages/auth/LoginPage.tsx')
  assert.throws(() => resolvePageModuleKey('../secret', keys), /Invalid Inertia page component/)
})

test('extractPageComponent handles default exports, named exports, and index Page exports', () => {
  const DefaultPage = () => null
  const EditorPage = () => null
  const WorkflowPage = () => null

  assert.equal(extractPageComponent({ default: DefaultPage }, 'HomePage'), DefaultPage)
  assert.equal(extractPageComponent({ EditorPage }, 'editor/EditorPage'), EditorPage)
  assert.equal(extractPageComponent({ WorkflowPage }, 'workflows/index'), WorkflowPage)
})

test('mergeInertiaProps preserves existing props on partial reloads and replaces on full visits', () => {
  const current = { auth: { user: { id: 1 } }, count: 10, filter: 'all' }
  const partial = mergeInertiaProps(current, { count: 25 }, ['count'])
  assert.deepEqual(partial, { auth: { user: { id: 1 } }, count: 25, filter: 'all' })

  const full = mergeInertiaProps(current, { auth: { user: { id: 1 } }, count: 1 })
  assert.deepEqual(full, { auth: { user: { id: 1 } }, count: 1 })
})

test('sanitizeInternalUrl and isInertiaPagePayload validate boundaries', () => {
  assert.equal(sanitizeInternalUrl('/projects/42/editor?tab=media'), '/projects/42/editor?tab=media')
  assert.equal(sanitizeInternalUrl('https://cliptora.test/settings?x=1'), '/settings?x=1')
  assert.equal(sanitizeInternalUrl('//evil.test/phish'), '/')

  assert.equal(
    isInertiaPagePayload({ component: 'HomePage', props: {}, url: '/dashboard', version: 'v1' }),
    true,
  )
  assert.equal(isInertiaPagePayload({ component: '', props: {} }), false)
})

test('every Inertia page component rendered by controllers exists in resources/js/pages/', () => {
  const controllersDir = path.join(repoRoot, 'app/http/controllers')
  const matches: string[] = []
  for (const entry of fs.readdirSync(controllersDir, { withFileTypes: true })) {
    if (!entry.isFile() || !entry.name.endsWith('.py')) continue
    const source = fs.readFileSync(path.join(controllersDir, entry.name), 'utf8')
    for (const m of source.matchAll(/(?:Inertia|self)\.render\(\s*request,\s*["']([^"']+)["']/g)) {
      matches.push(m[1])
    }
  }
  assert.ok(matches.length >= 8, 'Expected domain controllers to render Inertia pages')

  const pageKeys = listPageKeys(path.join(repoRoot, 'resources/js/pages'))
  for (const component of matches) {
    const resolved = resolvePageModuleKey(component, pageKeys)
    assert.ok(resolved, `Controller renders "${component}" which has no matching page file`)
  }
})
