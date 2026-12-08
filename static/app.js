// AIVY mobile UI. UI integration by FE2; retain FE1's v0 session, camera, audio and /api/turn contract.
// Region/age/visit purpose selections are sent as the profile in the first /ws/live message
// (see startLive). The /api/turn fallback does not send it.
import { createArtworkImages } from "./artwork_images.js";
import { API_BASE } from "./config.js";
import { postTurn, startSession } from "./api.js";
import { initAudio, speak, stopSpeaking, toWav16k } from "./pre_live/audio.js";
import { continueSavedVisit, createLiveConversation, createVisitStore, createWakeLock, FRAME_MAX_WIDTH } from "./live/live_conversation.js"; // FE1 Live 연결 (11/18)

const $ = (id) => document.getElementById(id);
const video = $("camera");
const talkBtn = $("talk");
const artworkImages = createArtworkImages({ preview: $("artwork-image-preview"), details: $("details-image-pair"), base: API_BASE });
$("show-artwork-images").addEventListener("change", event => artworkImages.setEnabled(event.target.checked));
$("include-image-candidates").addEventListener("change", event => artworkImages.setCandidates(event.target.checked));
// 작품·비교 정보는 서버가 보내 준다(11/18, FE1). 전에는 이 파일에 손으로 베껴 뒀는데
// data/comparisons.csv가 20점으로 늘자 14개가 요약에서 사라지고 ID 하나는 죽었다.
let sessionId = null;
let stream = null;
let recorder = null;
let chunks = [];
let busy = false;
let lastReply = "";
let currentArtwork = "";
let currentComparison = "";
let returnScreen = "experience-screen";
const viewedArtworks = new Map(); // artwork_id => {title,artist,comparisons:Set}. Session memory only.
const MIN_WAV_BYTES = 8000;   // 사진 가로 크기는 live_conversation.js의 FRAME_MAX_WIDTH 하나를 쓴다

