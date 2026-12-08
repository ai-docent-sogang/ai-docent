// FE2: exercise real app event handlers with mocked devices/server, no Gemini calls.
// Run: node tests/test_app_mic_toggle.mjs
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const source = fs.readFileSync(new URL('../static/app.js', import.meta.url), 'utf8').replace(/^import .*;.*$/gm, '');
function harness(liveAvailable = false, endResponse = null) {
  const alerts=[];
  const elements = new Map();
  function element(id) {
    if (elements.has(id)) return elements.get(id);
    const classes = new Set();
    const el = { id, value: id === 'region-select' ? 'europe' : id === 'visit-purpose-select' ? 'facilitator' : '20-29', selectedIndex: 0,
      options: [{text:'Europe'}], children: [], attrs: {}, listeners: {}, disabled:false,
      classList: {add(...xs){xs.forEach(x=>classes.add(x));},remove(...xs){xs.forEach(x=>classes.delete(x));},toggle(x,v){v?classes.add(x):classes.delete(x);},contains(x){return classes.has(x);}},
      addEventListener(type,fn){(this.listeners[type]??=[]).push(fn);},
      async fire(type){for(const fn of this.listeners[type]??[])await fn({preventDefault(){}});},
      setAttribute(k,v){this.attrs[k]=v;},removeAttribute(k){delete this.attrs[k];},
      querySelector(q){return element(id+q);}, appendChild(c){this.children.push(c);}, append(...children){this.children.push(...children);},
      replaceChildren(){this.children=[];},focus(){},
    };
    elements.set(id,el);return el;
  }
  const track={enabled:true,stop(){this.stopped=true;}};
  const stream={getAudioTracks:()=>[track],getTracks:()=>[track]};
  let sent=0, ttsCalls=0, recorder, handlers, openedProfile, savedVisit;
  class Recorder {
    constructor(){recorder=this;this.state='inactive';this.mimeType='audio/webm';}
    start(){this.state='recording';}
    stop(){this.state='inactive';this.ondataavailable?.({data:new Blob(['audio'])});this.done=this.onstop?.();}
  }
  const conversation={sendText:()=>false,muted:false,stops:0,stopSpeaking(){this.stops++;},prime(){},closed:false,close(){this.closed=true;},
    async open({profile}){openedProfile=profile;if(!liveAvailable)throw new Error('offline');handlers.onStatus({state:'listening',status:'Listening',label:'Listening'});},
    toggleMuted(){this.muted=!this.muted;handlers.onStatus({state:this.muted?'muted':'listening',status:'changed',label:'changed'});},
  };
  const context={console:{warn(){}},Blob,Map,Set,performance,
    document:{getElementById:element,querySelector:element,createElement:element,addEventListener(){}},
    window:{scrollTo(){},MediaRecorder:Recorder},MediaRecorder:Recorder,MediaStream:class {},
    API_BASE:"", createArtworkImages:()=>({setEnabled(){},setCandidates(){},show(){},clear(){}}),
    navigator:{mediaDevices:{getUserMedia:async()=>stream}},
    startSession:async()=>({session_id:'session',reply:'hello'}),
    postTurn:async()=>{sent++;return {reply:'reply',artwork_id:'unknown'};},
    initAudio:async()=>{},speak(){ttsCalls++;},stopSpeaking(){},toWav16k:async()=>new Blob([new Uint8Array(9000)]),
    createLiveConversation:({handlers:h})=>{handlers=h;return conversation;},
    createVisitStore:()=>({load:()=>null,save(visit){savedVisit=visit;},clear(){}}),createWakeLock:()=>({request(){},release(){}}),
    FRAME_MAX_WIDTH:1100,fetch:async()=>{
      if(endResponse instanceof Error)throw endResponse;
      return endResponse || {ok:true};
    },alert(m){alerts.push(m);},
  };
  vm.runInNewContext(source,context);
  return {element,track,conversation,alerts,get recorder(){return recorder;},get sent(){return sent;},get ttsCalls(){return ttsCalls;},get openedProfile(){return openedProfile;},get savedVisit(){return savedVisit;},handlers:()=>handlers};
}
for (const purpose of ['facilitator', 'experience_seeker', 'professional_hobbyist']) {
  const visit = harness(true);
  visit.element('visit-purpose-select').value = purpose;
  await visit.element('onboarding-form').fire('submit');
  assert.deepEqual(JSON.parse(JSON.stringify(visit.openedProfile)), {
    country: 'europe', age_group: '20-29', visit_purpose: purpose, language: 'ko', text_consent: false,
  });
  assert.equal(visit.savedVisit.profile.visit_purpose, purpose, 'resume retains the selected purpose');
}
console.log('PASS: all three visit purposes reach Live and are retained for resume');
const h=harness();
await h.element('onboarding-form').fire('submit');
assert.equal(h.track.enabled,false,'fallback starts muted');
assert.equal(h.element('talk').attrs['aria-pressed'],'true');
await h.element('talk').fire('click');
assert.equal(h.recorder.state,'recording');assert.equal(h.track.enabled,true);
await h.element('talk').fire('pointerup');
assert.equal(h.recorder.state,'recording','lifting finger must not send');
await h.element('talk').fire('click');
assert.equal(h.track.enabled,false,'mute stops real input');
assert.equal(h.element('talk').disabled,true,'rapid click blocked during decoding');
await h.element('talk').fire('click');
await h.recorder.done;
assert.equal(h.sent,1);assert.equal(h.element('talk').disabled,false);
await h.element('talk').fire('click');
await h.element('end-visit').fire('click');
assert.equal(h.sent,1,'ending a visit must discard unfinished audio');assert.equal(h.track.stopped,true);
const l=harness(true);
await l.element('onboarding-form').fire('submit');
assert.equal(l.element('talk').attrs['aria-pressed'],'false');
await l.element('talk').fire('click');assert.equal(l.conversation.muted,true);
assert.equal(l.element('talk').classList.contains('muted'),true);
await l.element('talk').fire('click');assert.equal(l.conversation.muted,false);
l.handlers().onStatus({state:'reconnecting',status:'Reconnecting',label:'Reconnecting'});
assert.equal(l.element('talk').disabled,true);assert.equal(l.element('talk').attrs['aria-pressed'],undefined);
l.handlers().onStatus({state:'muted',status:'Muted',label:'Muted'});
assert.equal(l.element('talk').disabled,false);assert.equal(l.element('talk').attrs['aria-pressed'],'true');
assert.equal(l.element('test-voice').hidden, true);
await l.element('test-voice').fire('click');
assert.equal(l.ttsCalls, 0, 'browser speech must stay silent in a Live visit');
l.element('text-input').value = 'Can you compare this work?';
await l.element('text-form').fire('submit');
assert.equal(l.sent, 0, 'Live reconnect must not send the question to browser TTS fallback');
assert.equal(l.element('text-input').value, 'Can you compare this work?');
l.handlers().onComparison({
  artwork_id: 'KHD_SSIREUM', artwork_title: 'Korean Traditional Wrestling',
  comparison_id: 'C_KHD_BRUEGEL', foreign_title: 'Peasant Wedding',
  foreign_artist: 'Pieter Bruegel the Elder', foreign_collection: 'Kunsthistorisches Museum Vienna',
});
await l.element('view-summary').fire('click');
const comparisonCard = l.element('summary-list').children[0];
assert.equal(comparisonCard.children[5].textContent, 'Peasant Wedding');
assert.equal(comparisonCard.children[6].textContent, 'Pieter Bruegel the Elder · Kunsthistorisches Museum Vienna');

