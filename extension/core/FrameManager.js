export const FRAME_COMMANDS=new Set(['list_frames','switch_frame','switch_to_main_frame'])
export async function assertFrame(context,tabId,frameId=context.session.activeFrameId||0) {
 const frame=(await chrome.webNavigation.getAllFrames({tabId}))?.find(f=>f.frameId===frameId)
 if(!frame) throw Object.assign(new Error('Frame unavailable'),{code:'frame_not_found'})
 context.tabs.assertAllowed(frame.url,context.allowedHosts);return frame
}
export async function executeFrame(command,parameters,context) {
 const tabId=context.sessions.assertTab(context.session)
 const tab=await chrome.tabs.get(tabId);context.tabs.assertAllowed(tab.url,context.allowedHosts)
 if(command==='list_frames') { const frames=await chrome.webNavigation.getAllFrames({tabId});return {tab_id:tabId,frames:(frames||[]).filter(f=>{try{context.tabs.assertAllowed(f.url,context.allowedHosts);return true}catch{return false}}).map(f=>({frame_id:f.frameId,parent_frame_id:f.parentFrameId,url:f.url.slice(0,4000)}))} }
 const frameId=command==='switch_to_main_frame'?0:parameters.frame_id
 if(!Number.isInteger(frameId)) throw new Error('A frame_id is required')
 await assertFrame(context,tabId,frameId)
 context.session.activeFrameId=frameId;await context.sessions.persist();return {tab_id:tabId,frame_id:frameId}
}
