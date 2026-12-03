export class VariableManager {
  constructor() { this.sessions=new WeakMap() }
  clear(session) { this.sessions.delete(session) }
  execute(command, parameters, context) {
    if(context.signal.aborted) throw Object.assign(new Error('Cancelled'),{code:'cancelled'})
    const session=context.session
    if(!session?.sessionId || session.state==='closed') throw new Error('Active session required')
    let values=this.sessions.get(session); if(!values) { values=new Map();this.sessions.set(session,values) }
    const {name,value}=parameters
    if(name!==undefined && (typeof name!=='string'||! /^[A-Za-z_][A-Za-z0-9_.-]{0,100}$/.test(name)||/token|secret|password|credential|cookie|otp|auth/i.test(name)||name.split('.').some(k=>['__proto__','constructor','prototype'].includes(k)))) throw new Error('Invalid or protected variable name')
    switch(command) {
      case 'set_variable': { if(!values.has(name)&&values.size>=200) throw new Error('Variable limit exceeded'); const json=JSON.stringify(value); if(json===undefined||json.length>16000) throw new Error('Invalid variable value'); values.set(name,JSON.parse(json)); return {name,stored:true} }
      case 'get_variable': return {name,value:structuredClone(values.get(name)??null),exists:values.has(name)}
      case 'variable_exists': return {name,exists:values.has(name)}
      case 'delete_variable': return {name,deleted:values.delete(name)}
      case 'list_variables': return {names:[...values.keys()],count:values.size}
      case 'clear_variables': values.clear(); return {cleared:true}
      default: throw new Error('Unsupported variable command')
    }
  }
}