// ── FE1 Live 연결 (11/18) ─────────────────────────────────────────────────────────────
// 버튼 없는 대화(Live handsfree, static/live/live_conversation.js). START EXPLORING 뒤에 연다.
// Live가 열리면 마이크 버튼은 상태 표시·음소거 토글이 되고, 글 질문도 Live로 간다.
// 처음 연결에 실패하면 live=null로 두고 /api/turn 탭 녹음으로 전환한다. 도중 끊김·error는
// live_conversation.js가 END VISIT 전까지 스스로 다시 붙는다(버튼 방식으로 바꾸지 않는다. 글라스를 쓰면 누를 화면이 없다).
// 글라스를 쓰면 폰 화면이 꺼지므로 화면 꺼짐 막기(Wake Lock)를 시도하고, 숨김·다시 보임을 Live에 알린다.
// iOS는 오래 백그라운드에 있던 탭을 메모리 때문에 새로 불러올 수 있다(11/18 실기기 20초 잠금에서는 연결이 그대로 유지됐다). 대비해서 Live 관람의 식별자만 sessionStorage에 두고
// (대화·사진·음성은 저장하지 않는다), 새로 뜨면 "Tap to continue your visit"로 같은 관람을 잇는다.
let live = null;
const visitStore = createVisitStore();
let savedVisit = null; // 새로고침 뒤 이어 갈 관람. 버튼을 누르기 전까지만 있다.
let screenNote = false; // Wake Lock을 못 쓰면 "Keep the screen on" 안내를 한 번 보인다
const wakeLock = createWakeLock({ onUnsupported: () => { screenNote = true; } });
function showScreenNoteOnce() {
  if (screenNote !== true) return;
  screenNote = "shown";
  setStatus("Keep the screen on during your visit");
}
function setTalkLabel(label, hint) {
  talkBtn.querySelector(".talk-label").textContent = label;
  talkBtn.setAttribute("aria-label", label);
  document.querySelector(".talk-hint").textContent = hint;
}
function renderMicState(muted, hint) {
  talkBtn.classList.toggle("recording", !muted);
  talkBtn.classList.toggle("muted", muted);
  talkBtn.setAttribute("aria-pressed", String(muted));
  setTalkLabel(muted ? "Microphone off · tap to unmute" : "Microphone on · tap to mute", hint);
  talkBtn.setAttribute("aria-label", "Mute microphone");
}
function useTapToTalk() {
  live = null;
  $("test-voice").hidden = $("replay").hidden = false;
  stream?.getAudioTracks().forEach(track => { track.enabled = false; });
  renderMicState(true, "TAP TO UNMUTE · TAP AGAIN TO SEND");
}
function liveHandlers() {
  return {
    onStatus: ({ state, status, label }) => {
      setStatus(status);
      const active = state === "listening" || state === "speaking" || state === "pointing" || state === "pointing_error";
      talkBtn.disabled = !active && state !== "muted" && state !== "needs_tap";
      if (active || state === "muted") {
        renderMicState(!active, active ? "SPEAK FREELY · TAP TO MUTE" : "MICROPHONE MUTED · TAP TO UNMUTE");
      } else {
        talkBtn.classList.remove("recording", "muted");
        talkBtn.removeAttribute("aria-pressed");
        setTalkLabel(label, state === "needs_tap" ? "TAP TO RESUME AUDIO" : "PLEASE WAIT");
      }
    },
    onPointingStatus: () => {},
    onPointingProgress: value => {
      const el = $("pointing-status");
      el.hidden = value === null;
      el.textContent = value === null ? "" : `Pointing ${(value * 1.5).toFixed(1)} / 1.5 s`;
    },
    onPointingEngineState: state => {
      $("retry-pointing").hidden = state !== 'error';
      const el = $("pointing-status");
      el.hidden = state !== 'error';
      el.textContent = state === 'error' ? "Hand detection unavailable. Please retry." : "";
    },
    onPointingResult: (data) => {
      if (!data.ok) {
        artworkImages.clear();
        currentArtwork = currentComparison = "";
        $("recognized-title").textContent = "";
        $("artwork-shortcut").hidden = true;
      }
    },
    onArtwork: (data) => {
      // Live는 함수를 부를 때마다 artwork를 보낸다. 같은 작품이면 칩·요약·지금 비교를 건드리지 않는다.
      if (data.artwork_id === currentArtwork && viewedArtworks.has(data.artwork_id)) return;
      recordArtwork(data); // {artwork_id, artwork_title}
    },
    onComparison: (data) => recordArtwork(data), // {artwork_id, comparison_id}: 요약·상세의 비교에 누적
    onMicStream: (fresh) => { // 마이크 트랙이 끝나 새로 얻었다. 기존 녹음 경로도 새 트랙을 쓰게 바꿔 끼운다.
      if (!stream) return;
      stream.getAudioTracks().forEach((t) => { stream.removeTrack(t); t.stop(); });
      fresh.getAudioTracks().forEach((t) => stream.addTrack(t));
    },
    onFallback: (reason) => {
      console.warn("Live stopped, falling back to /api/turn:", reason);
      useTapToTalk();
      talkBtn.disabled = !sessionId;
      setStatus("Live voice stopped. Tap to unmute; tap again to send your question.");
    },
  };
}
const consentBox = $("question-consent");
const consentInput = $("question-consent-input");
let mayRecordQuestionText = false;

function updateQuestionConsent() {
  if (!consentBox || !consentInput) return;
  consentBox.hidden = !mayRecordQuestionText || $("age-select").value === "10-19";
  if (consentBox.hidden) consentInput.checked = false;
}

if (consentBox) {
  $("age-select").addEventListener("change", updateQuestionConsent);
  fetch("/api/visit-recording").then((result) => result.ok ? result.json() : {})
    .then((settings) => {
      mayRecordQuestionText = settings.unanswered_text === true;
      updateQuestionConsent();
    }).catch(() => {});
}

