import assert from 'node:assert/strict';
import {downloadHandAsset, createPointingDetector} from '../static/pointing/controller.mjs';
const url='/static/pointing/assets/hand_landmarker.task';
const entries=new Map(); let calls=0;
const cache={match:async k=>entries.get(k)?.clone(),put:async(k,v)=>entries.set(k,v.clone()),delete:async k=>entries.delete(k)};
const opts={cacheStorage:{open:async()=>cache},inFlight:new Map(),verifyBytes:async b=>b[0]===42,
 fetchAsset:async()=>{calls++;return new Response(new Uint8Array([42]));}};
await Promise.all([downloadHandAsset(url,opts),downloadHandAsset(url,opts)]);
assert.equal(calls,1,'deduplicate downloads');
await downloadHandAsset(url,{...opts,inFlight:new Map()});assert.equal(calls,1,'verified persistent cache');
for(const k of entries.keys())entries.set(k,new Response(new Uint8Array([0])));
await downloadHandAsset(url,opts);assert.equal(calls,2,'replace corrupt cached asset');
await downloadHandAsset(url,{...opts,inFlight:new Map(),cacheStorage:{open:async()=>{throw Error('denied')}}});assert.equal(calls,3);
let timeoutSignal;
await assert.rejects(downloadHandAsset('/unlisted-file',{cacheStorage:null,inFlight:new Map(),timeoutMs:5,
 fetchAsset:async(_,o)=>{timeoutSignal=o.signal;return new Promise(()=>{});}}),{name:'TimeoutError'});
assert.equal(timeoutSignal.aborted,true);
const requests=[];await downloadHandAsset(url,{...opts,cacheStorage:null,preferPublic:true,fetchAsset:async(u,o)=>{requests.push([u,o]);return new Response(new Uint8Array([42]));}});
assert.equal(requests[0][1].credentials,'omit');assert.match(requests[0][0],/^https:/);
console.log('PASS: verified cache, corruption eviction, cache denial, concurrent download sharing, timeout abort, public-first mobile path');
const timeouts=new Map(),intervals=new Map();let id=0;
const timers={setTimeout:(f,ms)=>{timeouts.set(++id,{f,ms});return id},clearTimeout:i=>timeouts.delete(i),setInterval:f=>{intervals.set(++id,f);return id},clearInterval:i=>intervals.delete(i)};
const flush=async()=>{for(let i=0;i<12;i++)await Promise.resolve()};
let resolve,closed=0,prepares=0;
const detector=createPointingDetector({timers,prepareModel:()=>{prepares++;return new Promise(r=>resolve=r)}});
const start=detector.start();detector.start();assert.equal(prepares,1);
detector.stop();resolve({close(){closed++}});await start;assert.equal(closed,1);assert.equal(intervals.size,0);
let attempts=0,errors=0;
const failed=createPointingDetector({timers,prepareModel:async()=>{attempts++;throw Error('network')},onError:()=>errors++});
await failed.start();assert.equal(timeouts.size,1);
for(const expected of [1000,3000]){const [k,t]=timeouts.entries().next().value;assert.equal(t.ms,expected);timeouts.delete(k);t.f();await flush()}
assert.equal(attempts,3);assert.equal(errors,1);assert.equal(timeouts.size,0);
failed.restart();await flush();assert.equal(timeouts.size,1);failed.stop();assert.equal(timeouts.size,0);
let input,handArgs;
const video={videoWidth:1920,videoHeight:1080,readyState:3,currentTime:1};
const canvas={getContext:()=>({drawImage(){}})};
const active=createPointingDetector({video,timers,doc:{hidden:false,createElement:()=>canvas},clock:()=>100,
 prepareModel:async()=>({close(){closed++},detectForVideo(v){input=v;return {landmarks:[[{x:.3,y:.4}]]}}}),onHand:(...args)=>handArgs=args});
await active.start();intervals.values().next().value();assert.equal(input,canvas);assert.equal(canvas.width,640);assert.equal(canvas.height,360);assert.deepEqual(handArgs.slice(2),[1920,1080]);
active.stop();assert.equal(intervals.size,0);assert.equal(canvas.width,0);
console.log('PASS: idempotent start, stale initialization cleanup, bounded recovery, cancel on stop, manual retry, 640px inference with original coordinates');
