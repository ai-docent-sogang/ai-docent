import { HoldGate, pointingTip } from './gesture.mjs';

export class PointingPolicy {
  constructor({send, capture, status = () => {}, progress = () => {}}) {
    Object.assign(this, {send, capture, status, progress});
    this.gate = new HoldGate();
    this.locked = false;
    this.pending = false;
    this.resumeSent = false;
    this.absentSince = null;
    this.last = null;
  }
  update(hand, now, width, height) {
    if (this.last !== null && now - this.last > 350) {
      this.gate.anchor = this.gate.start = this.gate.last = null; this.absentSince = null;
    }
    this.last = now;
    if (hand) this.absentSince = null;
    else this.absentSince ??= now;
    const tip = pointingTip(hand, width, height);
    if (tip && !this.locked) {
      if (this.send({type: 'pointing_start'}) === false) return;
      this.locked = true;
    }
    const state = this.gate.update(tip, now, width / height);
    this.progress(tip && !this.pending && state.state !== 'captured' ? state.progress : null);
    if (tip && !this.pending && state.state !== 'captured') this.status(`Hold your pointing finger still: ${(state.progress * 1.5).toFixed(1)} / 1.5 s`);
    if (state.capture && !this.pending) {
      const jpeg = this.capture();
      if (jpeg) {
        this.pending = this.send({type: 'pointing_capture', jpeg, point: tip,
          direction: {from: {x: hand[6].x, y: hand[6].y}, to: tip}}) !== false;
        if (!this.pending) { this.gate.reset(); return; }
        this.status('Identifying the artwork you pointed at…');
      }
    }
    // Only actual consecutive no-hand detections count; a hidden tab or stalled camera does not.
    if (this.locked && !this.pending && !this.resumeSent &&
        this.absentSince !== null && now - this.absentSince >= 3000) {
      this.resumeSent = this.send({type: 'auto_resume'}) !== false;
    }
  }
  result(data) {
    this.progress(null);
    this.pending = false;
    this.status(data.message);
  }
  resumed() {
    this.progress(null);
    this.locked = this.pending = this.resumeSent = false;
    this.absentSince = null;
    this.gate.reset();
    this.status('Automatic exploration resumed.');
  }
  pause() { this.progress(null); this.last = null; this.absentSince = null; this.gate.anchor = this.gate.start = this.gate.last = null; }
}

const PUBLIC_HAND_ASSETS = {
  "vision_wasm_internal.js": {
    "url": "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.21/wasm/vision_wasm_internal.js",
    "sha256": "4a97e2520ba506c680ecd6ba6acfb146888afa0e2746d57f205352bc6ebb82eb"
  },
  "vision_wasm_internal.wasm": {
    "url": "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.21/wasm/vision_wasm_internal.wasm",
    "sha256": "f00ec4731faa23b3e714d00e88d4d10e2df5c0a427d3a2b4ae6e3526fdd14ef7"
  },
  "vision_wasm_nosimd_internal.js": {
    "url": "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.21/wasm/vision_wasm_nosimd_internal.js",
    "sha256": "927def7b465c51b86e4b3060f93646aca4e27121f4b8fc0483786e407ea9cf1f"
  },
  "vision_wasm_nosimd_internal.wasm": {
    "url": "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.21/wasm/vision_wasm_nosimd_internal.wasm",
    "sha256": "3821ea9b1f7fb8c549ef2a064ef5c85750bf375c545a49fd6eea0df44a95f1f4"
  },
  "hand_landmarker.task": {
    "url": "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task",
    "sha256": "fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1"
  },
  "vision_bundle.mjs": {
    "url": "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.21/vision_bundle.mjs",
    "sha256": "40f4123dfcd75cfa58add046919cc6f52fde66f009ff582997c09ba54c6ba27c"
  }
};

const ASSET_CACHE = 'aivy-hand-assets-0.10.21-v1';
const downloads = new Map();
let visionModulePromise = null;

export async function verifyHandAsset(bytes, expected) {
  const hash = await crypto.subtle.digest('SHA-256', bytes);
  return Array.from(new Uint8Array(hash), b => b.toString(16).padStart(2, '0')).join('') === expected;
}