// 성공하면 true(인사는 Live가 말한다). 실패하면 false — 부른 쪽이 기존 인사·버튼 방식으로 계속한다.
async function startLive(conversation, session) {
  setStatus("Connecting to your guide…");
  const profile = {
    country: $("region-select").value,
    age_group: $("age-select").value,
    visit_purpose: $("visit-purpose-select").value,
    language: "ko",
    text_consent: Boolean(consentBox && !consentBox.hidden && consentInput.checked),
  };
  try {
    await conversation.open({ sessionId: session.session_id, profile, stream });
    live = conversation;
    $("test-voice").hidden = $("replay").hidden = true;
    visitStore.save({ session_id: session.session_id, profile }); // 새로고침 뒤 잇기용 식별자만
    talkBtn.disabled = false;
    return true;
  } catch (error) {
    console.warn("Live unavailable, using /api/turn:", error.message);
    conversation.close();
    useTapToTalk();
    return false;
  }
}
// 카메라·마이크는 보안 컨텍스트에서만 열린다(https, 또는 http://localhost). 폰에서
// http://<노트북 IP>로 열면 navigator.mediaDevices 자체가 없어서 "reading 'getUserMedia'"만
// 보이고 원인을 알 수 없다. 그래서 (1) 첫 화면에서 미리 알리고 (2) 열 때 원인을 말한다.
// index.html은 고치지 않으려고 선택자로 안내 문구를 찾는다.
const MIC_BLOCKED = "this page is not on HTTPS, so the camera and microphone are blocked. "
  + "Open the https:// address, or http://localhost on this computer.";

function micAvailable() {
  return Boolean(globalThis.navigator?.mediaDevices?.getUserMedia);
}

function cameraAndMic(constraints) {
  if (!micAvailable()) throw new Error(MIC_BLOCKED);
  return navigator.mediaDevices.getUserMedia(constraints);
}

function warnIfMicBlocked() {
  if (micAvailable()) return;
  const note = document.querySelector(".prep-note");
  if (note) {
    const label = note.querySelector("strong");
    const text = note.querySelector("span");
    if (label) label.textContent = "THIS PAGE IS NOT ON HTTPS";
    if (text) text.textContent = "Camera and microphone are blocked. Open the https:// address, "
      + "or http://localhost on this computer.";
  }
  console.warn("mic blocked:", MIC_BLOCKED);
}

warnIfMicBlocked();

// 새로고침 뒤 "Tap to continue your visit"(사용자 동작 안). /api/session을 새로 만들지 않고 저장된 관람을 잇는다.
async function continueVisit() {
  const saved = savedVisit;
  savedVisit = null;
  talkBtn.disabled = true;
  const conversation = createLiveConversation({ log: $("log"), video, handlers: liveHandlers() });
  wakeLock.request();
  initAudio().catch(() => {}); // 브라우저 TTS·녹음 변환용 소리 장치도 사용자 동작 안에서 깨운다
  try {
    const { ready } = await continueSavedVisit({
      saved, conversation, store: visitStore,
      getMedia: async () => {
        stream = await cameraAndMic({
          video: { facingMode: "environment", width: { ideal: 1280 } },
          audio: { echoCancellation: true, noiseSuppression: true },
        });
        video.srcObject = stream;
        video.addEventListener("playing", () => { $("camera-empty").hidden = true; }, { once: true });
        return stream;
      },
    });
    sessionId = ready.session_id || saved.session_id;
    live = conversation;
    $("test-voice").hidden = $("replay").hidden = true;
    talkBtn.disabled = false;
  } catch (error) {
    // 기록은 continueSavedVisit이 지웠다. 첫 화면으로 돌아가 새 관람을 시작하게 한다.
    console.warn("Could not continue the visit:", error.message);
    stream = null;
    video.srcObject = null;
    useTapToTalk();
    talkBtn.disabled = true;
    $("start").disabled = false;
    setStatus("Ready to explore.");
    showScreen("welcome-screen");
  }
}
$("retry-pointing").addEventListener("click", () => { live?.retryPointing?.(); });
talkBtn.addEventListener("click", () => {
  if (savedVisit) { continueVisit(); return; }
  if (!live) { toggleRecording(); return; }
  if (live.needsTap) live.resumeAudio(); // "Tap to resume": 아이폰은 소리 장치를 깨우는 데 사용자 동작이 필요하다
  else live.toggleMuted();
});
$("stop-response").addEventListener("click", () => {
  live?.stopSpeaking();
  stopSpeaking(); // Live 이전 방식과 Test audio / Replay 음성도 중단한다.
  $("audio-status").textContent = "Narration stopped.";
});
document.addEventListener("visibilitychange", () => {
  const visible = document.visibilityState === "visible";
  if (visible && sessionId) wakeLock.request(); // 숨겨지면 브라우저가 자동으로 풀므로 다시 요청한다
  live?.setVisible(visible);
});
// 페이지가 뜰 때: 2시간 안의 Live 관람 기록이 있으면 첫 화면 대신 관람 화면과 이어 가기 버튼을 보인다.
// 대화 기록과 요약(viewedArtworks)은 브라우저 메모리라 새로고침 때 사라진다(서버 세션에는 남아 있다).
savedVisit = visitStore.load();
if (savedVisit) {
  showScreen("experience-screen");
  talkBtn.disabled = false;
  talkBtn.classList.remove("muted", "recording");
  talkBtn.removeAttribute("aria-pressed");
  setTalkLabel("Tap to continue your visit", "YOUR VISIT WAS PAUSED");
  setStatus("Your visit was paused. Tap the button below to continue.");
}
// ── FE1 Live 연결 끝 ──────────────────────────────────────────────────────────────────

