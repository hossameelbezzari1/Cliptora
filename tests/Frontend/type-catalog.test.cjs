const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const ts = require('typescript')

const source = fs.readFileSync(path.join(__dirname, '../../resources/js/components/workflow/types/workflowLiveTypeRegistry.ts'), 'utf8')
const js = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
}).outputText

function loadCatalog(response) {
  const registry = {}
  new Function('exports', 'require', js)(registry, () => ({ api: async () => response }))
  return registry.fetchWorkflowTypeCatalog()
}

test('invalid type catalogs never reach the editor or link validation', async () => {
  for (const payload of [null, [], {}, { nodes: {} }, { nodes: [null] }, { nodes: [{}] }]) {
    await assert.rejects(loadCatalog(payload), /type catalog could not be read/)
  }
})

test('valid empty and populated catalogs pass through without changing metadata', async () => {
  for (const nodes of [[], [{ node_type: 'core.manual_trigger', contract_status: 'undeclared' }]]) {
    const payload = { version: 3, nodes, total_nodes: nodes.length, declared_contract_nodes: 0 }
    assert.equal(await loadCatalog(payload), payload)
  }
})
