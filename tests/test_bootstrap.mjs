import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
const code = readFileSync(new URL('../static/bootstrap.js',import.meta.url),'utf8')
  .replace("import('/static/app.js')", 'loadApp()');
for (const fails of [false,true]) {
  let handler, note;
  const form={appendChild:n=>{note=n;},addEventListener:(name,h)=>{handler=h;}};
  const document={getElementById:()=>form,createElement:()=>({setAttribute(){}})};
  vm.runInNewContext(code,{document,console:{error(){}},loadApp:()=>fails ? Promise.reject(new Error('module failed')) : Promise.resolve()});
  let prevented=false,stopped=false;
  const event={preventDefault(){prevented=true;},stopImmediatePropagation(){stopped=true;}};
  handler(event);assert.ok(prevented && stopped,'block native navigation during load');
  await new Promise(resolve=>setImmediate(resolve));
  prevented=false;handler(event);
  assert.equal(prevented,fails);
  if(fails)assert.match(note.textContent,/module failed/);
  else assert.equal(note.hidden,true);
}
console.log('PASS: startup form guard, successful load, visible module failure without navigation');