function showScreen(id) {
  for (const name of ["welcome-screen", "experience-screen", "summary-screen"]) $(name).hidden = name !== id;
  $("page-tag").textContent = ({ "welcome-screen": "01 / 03", "experience-screen": "02 / 03", "summary-screen": "03 / 03" })[id];
  window.scrollTo({top:0,behavior:"instant"});
}
function setStatus(text) { $("status").textContent = text; }
function readReply(text) {
  if (live) return;
  $("audio-status").textContent = "Preparing voice…";
  speak(text, {
    onStart: () => { $("audio-status").textContent = "Speaking…"; },
    onEnd: () => { $("audio-status").textContent = "Voice finished."; },
    onError: (code) => { $("audio-status").textContent = "Audio error: " + code + ". Try Replay response."; },
  });
}
function rememberReply(text) {
  lastReply = text || "";
  $("replay").disabled = !lastReply;
  if (lastReply) readReply(lastReply);
}
function startErrorText(error, stage = "") {
  if (error?.name === "NotAllowedError" || error?.name === "SecurityError")
    return "Camera or microphone access was blocked. Allow both in your browser settings, then try again.";
  if (error?.name === "NotFoundError" || error?.name === "OverconstrainedError")
    return "No camera or microphone was found on this device.";
  if (error?.message === MIC_BLOCKED) return MIC_BLOCKED[0].toUpperCase() + MIC_BLOCKED.slice(1);
  if (error?.name === "NotReadableError")
    return "The camera or microphone is busy or unavailable. Close other camera apps and browser tabs, then try again. [CAMERA_BUSY]";
  if (error?.name === "AbortError" && stage === "camera")
    return "The camera or microphone could not finish starting. Close other camera apps and try again. [CAMERA_START_ABORTED]";
  if (error?.code === "SESSION_AUTH")
    return "Your email sign-in was not accepted for the visit request. [SESSION_AUTH HTTP " + (error.status || "unknown") + "] Reload this HTTPS page and retry.";
  if (error?.code === "SESSION_HTTP")
    return "The visit server returned an error (HTTP " + error.status + "). [SESSION_SERVER]";
  if (stage === "audio")
    return "The audio device could not start. Open this page directly in Chrome and try again. [AUDIO_START]";
  if (stage === "camera")
    return "The camera or microphone could not start. Open this page directly in Chrome and close other camera apps. [CAMERA_START: " + String(error?.name || "Error") + "]";
  if (stage === "session")
    return "The camera opened, but the visit session could not connect. Reload this HTTPS page and retry. [SESSION_CONNECT: " + String(error?.name || "Error") + "]";
  return "We could not start your visit. Check your connection and try again.";
}
function addMessage(who,text) {
  if (!text) return;
  const div = document.createElement("div");
  div.className = "msg " + who;
  div.textContent = text;
  $("log").appendChild(div);
  $("log").scrollTop = $("log").scrollHeight;
  return div;
}
function getSelectedRegion() {
  return $("region-select").options[$("region-select").selectedIndex]?.text || "North America";
}
function updateLanguageLabel() { $("language-value").textContent = "Korean"; }
$("region-select").addEventListener("change", updateLanguageLabel);
updateLanguageLabel();

