const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const ts = require('typescript')

const forms = [
  'pages/auth/RegisterPage.tsx', 'pages/auth/ForgotPage.tsx', 'pages/auth/ResetPage.tsx',
  'pages/auth/LoginPage.tsx', 'pages/profile/ProfilePage.tsx', 'pages/ai-studio/AIStudioPage.tsx',
  'components/projects/ProjectModal.tsx', 'components/home/projects/ProjectModal.tsx',
  'components/home/workflows/WorkflowModal.tsx',
]

function descendants(root, predicate) {
  const found = []
  function visit(node) {
    if (predicate(node)) found.push(node)
    ts.forEachChild(node, visit)
  }
  visit(root)
  return found
}

for (const file of forms) {
  test(file + ' has an explicit submit action', () => {
    const source = fs.readFileSync(path.join(__dirname, '../src', file), 'utf8')
    const tree = ts.createSourceFile(file, source, ts.ScriptTarget.Latest, true)
    const forms = descendants(tree, node => ts.isJsxElement(node) && node.openingElement.tagName.getText() === 'form')
    assert.ok(forms.length)
    for (const form of forms) {
      const submits = descendants(form, node =>
        (ts.isJsxOpeningElement(node) || ts.isJsxSelfClosingElement(node)) &&
        ['Button', 'button'].includes(node.tagName.getText()) &&
        node.attributes.properties.some(attr =>
          ts.isJsxAttribute(attr) && attr.name.getText() === 'type' && attr.initializer?.text === 'submit'))
      assert.equal(submits.length, 1)
    }
  })
}
