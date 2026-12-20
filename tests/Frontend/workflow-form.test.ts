import test from 'node:test'
import assert from 'node:assert/strict'
import { parseTags } from '../../resources/js/components/ui/tags.ts'
import { formDraftPath, restoreFormDraft, serializeFormDraft } from '../../resources/js/components/workflow/editor/form/formDraft.ts'
import {
  disabledFormFields, fieldError, formDefaults, formSubmissionValues,
  readFields, updateFormField, validateFormValue,
} from '../../resources/js/components/workflow/editor/form/formTypes.ts'

const fields = readFields([
  { name: 'title', type: 'text', default: 'Untitled' },
  { name: 'notify_telegram', type: 'checkbox', default: false },
  { name: 'telegram_chat_id', type: 'text', required: true },
  { name: 'tags', type: 'text' },
  { name: 'hashtags', type: 'text' },
])

test('legacy Telegram field keeps its value but does not participate while disabled', () => {
  const values = { ...formDefaults(fields), telegram_chat_id: '42', extra: 'obsolete' }
  const disabled = disabledFormFields(fields, values)
  assert.deepEqual([...disabled], ['telegram_chat_id'])
  const submitted = formSubmissionValues(fields.filter(f => !disabled.has(f.name)), values)
  assert.equal(Object.hasOwn(submitted, 'telegram_chat_id'), false)
  assert.equal(Object.hasOwn(submitted, 'extra'), false)
  values.notify_telegram = true
  assert.equal(disabledFormFields(fields, values).size, 0)
  assert.equal(formSubmissionValues(fields, values).telegram_chat_id, '42')
  const always = readFields(updateFormField(fields, 2, { ...fields[2], disabled_if: null }))
  assert.equal(disabledFormFields(always, {}).size, 0)
})

test('conditions support inverted toggles, defaults, chains, rename and removal', () => {
  const form = readFields([
    { name: 'color', type: 'select', disabled_if: { custom: false } },
    { name: 'custom', type: 'checkbox', disabled_if: { auto: true }, default: true },
    { name: 'auto', type: 'toggle', default: true },
  ])
  assert.equal(form[2].type, 'checkbox')
  assert.deepEqual([...disabledFormFields(form, {})], ['color', 'custom'])
  assert.equal(disabledFormFields(form, { auto: false }).size, 0)
  const renamed = updateFormField(form, 2, { ...form[2], name: 'use_auto' })
  assert.deepEqual(renamed[1].disabled_if, { use_auto: true })
  assert.equal(updateFormField(renamed, 2)[1].disabled_if, null)
  const cycle = updateFormField(form, 2, { ...form[2], disabled_if: { custom: true } })
  assert.match(fieldError(cycle[2], cycle), /loop/)
})

test('draft uses the authenticated workflow route and skips unsaved workflows', () => {
  assert.equal(formDraftPath(2, 8, 'trigger'), '/workflows/2/definitions/8/form-drafts/trigger')
  assert.equal(formDraftPath(2, null, 'trigger'), undefined)
  assert.equal(formDraftPath(0, 8, 'trigger'), undefined)
})

test('draft restores compatible inputs, omits sensitive fields and resets safely', () => {
  const form = [...fields, ...readFields([
    { name: 'count', type: 'number', default: 5 },
    { name: 'api_key', type: 'text' },
    { name: 'mode', type: 'select', options: ['a', 'b'] },
  ])]
  const values = {
    title: '', count: 0, tags: 'A, B', notify_telegram: true, telegram_chat_id: '42', mode: 'b',
  }
  const draft = { ...values, api_key: 'private', obsolete: 'unknown' }
  assert.deepEqual(JSON.parse(serializeFormDraft(form, draft)), { values })
  assert.deepEqual(restoreFormDraft(form, draft), { ...formDefaults(form), ...values })
  const changed = readFields([{ name: 'mode', type: 'select', options: ['a'] }, { name: 'count', type: 'text' }])
  assert.deepEqual(restoreFormDraft(changed, values), { mode: '', count: '' })
  assert.deepEqual(JSON.parse(serializeFormDraft(form, formDefaults(form))), { values: {} })
})

test('draft sends only upload IDs and restores valid project files for execution', () => {
  for (const kind of ['video', 'image', 'file'] as const) {
    const form = readFields([{ name: 'upload', type: kind, required: true }])
    const upload = { media_id: 3, name: 'my file', kind, size_bytes: 10, mime: 'application/octet-stream' }
    assert.deepEqual(JSON.parse(serializeFormDraft(form, { upload })), { values: { upload: { media_id: 3 } } })
    const restored = restoreFormDraft(form, { upload })
    assert.deepEqual(formSubmissionValues(form, restored), { upload })
    assert.equal(validateFormValue(form[0], restored.upload), '')
    for (const invalid of [undefined, { media_id: 3 }, { ...upload, media_id: 0 }, { ...upload, kind: 'other' }]) {
      assert.deepEqual(restoreFormDraft(form, { upload: invalid }), { upload: null })
    }
    assert.deepEqual(JSON.parse(serializeFormDraft(form, { upload: null })), { values: {} })
  }
})

test('tag fields retain phrases, remove empty and repeated items and submit comma-separated text', () => {
  assert.equal(fields[3].type, 'tags')
  assert.equal(fields[4].type, 'tags')
  assert.deepEqual(parseTags(' Film, two words\nfilm، فن ، , '), ['Film', 'two words', 'فن'])
  const form = readFields([{ name: 'topics', type: 'tags', required: true }])
  assert.equal(formSubmissionValues(form, { topics: 'Blue, blue, Red' }).topics, 'Blue, Red')
  assert.match(validateFormValue(form[0], formSubmissionValues(form, { topics: ' , ' }).topics), /required/)
})

test('a removed dynamic option cannot be submitted from a previous draft', () => {
  const form = readFields([{ name: 'channel', type: 'select', option_source: 'youtube_pickle_accounts', options: ['current'] }])
  assert.equal(formSubmissionValues(form, { channel: 'stale' }).channel, '')
  assert.equal(formSubmissionValues(form, { channel: 'current' }).channel, 'current')
})