function recordArtwork(data) {
  const id = data.artwork_id;
  if (!id || id === "unknown") return;
  if (!viewedArtworks.has(id)) viewedArtworks.set(id, {
    title: data.artwork_title || id, artist: data.artist || "Joseon artwork", comparisons: new Map(),
  });
  const entry = viewedArtworks.get(id);
  if (data.artwork_title) entry.title = data.artwork_title;
  if (data.artist) entry.artist = data.artist;
  // 비교는 서버가 보내 준 제목·작가·소장처를 그대로 쌓는다. 제목이 없으면 그릴 것이 없으니 세지 않는다.
  if (data.comparison_id && data.foreign_title)
    entry.comparisons.set(data.comparison_id, {
      title: data.foreign_title, artist: data.foreign_artist || "",
      collection: data.foreign_collection || "", url: data.foreign_url || "",
    });
  currentArtwork = id;
  currentComparison = data.comparison_id && entry.comparisons.has(data.comparison_id) ? data.comparison_id : "";
  $("recognized-title").textContent = entry.title;
  $("artwork-shortcut").hidden = false;
  artworkImages.show(id, data.comparison_id || "");
}
function renderSummary() {
  $("count-artworks").textContent = String(viewedArtworks.size).padStart(2,"0");
  const count = Array.from(viewedArtworks.values()).reduce((s,item)=>s+item.comparisons.size,0);
  $("count-comparisons").textContent = String(count).padStart(2,"0");
  const root = $("summary-list");
  root.replaceChildren();
  if (!viewedArtworks.size) {
    const empty = document.createElement("div");
    empty.className = "summary-empty";
    empty.textContent = "No artworks recognized yet. Explore a painting to begin your art journey.";
    root.appendChild(empty);
    return;
  }
  let i=0;
  for (const [id,item] of viewedArtworks) {
    const card=document.createElement("article");card.className="summary-card";
    const tag=document.createElement("div");tag.className="summary-label";tag.textContent=String(++i).padStart(2,"0")+"  KOREAN ARTWORK";
    const title=document.createElement("h3");title.textContent=item.title;
    const artist=document.createElement("p");artist.textContent=item.artist;
    card.append(tag,title,artist);
    if (!item.comparisons.size) {
      const line=document.createElement("div");line.className="pair-divider";
      const label=document.createElement("div");label.className="summary-label";label.textContent="NO COMPARISON USED";
      card.append(line,label);
    } else {
      for (const match of item.comparisons.values()) {
        const line=document.createElement("div");line.className="pair-divider";
        const label=document.createElement("div");label.className="summary-label";label.textContent="↳  PAIRED WITH";
        const foreign=document.createElement("h3");foreign.textContent=match.title;
        const meta=document.createElement("p");meta.textContent=[match.artist,match.collection].filter(Boolean).join(" · ");
        card.append(line,label,foreign,meta);
      }
    }
    root.appendChild(card);
  }
}
function showSummary() { renderSummary(); showScreen("summary-screen"); }
function showDetails() {
  if (!currentArtwork || !viewedArtworks.has(currentArtwork)) return;
  const art=viewedArtworks.get(currentArtwork);
  $("details-title").textContent=art.title;
  $("details-subtitle").textContent=art.artist;
  const c=art.comparisons.get(currentComparison);
  $("details-comparison").hidden=!c;
  if(c) {
    $("comparison-title").textContent=c.title;
    $("comparison-subtitle").textContent=[c.artist,c.collection].filter(Boolean).join(" · ");
    $("comparison-link").href=c.url;
    $("comparison-link").hidden=!c.url;
  }
  $("details-overlay").hidden=false;
  $("close-details").focus();
}
function closeDetails() { $("details-overlay").hidden=true; $("artwork-shortcut").focus(); }
$("artwork-shortcut").addEventListener("click",showDetails);
$("close-details").addEventListener("click",closeDetails);
$("details-done").addEventListener("click",closeDetails);
document.querySelector("[data-close-details]").addEventListener("click",closeDetails);
document.addEventListener("keydown",event=>{ if(event.key==="Escape"&&!$("details-overlay").hidden)closeDetails(); });
$("view-summary").addEventListener("click",showSummary);
$("finish").addEventListener("click",showSummary);
$("back-to-guide").addEventListener("click",()=>showScreen("experience-screen"));
$("test-voice").addEventListener("click",()=>readReply("Hello. Welcome to your AIVY museum guide."));
$("replay").addEventListener("click",()=>{ if(!busy&&lastReply)readReply(lastReply); });

