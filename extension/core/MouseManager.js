const fail=(message,code='invalid_command')=>Object.assign(new Error(message),{code})
export async function executeMouse(command, parameters, context, executeExisting) {
 const p={...parameters}; const own=k=>Object.hasOwn(p,k)
 if(context.signal.aborted) throw fail('Cancelled','cancelled')
 const pair=(x,y)=>{if(own(x)!==own(y)) throw fail(`Both ${x} and ${y} are required`);if(own(x)&&(!Number.isFinite(p[x])||!Number.isFinite(p[y])||p[x]<0||p[y]<0)) throw fail('Invalid coordinates');return own(x)}
 if(own('steps')&&p.steps!==1) throw fail('Multi-step input is not supported','unsupported_operation')
 if(own('button')&&!['left','right'].includes(p.button)) throw fail('Unsupported mouse button','unsupported_operation')
 if(command==='mouse_click'&&p.button==='right') throw fail('Use RIGHTCLICK for right button','unsupported_operation')
 if(command==='mouse_drag') { if(!p.target||pair('start_x','start_y')) throw fail('Drag requires a source selector','unsupported_operation');const end=pair('end_x','end_y');if(Boolean(p.destination)===end) throw fail('Choose one drag destination') }
 else if(command==='scroll') {if(own('pixels')&&own('delta_y')) throw fail('Choose pixels or delta_y')}
 else if(Boolean(p.target)===pair('x','y')) throw fail('Choose selector or coordinates')
 const tabId=context.sessions.assertTab(context.session), frameId=context.session.activeFrameId||0
 const tab=await chrome.tabs.get(tabId);context.tabs.assertAllowed(tab.url,context.allowedHosts)
 const frame=(await chrome.webNavigation.getAllFrames({tabId}))?.find(f=>f.frameId===frameId)
 if(!frame) throw fail('Frame unavailable','frame_not_found');context.tabs.assertAllowed(frame.url,context.allowedHosts)
 if(context.signal.aborted) throw fail('Cancelled','cancelled')
 const result=await executeExisting(command,p)
 if(context.signal.aborted) throw fail('Cancelled','cancelled')
 return {...result,tab_id:tabId,frame_id:frameId,input_mode:'synthetic_dom_events'}
}
