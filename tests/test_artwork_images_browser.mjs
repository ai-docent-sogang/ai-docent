// Actual app + HTTP images, with fake camera and Live events (no Gemini/API key).
// Start the app on 127.0.0.1:8766 first. Requires Playwright + Chromium.
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
const {chromium} = require('playwright');
const browser = await chromium.launch({headless:true, executablePath:process.env.AIVY_CHROMIUM_EXECUTABLE || undefined,
  args:['--no-sandbox','--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream','--disable-dev-shm-usage']});
try {
  const page = await browser.newPage({viewport:{width:390,height:844},permissions:['camera','microphone']});
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.addInitScript(()=>{
    class FakeSocket {
      constructor(){window.testLiveSocket=this;this.readyState=0;setTimeout(()=>{this.readyState=1;this.onopen?.();},0);}
      send(data){if(typeof data==='string' && JSON.parse(data).mode)queueMicrotask(()=>this.emit({type:'ready',session_id:'test'}));}
      emit(data){this.onmessage?.({data:JSON.stringify(data)});}
      close(){this.readyState=3;}
    }
    window.WebSocket=FakeSocket;
  });
  await page.goto('http://127.0.0.1:8766/');
  await page.getByRole('button',{name:/START EXPLORING/}).click();
  await page.waitForFunction(()=>window.testLiveSocket?.readyState===1);
  await page.waitForFunction(()=>document.querySelector('#talk').disabled===false);
  async function event(data){await page.evaluate(data=>window.testLiveSocket.emit(data),data);}
  await event({type:'artwork',artwork_id:'JS_INWANG',artwork_title:'Inwang jesaekdo',artist:'Jeong Seon'});
  await event({type:'comparison',artwork_id:'JS_INWANG',comparison_id:'C_INWANG_CEZANNE',foreign_title:'Mont Sainte-Victoire',foreign_artist:'Paul Cézanne'});
  await page.waitForFunction(()=>{const imgs=[...document.querySelectorAll('#artwork-image-preview img')];return imgs.length===2 && imgs.every(i=>i.complete && i.naturalWidth>0);});
  if (process.env.AIVY_TEST_SCREENSHOT) await page.screenshot({path:process.env.AIVY_TEST_SCREENSHOT,fullPage:true});
  await page.locator('#artwork-shortcut').click();
  assert.equal(await page.locator('#details-image-pair img').count(),2);
  assert.match(await page.locator('#details-image-pair').innerText(),/CC0/);
  await page.getByRole('button',{name:'Close details',exact:true}).click();
  await event({type:'artwork',artwork_id:'KHD_SSIREUM',artwork_title:'Ssireum'});
  await event({type:'comparison',artwork_id:'KHD_SSIREUM',comparison_id:'C_KHD_BRUEGEL',foreign_title:'Peasant Wedding'});
  await page.waitForFunction(()=>document.querySelectorAll('#artwork-image-preview img').length===1);
  assert.match(await page.locator('#artwork-image-preview').innerText(),/Alternative image/);
  await page.getByText('Image settings',{exact:true}).click();
  await page.getByLabel('Include alternative image candidates',{exact:true}).check();
  await page.waitForFunction(()=>{const imgs=[...document.querySelectorAll('#artwork-image-preview img')];return imgs.length===2 && imgs.every(i=>i.complete && i.naturalWidth>0);});
  await page.getByLabel('Show artwork images',{exact:true}).uncheck();
  assert.equal(await page.locator('#artwork-image-preview').isVisible(),false);
  await page.getByLabel('Show artwork images',{exact:true}).check();
  assert.equal(await page.locator('#artwork-image-preview').isVisible(),true);
  await event({type:'artwork',artwork_id:'LA_DOGS',artwork_title:'Hound and Puppies'});
  await event({type:'comparison',artwork_id:'LA_DOGS',comparison_id:'C_DOGS_OUDRY',foreign_title:'La lice et ses petits'});
  await page.waitForFunction(()=>document.querySelectorAll('#artwork-image-preview img').length===1);
  assert.match(await page.locator('#artwork-image-preview').innerText(),/museum website/);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
  await page.locator('#stop-response').click();
  assert.equal(await page.locator('#audio-status').innerText(),'Narration stopped.');
  await page.locator('#view-summary').click();
  await page.locator('#end-visit').click();
  await page.waitForFunction(()=>document.querySelector('#welcome-screen').hidden===false);
  assert.equal(await page.locator('#artwork-image-preview').isVisible(),false);
  assert.deepEqual(errors,[]);
  console.log('PASS: mobile actual app, Live events, local photos, paired detail, candidates, toggles, fallback, stop and end visit');
} finally { await browser.close(); }