$("onboarding-form").addEventListener("submit",async event=>{
  event.preventDefault();
  if(sessionId)return;
  $("start").disabled=true;
  // FE1 Live 연결 (11/18): 아이폰은 사용자 동작 안, 첫 await 전에 소리를 깨워야 한다.
  const pendingLive=createLiveConversation({log:$("log"),video,handlers:liveHandlers()});
  pendingLive.prime();
  wakeLock.request(); // 사용자 동작 안에서 화면 꺼짐 막기를 요청한다. 못 쓰면 조용히 넘어간다.
  // Live receives the onboarding profile when its connection opens.
  let startStage = "audio";
  try{
    await initAudio();
    startStage = "camera";
    stream=await cameraAndMic({
      video:{facingMode:"environment",width:{ideal:1280}},
      audio:{echoCancellation:true,noiseSuppression:true},
    });
    video.srcObject=stream;
    video.addEventListener("playing",()=>{$("camera-empty").hidden=true;},{once:true});
    startStage = "session";
    const data=await startSession();
    sessionId=data.session_id;
    showScreen("experience-screen");
    // FE1 Live 연결 (11/18): Live가 열리면 첫 인사도 Live가 말한다(speechSynthesis로 읽지 않는다).
    if(await startLive(pendingLive,data)){showScreenNoteOnce();return;}
    // Live를 못 열면 탭 녹음 방식으로 질문을 보낸다.
    addMessage("docent",data.reply);
    rememberReply(data.reply);
    talkBtn.disabled=false;
    setStatus("Point the camera at an artwork. Tap to unmute; tap again to send.");
    showScreenNoteOnce(); // FE1 Live 연결 (11/18)
  }catch(error){
    pendingLive.close(); // FE1 Live 연결 (11/18)
    if(stream){stream.getTracks().forEach(track=>track.stop());stream=null;}
    $("start").disabled=false;
    video.srcObject=null;
    alert(startErrorText(error, startStage));
  }
});