// Only version-pinned public SDK/model bytes enter this cache, never camera frames or credentials.
export async function downloadHandAsset(url, {
  fetchAsset = (...args) => fetch(...args), verifyBytes = verifyHandAsset,
  cacheStorage = globalThis.caches, inFlight = downloads, timers = globalThis, timeoutMs = 20000,
  preferPublic = Boolean(globalThis.location && !['localhost', '127.0.0.1', '[::1]'].includes(globalThis.location.hostname)),
  onFallback = () => {},
} = {}) {
  const name = String(url).split('?')[0].split('/').pop();
  const pin = PUBLIC_HAND_ASSETS[name];
  const key = pin ? pin.url + '?aivy-sha256=' + pin.sha256 : String(url);
  if (inFlight.has(key)) return inFlight.get(key);
  const job = (async () => {
    let cache = null;
    if (pin && cacheStorage) {
      try {
        cache = await cacheStorage.open(ASSET_CACHE);
        const saved = await cache.match(key);
        if (saved) {
          const bytes = new Uint8Array(await saved.arrayBuffer());
          if (await verifyBytes(bytes, pin.sha256)) return bytes;
          await cache.delete(key);
        }
      } catch { cache = null; } // Storage denial must not disable hand detection.
    }
    const read = async (target, options) => {
      const abort = new AbortController();
      let timeout;
      const deadline = new Promise((_, reject) => {
        timeout = timers.setTimeout(() => {
          abort.abort();
          reject(Object.assign(new Error('Hand asset download timed out.'), {name: 'TimeoutError'}));
        }, timeoutMs);
      });
      try {
        return await Promise.race([(async () => {
          const response = await fetchAsset(target, {...options, signal: abort.signal});
          if (!response.ok || (response.headers.get('Content-Type') || '').toLowerCase().includes('text/html'))
            throw new Error('The hand asset request was blocked or redirected.');
          const bytes = new Uint8Array(await response.arrayBuffer());
          if (pin && !(await verifyBytes(bytes, pin.sha256))) throw new Error('Hand asset integrity check failed.');
          return bytes;
        })(), deadline]);
      } finally { timers.clearTimeout(timeout); }
    };
    const local = {url, options: {credentials: 'same-origin', cache: 'no-cache'}};
    const publicSource = pin && {url: pin.url, options: {credentials: 'omit', mode: 'cors', cache: 'force-cache'}};
    const sources = publicSource ? (preferPublic ? [publicSource, local] : [local, publicSource]) : [local];
    let lastError;
    for (let i = 0; i < sources.length; i++) {
      if (i) onFallback();
      try {
        const bytes = await read(sources[i].url, sources[i].options);
        if (pin && cache) {
          try { await cache.put(key, new Response(bytes, {headers: {'Content-Type': 'application/octet-stream'}})); }
          catch { /* Cache quota does not affect the current verified download. */ }
        }
        return bytes;
      } catch (error) { lastError = error; }
    }
    throw lastError;
  })();
  inFlight.set(key, job);
  try { return await job; }
  finally { if (inFlight.get(key) === job) inFlight.delete(key); }
}

export async function loadHandVision({fetchAsset, verifyBytes, importModule, assetOptions = {}} = {}) {
  const load = async () => {
    const bytes = await downloadHandAsset('/static/pointing/assets/vision_bundle.mjs', {...assetOptions, fetchAsset, verifyBytes});
    const url = URL.createObjectURL(new Blob([bytes], {type: 'text/javascript'}));
    try { return await (importModule || (value => import(value)))(url); }
    finally { URL.revokeObjectURL(url); }
  };
  // Share the real SDK only. Injected test loaders remain independent.
  if (fetchAsset || verifyBytes || importModule) return load();
  visionModulePromise ??= load().catch(error => {visionModulePromise = null; throw error;});
  return visionModulePromise;
}

// MediaPipe uses a process-global ModuleFactory while initializing; do not initialize two engines concurrently.
let engineQueue = Promise.resolve();
export function prepareHandModel(options = {}) {
  const job = engineQueue.then(() => prepareHandModelOnce(options));
  engineQueue = job.catch(() => {});
  return job;
}

