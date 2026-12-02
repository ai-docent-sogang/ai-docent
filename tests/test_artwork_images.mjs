import assert from 'node:assert/strict';
import {createArtworkImages} from '../static/artwork_images.js';
class El {
  constructor(tag){this.tag=tag;this.children=[];this.hidden=false;this.listeners={};}
  appendChild(el){this.children.push(el);}
  replaceChildren(){this.children=[];}
  addEventListener(name,fn){this.listeners[name]=fn;}
  all(tag){return this.children.flatMap(c=>[...(c.tag===tag?[c]:[]),...(c.all?.(tag)||[])]);}
}
const doc={createElement:t=>new El(t),createTextNode:t=>({textContent:t})};
const row={title:'<safe title>',image_url:'/api/artwork-images/files/domestic/A',object_page_url:'https://museum.example/art',image_license:'CC0',license_url:'https://creativecommons.org/publicdomain/zero/1.0/',credit:'Museum'};
const data={artworks:{A:row,B:{...row,title:'B'}},comparisons:{C:{...row,artwork_id:'A'},NONE:{...row,image_url:'',artwork_id:'A',status:'link_only'},WRONG:{...row,artwork_id:'B'}}};
const preview=new El('section'),details=new El('section');
const pending=[];
const images=createArtworkImages({preview,details,doc,fetchImpl:url=>new Promise(resolve=>pending.push({url,resolve}))});
const first=images.show('A','C');
const second=images.show('B');
pending[1].resolve({ok:true,json:async()=>data});await second;
pending[0].resolve({ok:true,json:async()=>data});await first;
assert.equal(preview.all('figcaption')[0].textContent,'KOREAN ARTWORK · B','late data must not restore old artwork');
images.show('A','C');assert.equal(preview.all('img').length,2);assert.equal(details.all('img').length,2);
const image=preview.all('img')[1];image.listeners.error();assert.equal(image.hidden,true);
images.show('A','NONE');assert.equal(preview.all('img').length,1);assert.ok(preview.all('a').some(a=>a.href==='https://museum.example/art'));
images.show('A','WRONG');assert.equal(preview.all('img').length,1,'wrong artwork comparison must not render');
images.setEnabled(false);assert.equal(preview.hidden,true);assert.equal(details.hidden,true);
images.setEnabled(true);assert.equal(preview.hidden,false);
const candidates=images.setCandidates(true);assert.ok(pending.at(-1).url.endsWith('include_candidates=true'));
images.clear();pending.at(-1).resolve({ok:true,json:async()=>data});await candidates;
assert.equal(preview.hidden,true,'late fetch must not revive ended visit');
const failed=createArtworkImages({preview,details,doc,fetchImpl:async()=>({ok:true,json:async()=>({})})});
await failed.show('A','C');assert.equal(preview.all('img').length,0);
assert.match(preview.children[0].textContent,/conversation can continue/);
console.log('PASS: comparison rendering, error fallback, mismatched IDs, races, settings, visit cleanup');