console.log('PASS: fallback tap/mute/send, rapid taps, end discard, Live mute and reconnect UI');

await l.element('stop-response').fire('click');
assert.equal(l.conversation.stops,1,'stop button calls Live playback stop');
assert.equal(l.conversation.muted,false,'stop button leaves microphone unchanged');
assert.equal(l.element('audio-status').textContent,'Narration stopped.');
await h.element('stop-response').fire('click');
console.log('PASS: stop button wiring in Live and fallback');

for(const response of [{ok:false,status:403}, new TypeError('Failed to fetch'), {ok:true,status:200,headers:{get:()=> 'text/html'}}]) {
  const ended=harness(true,response);
  await ended.element('onboarding-form').fire('submit');
  await ended.element('end-visit').fire('click');
  assert.equal(ended.track.stopped,true);
  assert.equal(ended.conversation.closed,true);
  assert.equal(ended.element('start').disabled,false);
  assert.equal(ended.element('experience-screen').hidden,true);
  assert.equal(ended.element('welcome-screen').hidden,false);
  assert.match(ended.alerts[0],/Server cleanup is not confirmed/);
  if(response.status)assert.match(ended.alerts[0],new RegExp('HTTP '+response.status));
}
console.log('PASS: local media and Live stop even when server cleanup fails; HTTP/auth status is preserved');

l.handlers().onPointingProgress(0.5);
assert.equal(l.element('pointing-status').hidden,false);
assert.equal(l.element('pointing-status').textContent,'Pointing 0.8 / 1.5 s');
l.handlers().onPointingProgress(null);
assert.equal(l.element('pointing-status').hidden,true);
l.handlers().onPointingEngineState('error');
assert.equal(l.element('retry-pointing').hidden,false);
l.handlers().onPointingEngineState('ready');
assert.equal(l.element('retry-pointing').hidden,true);
assert.equal(l.element('pointing-status').hidden,true);
console.log('PASS: only hold time shown during pointing; idle cleared; retry only on engine failure');
