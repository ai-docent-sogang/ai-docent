import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {startSession} from '../static/api.js';
const source=fs.readFileSync(new URL('../static/app.js',import.meta.url),'utf8');
const fn=source.slice(source.indexOf('function startErrorText('),source.indexOf('function addMessage('));
const context={MIC_BLOCKED:'HTTPS required'};vm.createContext(context);vm.runInContext(fn,context);
assert.match(context.startErrorText({name:'NotReadableError'},'camera'),/CAMERA_BUSY/);
assert.match(context.startErrorText({name:'AbortError'},'camera'),/CAMERA_START_ABORTED/);
assert.match(context.startErrorText({name:'TypeError'},'audio'),/AUDIO_START/);
assert.match(context.startErrorText({name:'TypeError'},'camera'),/CAMERA_START/);
assert.match(context.startErrorText({name:'TypeError'},'session'),/SESSION_CONNECT/);
const original=globalThis.fetch;
try {
  globalThis.fetch=async()=>new Response('<html>Sign in</html>',{status:200,headers:{'Content-Type':'text/html'}});
  await assert.rejects(startSession(),e=>e.code==='SESSION_AUTH');
  globalThis.fetch=async()=>new Response('private server details',{status:500});
  await assert.rejects(startSession(),e=>e.code==='SESSION_HTTP' && e.status===500 && !e.message.includes('private'));
  globalThis.fetch=async()=>new Response(JSON.stringify({session_id:'test',reply:'hello'}),{headers:{'Content-Type':'application/json'}});
  assert.equal((await startSession()).session_id,'test');
  globalThis.fetch=async()=>{
    const response=new Response(JSON.stringify({session_id:'redirected-success'}),{headers:{'Content-Type':'application/json'}});
    Object.defineProperty(response,'redirected',{value:true});return response;
  };
  assert.equal((await startSession()).session_id,'redirected-success','valid session after redirect must be accepted');
  globalThis.fetch=async()=>new Response('Forbidden',{status:403});
  await assert.rejects(startSession(),e=>e.code==='SESSION_AUTH' && e.status===403);
  assert.match(context.startErrorText({code:'SESSION_AUTH',status:403},'session'),/HTTP 403/);
} finally {globalThis.fetch=original;}
console.log('PASS: camera/audio/session diagnostics, HTML authentication response, server error redaction, JSON success');
