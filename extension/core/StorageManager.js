const fail = (message, code = 'invalid_command') => Object.assign(new Error(message), { code })

// This function must remain self-contained: Chrome serializes it into the selected frame.
export async function executeStorageInPage(command, parameters, expectedOrigin) {
  if (location.origin !== expectedOrigin) throw new Error('Storage origin changed')
  const kind = parameters.kind || 'all'
  const safeName = name => !/token|secret|auth|session|password|credential|cookie|bearer|jwt|csrf|otp|key/i.test(name)
  const prefix = 'cliptora.macro.'
  const info = store => ({ count: store.length, keys: Object.keys(store).filter(safeName).slice(0, 200) })
  if (command === 'storage_usage') {
    const {usage, quota} = await navigator.storage.estimate()
    return {usage: usage ?? null, quota: quota ?? null}
  }
  if (command === 'storage_metadata') {
    const result = {}
    if (['all','local_storage'].includes(kind)) result.local_storage = info(localStorage)
    if (['all','session_storage'].includes(kind)) result.session_storage = info(sessionStorage)
    if (['all','indexeddb'].includes(kind)) result.indexeddb = {databases: typeof indexedDB.databases === 'function' ? (await indexedDB.databases()).slice(0,100).map(db => ({name:safeName(db.name || '') ? db.name : '[protected]',version:db.version})) : [], supported:typeof indexedDB.databases === 'function'}
    if (['all','cache'].includes(kind)) result.cache = {names:(await caches.keys()).filter(safeName).slice(0,100)}
    return result
  }
  if (command === 'storage_clear') {
    if (kind === 'local_storage') localStorage.clear()
    else if (kind === 'session_storage') sessionStorage.clear()
    else if (kind === 'cache') { for (const name of await caches.keys()) if (!(await caches.delete(name))) throw new Error('Cache deletion failed') }
    else if (kind === 'indexeddb') {
      if (typeof indexedDB.databases !== 'function') throw new Error('Database enumeration unavailable')
      for (const db of await indexedDB.databases()) if (db.name) await new Promise((resolve,reject) => { const req=indexedDB.deleteDatabase(db.name); req.onsuccess=resolve; req.onerror=()=>reject(new Error('Database deletion failed')); req.onblocked=()=>reject(new Error('Database deletion blocked by an open connection')) })
    } else throw new Error('Unsupported storage kind')
    return {kind,cleared:true}
  }
  const store = kind === 'local_storage' ? localStorage : kind === 'session_storage' ? sessionStorage : null
  if (!store) throw new Error('Local or session storage required')
  if (command === 'storage_count') return {count:store.length}
  if (command === 'storage_keys') return {keys:Object.keys(store).filter(safeName).slice(0,200)}
  const key = parameters.key
  if (command === 'storage_has_key') { if (!safeName(key)) throw new Error('Protected storage key'); return {exists:store.getItem(key)!==null} }
  if (!key.startsWith(prefix) || !safeName(key)) throw new Error('Only non-sensitive cliptora.macro.* keys support value access')
  if (command === 'storage_get') { const value=store.getItem(key); if(value!==null && value.length>16000) throw new Error('Storage value too large'); return {exists:value!==null,value} }
  if (command === 'storage_set') { store.setItem(key,String(parameters.value)); return {stored:true,key} }
  if (command === 'storage_delete') { const exists=store.getItem(key)!==null; store.removeItem(key); return {deleted:exists} }
  throw new Error('Unsupported storage command')
}
export class StorageManager {
  constructor(confirmations) { this.confirmations=confirmations }
  async execute(command, parameters, context) {
    if(context.signal.aborted) throw fail('Cancelled','cancelled')
    const aliases={local:'local_storage',session:'session_storage',local_storage:'local_storage',session_storage:'session_storage',indexeddb:'indexeddb',cache:'cache',all:'all'}
    const raw=String(parameters.kind || 'all').toLowerCase()
    if(!Object.hasOwn(aliases,raw)) throw fail('Invalid storage kind')
    const kind=aliases[raw]
    if (['storage_count','storage_keys','storage_has_key','storage_get','storage_set','storage_delete'].includes(command) && !['local_storage','session_storage'].includes(kind)) throw fail('Local or session storage required')
    if ('key' in parameters && (typeof parameters.key!=='string'||!parameters.key.trim()||parameters.key.length>200)) throw fail('Invalid storage key')
    if(command==='storage_set' && String(parameters.value).length>16000) throw fail('Storage value too large')
    const tabId=context.sessions.assertTab(context.session), frameId=context.session.activeFrameId || 0
    const tab=await chrome.tabs.get(tabId); context.tabs.assertAllowed(tab.url,context.allowedHosts)
    const frame=(await chrome.webNavigation.getAllFrames({tabId}))?.find(f=>f.frameId===frameId)
    if(!frame) throw fail('Frame unavailable','frame_not_found')
    context.tabs.assertAllowed(frame.url,context.allowedHosts)
    if(command==='storage_clear') {
      if(kind==='all'||frameId!==0) throw fail('Clear requires a specific storage kind in the main frame')
      this.confirmations.consume(parameters.confirmation_token,new URL(frame.url).hostname,`storage:${kind}`)
    }
    if(context.signal.aborted) throw fail('Cancelled','cancelled')
    const result=await context.tabs.run(tabId,executeStorageInPage,[command,{...parameters,kind},new URL(frame.url).origin],frameId)
    if(context.signal.aborted) throw fail('Cancelled','cancelled')
    return {tab_id:tabId,frame_id:frameId,...result}
  }
}
