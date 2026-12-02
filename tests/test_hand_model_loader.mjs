import assert from 'node:assert/strict';
import {prepareHandModel, downloadHandAsset, loadHandVision} from '../static/pointing/controller.mjs';
const prepare = options => prepareHandModel({...options, verifyBytes:async()=>true});
const phases=[], delegates=[];
const instance={detectForVideo(){}};
const loadVision=async()=>({FilesetResolver:{forVisionTasks:async()=>({wasmBinaryPath:'/engine.wasm',wasmLoaderPath:'/engine.js'})},
  HandLandmarker:{createFromOptions:async(files,opts)=>{
    delegates.push(opts.baseOptions.delegate);
    assert.ok(opts.baseOptions.modelAssetBuffer instanceof Uint8Array);
    assert.ok(files.wasmBinaryPath.startsWith('blob:'));
    assert.ok(files.wasmLoaderPath.startsWith('blob:'));
    if(opts.baseOptions.delegate==='GPU')throw new Error('GPU unavailable');
    return instance;
  }}});
const fetchAsset=async(url,opts)=>{
  assert.equal(opts.credentials,'same-origin');assert.equal(opts.cache,'no-cache');
  if(url.endsWith('.wasm'))return new Response(new Uint8Array([0,97,115,109,1,0,0,0]));
  if(url.endsWith('.js'))return new Response('var ModuleFactory = function(){};');
  return new Response(new Uint8Array([1,2,3]));
};
assert.equal(await prepare({loadVision,fetchAsset,onPhase:p=>phases.push(p)}),instance);
assert.deepEqual(delegates,['GPU','CPU']);
assert.deepEqual(phases,['module','wasm','wasm-download','loader-download','model-download','gpu','cpu']);
delegates.length=0;
assert.equal(await prepare({loadVision,fetchAsset,preferCPU:true}),instance);
assert.deepEqual(delegates,['CPU']);
await assert.rejects(prepare({loadVision,fetchAsset:async()=>new Response('<html>Sign in</html>',{headers:{'Content-Type':'text/html'}})}),e=>/blocked or redirected/.test(e.message));
await assert.rejects(prepare({loadVision,fetchAsset:async()=>new Response('bad wasm')}),/valid WebAssembly/);
await assert.rejects(prepare({loadVision:async()=>{throw new TypeError('Module failed');}}),TypeError);
console.log('PASS: authenticated WASM/JS/model downloads, binary validation, Blob URLs, CPU-first Android path and GPU fallback');

const requests=[];
const bytes=await downloadHandAsset('/static/pointing/assets/wasm/vision_wasm_internal.wasm', {
  fetchAsset:async(url,opts)=>{requests.push({url,opts});if(!url.startsWith('https:'))throw new TypeError('Failed to fetch');return new Response(new Uint8Array([1,2,3]));},
  verifyBytes:async(value,hash)=>value.length===3 && hash.length===64,
});
assert.equal(bytes.length,3);assert.equal(requests[1].opts.credentials,'omit');
assert.match(requests[1].url,/tasks-vision@0.10.21/);
await assert.rejects(downloadHandAsset('/static/pointing/assets/hand_landmarker.task', {
  fetchAsset:async()=>new Response(new Uint8Array([0])),verifyBytes:async()=>false,
}),/integrity check/);
console.log('PASS: pinned public-asset fallback without credentials; corrupt downloads rejected');

const moduleRequests=[];
const loaded=await loadHandVision({
  fetchAsset:async(url,options)=>{
    moduleRequests.push({url,options});
    if(!url.startsWith('https:'))throw new TypeError('Failed to fetch');
    return new Response('export const test = true;');
  },verifyBytes:async()=>true,
  importModule:async url=>{assert.ok(url.startsWith('blob:'));return {loaded:true};},
});
assert.equal(loaded.loaded,true);
assert.match(moduleRequests[1].url,/tasks-vision@0.10.21\/vision_bundle.mjs/);
assert.equal(moduleRequests[1].options.credentials,'omit');
console.log('PASS: SDK module also uses pinned public fallback and verified Blob import');