function toggleRecording() {
  if(busy||!stream||!sessionId||talkBtn.disabled)return;
  if(recorder?.state === "recording") {
    // Lock immediately: MediaRecorder.onstop and WAV decoding are asynchronous.
    talkBtn.disabled = true;
    recorder.stop();
    stream.getAudioTracks().forEach(track => { track.enabled = false; });
    renderMicState(true, "PREPARING YOUR QUESTION…");
    return;
  }
  if(!window.MediaRecorder){setStatus("Audio recording is unsupported in this browser. Use the text field.");return;}
  stopSpeaking();
  $("replay").disabled=true;$("test-voice").disabled=true;
  chunks=[];
  try {
    stream.getAudioTracks().forEach(track => { track.enabled = true; });
    recorder=new MediaRecorder(new MediaStream(stream.getAudioTracks()));
    recorder.ondataavailable=event=>{if(event.data.size)chunks.push(event.data);};
    recorder.onstop=onRecordingStop;
    recorder.start();
    renderMicState(false, "SPEAK YOUR QUESTION · TAP TO MUTE & SEND");
    setStatus("Listening… tap to mute and send your question.");
  } catch(error) {
    useTapToTalk();
    setStatus("Recording unavailable: "+error.message);
    $("replay").disabled=!lastReply;$("test-voice").disabled=false;
  }
}
async function onRecordingStop(){
  const recordingSession = sessionId;
  const blob=new Blob(chunks,{type:recorder.mimeType});
  busy=true;
  try {
    const wav=await toWav16k(blob);
    if(sessionId !== recordingSession)return;
    if(wav.size<MIN_WAV_BYTES){setStatus("Too short. Tap to unmute and speak before tapping again.");return;}
    const frame=await captureFrame();
    busy=false;
    await sendTurn({audio:wav,frame});
  } catch(error) {
    setStatus("Could not prepare recording: "+error.message);
  } finally {
    busy=false;
    talkBtn.disabled=!sessionId;
    $("replay").disabled=!lastReply;$("test-voice").disabled=false;
    renderMicState(true, "TAP TO UNMUTE · TAP AGAIN TO SEND");
  }
}
$("text-form").addEventListener("submit",async event=>{
  event.preventDefault();
  const text=$("text-input").value.trim();
  if(!text||!sessionId||busy)return;
  if(recorder?.state === "recording"){setStatus("Tap to mute and send your voice question first.");return;}
  if (live && !live.sendText(text)) {
    setStatus("Live voice is reconnecting. Send your question again when the guide is ready.");
    return;
  }
  $("text-input").value="";
  if (!live) await sendTurn({text,frame:await captureFrame()});
});
async function sendTurn({audio,text,frame}){
  if(!sessionId||busy)return;
  busy=true;stopSpeaking();
  $("replay").disabled=true;$("test-voice").disabled=true;talkBtn.disabled=true;
  setStatus("Thinking…");
  const started=performance.now();
  const visitorBubble=addMessage("visitor",text||"(voice question)");
  try{
    const data=await postTurn({sessionId,audio,text,frame});
    if(data.transcript)visitorBubble.textContent=data.transcript;
    addMessage("docent",data.reply);
    recordArtwork(data);
    rememberReply(data.reply);
    const total=Math.round(performance.now()-started);
    const profile=data.profile||{};
    $("meta").textContent="artwork: "+(data.artwork_title||data.artwork_id||"-")+
      " · comparison: "+(data.comparison_id||"-")+
      " · server profile: "+(profile.country||"unset")+" · total "+total+" ms";
    setStatus("Ask another question or review your artwork.");
  }catch(error){
    setStatus("The guide could not answer. Check your connection and ask again.");
  }finally{
    busy=false;$("replay").disabled=!lastReply;$("test-voice").disabled=false;
    talkBtn.disabled=false;
  }
}
function captureFrame(){
  if(!video.videoWidth)return Promise.resolve(null);
  const scale=Math.min(1,FRAME_MAX_WIDTH/video.videoWidth);
  const canvas=document.createElement("canvas");
  canvas.width=Math.round(video.videoWidth*scale);
  canvas.height=Math.round(video.videoHeight*scale);
  canvas.getContext("2d").drawImage(video,0,0,canvas.width,canvas.height);
  return new Promise(resolve=>canvas.toBlob(resolve,"image/jpeg",.75)); 
}
$("end-visit").addEventListener("click",async()=>{
  if(busy)return;
  $("end-visit").disabled=true;
  stopSpeaking();
  if(live){live.close();useTapToTalk();} // FE1 Live 연결 (11/18): 마이크·사진 전송을 멈추고 WS를 닫는다
  wakeLock.release();visitStore.clear();savedVisit=null; // FE1 Live 연결 (11/18): 관람 기록도 지운다
  if(recorder?.state==="recording"){recorder.onstop=null;recorder.stop();}
  if(stream){stream.getTracks().forEach(track=>track.stop());stream=null;}
  video.srcObject=null;
  let endFailure = null;
  try{
    if(sessionId) {
      const r=await fetch("/api/session/"+encodeURIComponent(sessionId)+"/end",{
        method:"POST", credentials:"same-origin", cache:"no-store", keepalive:true,
      });
      const type=r.headers?.get?.("Content-Type") || "";
      if(!r.ok || type.toLowerCase().includes("text/html"))
        throw Object.assign(new Error("Server cleanup was not confirmed"), {status:r.status});
    }
  }catch(error){
    endFailure = error;
  }
    $("pointing-status").hidden=true;$("pointing-status").textContent="";$("retry-pointing").hidden=true;
    sessionId=null;recorder=null;chunks=[];lastReply="";currentArtwork="";currentComparison="";
    artworkImages.clear();
    viewedArtworks.clear();$("log").replaceChildren();$("recognized-title").textContent="";
    $("artwork-shortcut").hidden=true;$("camera-empty").hidden=false;
    $("replay").disabled=true;talkBtn.disabled=true;$("start").disabled=false;
    $("audio-status").textContent="";$("meta").textContent="";
    $("details-overlay").hidden=true;showScreen("welcome-screen");
  if(endFailure) {
    const reason=endFailure.status ? "HTTP "+endFailure.status : "connection failed";
    alert("Your camera, microphone and Live connection have been stopped on this device. Server cleanup is not confirmed. [END_VISIT "+reason+"] Reload this HTTPS page before starting another visit.");
  }
  $("end-visit").disabled=false;
});