async function prepareHandModelOnce({loadVision = () => loadHandVision(),
    fetchAsset = (...args) => fetch(...args), verifyBytes = verifyHandAsset, assetOptions = {},
    preferCPU = false, onState, onPhase = () => {}} = {}) {
  const urls = [];
  const download = async (url, label) => {
    onPhase(label + '-download');
    return await downloadHandAsset(url, {...assetOptions, fetchAsset, verifyBytes,
      onFallback: () => onPhase(label + '-alternate-download')});
  };
  try {
    onPhase('module');
    const {FilesetResolver, HandLandmarker} = await loadVision();
    onPhase('wasm');
    const original = await FilesetResolver.forVisionTasks('/static/pointing/assets/wasm');
    const binary = await download(original.wasmBinaryPath, 'wasm');
    if (binary.length < 8 || binary[0] !== 0 || binary[1] !== 97 || binary[2] !== 115 || binary[3] !== 109)
      throw new Error('The WASM response was not a valid WebAssembly file.');
    const loader = await download(original.wasmLoaderPath, 'loader');
    if (!loader.length || /^\s*</.test(new TextDecoder().decode(loader.subarray(0, 100))))
      throw new Error('The hand engine script was not a JavaScript file.');
    const blobUrl = (bytes, type) => {
      const url = URL.createObjectURL(new Blob([bytes], {type})); urls.push(url); return url;
    };
    const files = {...original, wasmBinaryPath: blobUrl(binary, 'application/wasm'),
      wasmLoaderPath: blobUrl(loader, 'text/javascript')};
    const modelBuffer = await download('/static/pointing/assets/hand_landmarker.task', 'model');
    if (!modelBuffer.length) throw new Error('The hand model download was empty.');
    onState?.('initializing');
    const order = preferCPU ? ['CPU', 'GPU'] : ['GPU', 'CPU'];
    let failure;
    for (const delegate of order) {
      onPhase(delegate.toLowerCase());
      try {
        return await HandLandmarker.createFromOptions(files, {
          baseOptions: {modelAssetBuffer: modelBuffer, delegate}, runningMode: 'VIDEO', numHands: 1,
          minHandDetectionConfidence: .6, minHandPresenceConfidence: .6, minTrackingConfidence: .6,
        });
      } catch (error) { failure = error; }
    }
    if (failure?.message) throw failure;
    throw new Error('The browser could not initialize the hand engine on CPU or GPU.');
  } finally { urls.forEach(url => URL.revokeObjectURL(url)); }
}

export function createPointingDetector({video, onHand, onError, onState,
    prepareModel = prepareHandModel, timers = globalThis, clock = () => performance.now(),
    doc = globalThis.document, maxRecoveries = 2, inputWidth = 640} = {}) {
  let model = null, timer = null, retry = null, initializing = null, generation = 0;
  let wanted = false, recoveries = 0, phase = 'module', state = 'stopped', lastVideo = -1, analysis = null;
  const current = token => wanted && generation === token;
  const emit = (value, info = {}) => {state = value; onState?.(value, info);};
  const clearTick = () => {if (timer !== null) timers.clearInterval(timer); timer = null;};
  const closeModel = () => {const old = model; model = null; try {old?.close();} catch {}};
  function recover(error, failedPhase, token) {
    if (!current(token)) return;
    clearTick(); closeModel();
    if (recoveries < maxRecoveries) {
      const attempt = ++recoveries;
      emit('recovering', {attempt, maxRecoveries});
      retry = timers.setTimeout(() => {retry = null; if (current(token)) launch(token);}, attempt === 1 ? 1000 : 3000);
    } else {
      emit('error');
      onError?.(error, failedPhase);
    }
  }
  function launch(token) {
    const previous = initializing;
    const job = (async () => {
      if (previous) await previous.catch(() => {});
      if (!current(token)) return;
      emit('loading');
      try {
        const candidate = await prepareModel({
          preferCPU: /Android/i.test(globalThis.navigator?.userAgent || ''),
          onState: value => {if (current(token)) emit(value);},
          onPhase: value => {if (current(token)) phase = value;},
        });
        if (!current(token)) {candidate.close(); return;}
        model = candidate; lastVideo = -1;
        emit('ready');
        timer = timers.setInterval(() => {
          if (!current(token) || doc?.hidden || !video?.videoWidth || video.readyState < 2 || video.currentTime === lastVideo) return;
          lastVideo = video.currentTime;
          let hand;
          try {
            let input = video;
            if (video.videoWidth > inputWidth && doc?.createElement) {
              analysis ??= doc.createElement('canvas');
              const height = Math.round(video.videoHeight * inputWidth / video.videoWidth);
              if (analysis.width !== inputWidth || analysis.height !== height) {analysis.width = inputWidth; analysis.height = height;}
              analysis.getContext('2d').drawImage(video, 0, 0, inputWidth, height);
              input = analysis;
            }
            const now = clock();
            hand = model.detectForVideo(input, now).landmarks[0];
            // Coordinates are normalized: image downscaling does not change their original-frame meaning.
            onHand?.(hand, now, video.videoWidth, video.videoHeight);
          } catch (error) {recover(error, 'detect', token);}
        }, 100);
      } catch (error) {recover(error, phase, token);}
    })();
    initializing = job;
    job.then(() => {if (initializing === job) initializing = null;}, () => {if (initializing === job) initializing = null;});
    return job;
  }
  const api = {
    start() {
      if (wanted) return initializing || Promise.resolve();
      wanted = true; recoveries = 0;
      return launch(++generation);
    },
    stop() {
      wanted = false; generation++;
      clearTick();
      if (retry !== null) timers.clearTimeout(retry);
      retry = null; closeModel();
      if (analysis) {analysis.width = analysis.height = 0; analysis = null;}
      emit('stopped');
    },
    restart() {api.stop(); return api.start();},
    get state() {return state;},
  };
  return api;
}
