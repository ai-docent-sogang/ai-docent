// live_conversation.js(버튼 없는 Live 대화)를 서버·브라우저 없이 확인한다.
//
// 담당: FE1
// 실행: node tests/live/test_live_conversation.mjs
// 확인하는 것: 첫 메시지 형식(mode·session_id·profile), ready 뒤에만 마이크 PCM 전송·음소거(무음 600ms),
//              heard/said 조각 이어 붙이기와 turn_complete에서 끊기, interrupted에서 재생 즉시 멈춤,
//              artwork/comparison 전달, 3초 주기 사진 전송, 글 질문, ready 뒤 끊김·error에서 자동 재연결
//              (resume:true, 1·2·4·8·15초 뒤 15초 간격, 기한 없이·대체 없이), ready 전 실패·시간 초과에서 open() 거절,
//              숨김·다시 보임에서 전송 정지·재개·소리 장치 resume·마이크 다시 얻기, 화면 꺼짐 막기(Wake Lock),
//              close()가 마이크·사진·재생·소켓을 모두 멈추는지, 5초 ping, 새로고침 뒤 관람 잇기(sessionStorage 기록·
//              2시간 제한·resume:true 첫 메시지·/api/session 없음·실패 시 기록 삭제).
import assert from "node:assert";

const { createLiveConversation, createWakeLock, createVisitStore, continueSavedVisit, FRAME_INTERVAL_MS, PING_INTERVAL_MS } = await import(
  new URL("../../static/live/live_conversation.js", import.meta.url)
);

// ── 가짜들 ──────────────────────────────────────────────────────────────────────
class FakeSocket {
  static last = null;
  constructor(url) {
    this.url = url; this.readyState = 0; this.sent = []; this.closedWith = null;
    FakeSocket.last = this;
  }
  send(data) { this.sent.push(data); }
  close(code) { this.closedWith = code ?? 1005; this.readyState = 3; }
  // 시험이 부르는 것
  serverOpen() { this.readyState = 1; this.onopen?.(); }
  serverSend(obj) { this.onmessage?.({ data: typeof obj === "string" || obj instanceof ArrayBuffer ? obj : JSON.stringify(obj) }); }
  serverClose(code = 1011) { this.readyState = 3; this.onclose?.({ code }); }
  json() { return this.sent.filter((d) => typeof d === "string").map((d) => JSON.parse(d)); }
  binary() { return this.sent.filter((d) => d instanceof ArrayBuffer); }
}

function fakePlayer() {
  return {
    started: 0, pushed: [], stops: 0, ctxState: "running",
    async start() { this.started += 1; return { sampleRate: 48000, state: this.ctxState }; },
    push(buf) { this.pushed.push(buf); },
    stop() { this.stops += 1; this.pushed = []; },
  };
}

function fakeMic() {
  return {
    primed: 0, stopped: 0, onChunk: null, fail: false, running: true, ended: false, restarted: [],
    prime() { this.primed += 1; },
    async resume() { return this.running; },
    trackEnded() { return this.ended; },
    restart(stream) { this.restarted.push(stream); this.ended = false; },
    async start(stream, onChunk) { if (this.fail) throw new Error("AudioWorklet unavailable"); this.onChunk = onChunk; },
    stop() { this.stopped += 1; },
    speak() { this.onChunk?.(new Int16Array(1600)); }, // 100ms 조각 하나
  };
}

// 직접 돌리는 타이머. tick(ms)만큼 시간을 보낸다.
function fakeTimers() {
  let now = 0, id = 0;
  const jobs = new Map();
  return {
    setInterval(fn, ms) { jobs.set(++id, { fn, ms, at: now + ms, every: true }); return id; },
    setTimeout(fn, ms) { jobs.set(++id, { fn, ms, at: now + ms, every: false }); return id; },
    clearInterval(i) { jobs.delete(i); },
    clearTimeout(i) { jobs.delete(i); },
    tick(ms) {
      const end = now + ms;
      for (;;) {
        let next = null;
        for (const [k, j] of jobs) if (j.at <= end && (!next || j.at < next[1].at)) next = [k, j];
        if (!next) break;
        const [k, j] = next;
        now = j.at;
        if (j.every) j.at += j.ms; else jobs.delete(k);
        j.fn();
      }
      now = end;
    },
    get active() { return jobs.size; },
    get now() { return now; },
  };
}

// 말풍선이 붙는 #log 흉내
function fakeLog() {
  const log = { children: [], scrollTop: 0, scrollHeight: 100, appendChild(el) { this.children.push(el); return el; } };
  const doc = { createElement: (tag) => ({ tag, className: "", textContent: "" }) };
  return { log, doc, bubbles: () => log.children.map((c) => [c.className, c.textContent]) };
}

function setup(extra = {}) {
  const player = fakePlayer(), mic = fakeMic(), timers = fakeTimers(), { log, doc, bubbles } = fakeLog();
  const events = { status: [], artwork: [], comparison: [], fallback: [], ready: [], reconnected: [], turns: 0, needsTap: 0, micStreams: [] };
  let frameNo = 0;
  const conv = createLiveConversation({
    log, doc, player, mic, timers, now: () => timers.now,
    getUserMedia: async (c) => ({ fresh: true, constraints: c }),
    WebSocketImpl: FakeSocket, url: "ws://test/ws/live",
    captureFrame: () => (extra.noVideo ? null : `JPEG${++frameNo}`),
    handlers: {
      onStatus: (s) => events.status.push(s.state),
      onReady: (d) => events.ready.push(d),
      onArtwork: (d) => events.artwork.push(d),
      onComparison: (d) => events.comparison.push(d),
      onFallback: (r) => events.fallback.push(r),
      onTurnComplete: () => { events.turns += 1; },
      onReconnected: (d) => events.reconnected.push(d),
      onNeedsTap: () => { events.needsTap += 1; },
      onMicStream: (st) => events.micStreams.push(st),
    },
    ...extra.deps,
  });
  return { conv, player, mic, timers, events, bubbles };
}

const PROFILE = { country: "europe", age_group: "20-29", language: "en" };

async function openReady(t) {
  t.conv.prime();
  const opened = t.conv.open({ sessionId: "S1", profile: PROFILE, stream: {} });
  await Promise.resolve(); // mic.start를 기다린다
  const ws = FakeSocket.last;
  ws.serverOpen();
  ws.serverSend({ type: "ready", model: "m", mode: "handsfree", session_id: "S1" });
  await opened;
  return ws;
}

// ① 연결: prime, 첫 메시지, ready 전에는 마이크를 보내지 않음
{
  const t = setup();
  t.conv.prime();
  assert.equal(t.player.started, 1, "prime()이 재생 AudioContext를 깨워야 한다(사용자 동작 안)");
  assert.equal(t.mic.primed, 1, "prime()이 마이크 AudioContext를 만들어야 한다");
  const opened = t.conv.open({ sessionId: "S1", profile: PROFILE, stream: {} });
  await Promise.resolve();
  const ws = FakeSocket.last;
  assert.equal(ws.url, "ws://test/ws/live");
  assert.equal(ws.binaryType, "arraybuffer");
  ws.serverOpen();
  assert.deepEqual(ws.json()[0], { mode: "handsfree", session_id: "S1", profile: PROFILE }, "첫 메시지는 계약 형식 그대로");
  assert.ok(!("artwork_id" in ws.json()[0]), "handsfree 첫 메시지에 artwork_id는 없다");
  t.mic.speak();
  assert.equal(ws.binary().length, 0, "ready 전 마이크 소리는 보내지 않는다");
  ws.serverSend({ type: "ready", model: "m", mode: "handsfree", session_id: "S1" });
  const ready = await opened;
  assert.equal(ready.session_id, "S1");
  assert.equal(t.events.ready.length, 1);
  assert.equal(t.conv.state, "listening");
  console.log("  ① 첫 메시지 형식, ready 전 마이크 차단, ready에서 listening");
}

// ② 마이크 계속 전송, 음소거·해제
{
  const t = setup();
  const ws = await openReady(t);
  for (let i = 0; i < 5; i++) t.mic.speak(); // 말이 없을 때도 조각은 계속 온다
  assert.equal(ws.binary().length, 5, "ready 뒤에는 조각마다 바이너리로 보낸다");
  assert.equal(ws.binary()[0].byteLength, 3200, "1600샘플 × 2바이트 = 16kHz PCM16 100ms");
  t.conv.toggleMuted();
  assert.equal(t.conv.muted, true);
  assert.equal(t.conv.state, "muted");
  for (let i = 0; i < 8; i++) t.mic.speak();
  assert.equal(ws.binary().length, 5 + 6, "음소거 중에는 무음 600ms(6조각) 뒤 보내지 않는다(⑬에서 자세히)");
  t.conv.setMuted(false);
  t.mic.speak();
  assert.equal(ws.binary().length, 12, "음소거를 풀면 다시 보낸다");
  assert.equal(t.conv.state, "listening");
  console.log("  ② 마이크 PCM 계속 전송, 음소거 중 전송 멈춤·해제 후 재개");
}

// ③ heard/said 이어 붙이기, 답변 음성 재생, turn_complete
{
  const t = setup();
  const ws = await openReady(t);
  ws.serverSend({ type: "heard", text: "Who " });
  ws.serverSend({ type: "heard", text: "painted this?" });
  ws.serverSend(new Int16Array(2400).buffer);
  assert.equal(t.conv.state, "speaking", "답변 소리가 오면 speaking");
  ws.serverSend({ type: "said", text: "Kim Hong-do " });
  ws.serverSend({ type: "said", text: "painted it." });
  ws.serverSend(new Int16Array(2400).buffer);
  assert.equal(t.player.pushed.length, 2, "답변 음성 조각을 재생 줄에 넣는다");
  assert.deepEqual(t.bubbles(), [["msg visitor", "Who painted this?"], ["msg docent", "Kim Hong-do painted it."]],
    "같은 턴의 조각은 같은 말풍선에 이어 붙는다");
  ws.serverSend({ type: "turn_complete" });
  assert.equal(t.events.turns, 1);
  assert.equal(t.conv.state, "listening");
  ws.serverSend({ type: "heard", text: "And the date?" });
  ws.serverSend({ type: "said", text: "Late 18th century." });
  assert.equal(t.bubbles().length, 4, "turn_complete 뒤 조각은 새 말풍선");
  assert.deepEqual(t.bubbles()[2], ["msg visitor", "And the date?"]);
  console.log("  ③ heard/said 조각 이어 붙이기, 재생, turn_complete 뒤 새 말풍선");
}

// ④ interrupted: 재생 즉시 멈춤, 다음 말은 새 말풍선
{
  const t = setup();
  const ws = await openReady(t);
  ws.serverSend({ type: "heard", text: "Tell me" });
  ws.serverSend({ type: "said", text: "This painting shows" });
  ws.serverSend(new Int16Array(2400).buffer);
  ws.serverSend(new Int16Array(2400).buffer);
  const stopsBefore = t.player.stops;
  ws.serverSend({ type: "interrupted" });
  assert.equal(t.player.stops, stopsBefore + 1, "interrupted에서 player.stop()을 바로 부른다");
  assert.equal(t.player.pushed.length, 0, "남은 답변 소리가 버려진다");
  ws.serverSend({ type: "heard", text: "Wait, who" });
  assert.equal(t.bubbles().length, 3, "끊은 뒤의 말은 새 관람객 말풍선");
  console.log("  ④ interrupted에서 재생 즉시 멈춤, 새 말풍선");
}

// ⑤ artwork / comparison 전달
{
  const t = setup();
  const ws = await openReady(t);
  // 서버가 보여 줄 값(artist·foreign_*)을 같이 보낸다. 그대로 넘어가야 요약에서 비교가 그려진다.
  ws.serverSend({ type: "artwork", artwork_id: "KHD_SSIREUM", artwork_title: "Ssireum",
                  artist: "Kim Hong-do" });
  ws.serverSend({ type: "comparison", comparison_id: "C_KHD_BRUEGEL", artwork_id: "KHD_SSIREUM",
                  foreign_title: "Peasant Wedding", foreign_artist: "Pieter Bruegel the Elder" });
  ws.serverSend({ type: "something_new" }); // 모르는 메시지는 무시
  assert.deepEqual(t.events.artwork, [{ type: "artwork", artwork_id: "KHD_SSIREUM",
                                        artwork_title: "Ssireum", artist: "Kim Hong-do" }]);
  assert.deepEqual(t.events.comparison, [{ type: "comparison", artwork_id: "KHD_SSIREUM",
                                           comparison_id: "C_KHD_BRUEGEL",
                                           foreign_title: "Peasant Wedding",
                                           foreign_artist: "Pieter Bruegel the Elder" }]);
  console.log("  ⑤ artwork·comparison을 recordArtwork 형식으로 전달, 모르는 메시지 무시");
}

// ⑥ 사진 주기: 3초마다, ready 전에는 없음, 영상 없으면 건너뜀
{
  const t = setup();
  t.conv.prime();
  const opened = t.conv.open({ sessionId: "S1", profile: PROFILE, stream: {} });
  await Promise.resolve();
  const ws = FakeSocket.last;
  ws.serverOpen();
  t.timers.tick(5000);
  assert.equal(ws.json().filter((m) => m.type === "frame").length, 0, "ready 전에는 사진을 보내지 않는다");
  ws.serverSend({ type: "ready", model: "m" });
  await opened;
  assert.equal(FRAME_INTERVAL_MS, 3000);
  t.timers.tick(2999);
  assert.equal(ws.json().filter((m) => m.type === "frame").length, 0, "3초가 되기 전에는 보내지 않는다");
  t.timers.tick(1);
  t.timers.tick(6000);
  const frames = ws.json().filter((m) => m.type === "frame");
  assert.deepEqual(frames.map((f) => f.jpeg), ["JPEG1", "JPEG2", "JPEG3"], "3초마다 하나씩");
  assert.deepEqual(Object.keys(frames[0]).sort(), ["jpeg", "type"]);

  const noVideo = setup({ noVideo: true });
  const ws2 = await openReady(noVideo);
  noVideo.timers.tick(9000);
  assert.equal(ws2.json().filter((m) => m.type === "frame").length, 0, "영상이 없으면 보내지 않는다");
  console.log("  ⑥ 사진 3초 주기, ready 전·영상 없을 때 건너뜀");
}

// ⑦ 글 질문
{
  const t = setup();
  const ws = await openReady(t);
  ws.serverSend(new Int16Array(2400).buffer);
  assert.equal(t.conv.sendText("  What is this?  "), true);
  assert.deepEqual(ws.json().at(-1), { type: "text", text: "What is this?" });
  assert.equal(t.player.pushed.length, 0, "새 질문은 앞 답변 소리를 멈춘다");
  assert.deepEqual(t.bubbles().at(-1), ["msg visitor", "What is this?"], "글 질문은 화면이 직접 말풍선을 만든다");
  ws.serverSend({ type: "said", text: "A wrestling match." });
  assert.deepEqual(t.bubbles().at(-1), ["msg docent", "A wrestling match."]);
  assert.equal(t.conv.sendText("   "), false, "빈 글은 보내지 않는다");
  console.log("  ⑦ 글 질문 {type:text}, 말풍선, 재생 멈춤");
}

// ⑧ 재연결 표시
{
  const t = setup();
  const ws = await openReady(t);
  ws.serverSend({ type: "reconnecting" });
  assert.equal(t.conv.state, "reconnecting");
  ws.serverSend({ type: "turn_complete" }); // 서버가 옮기기 전에 턴을 닫아 준다
  assert.equal(t.conv.state, "reconnecting", "재연결 중에는 상태를 유지한다");
  ws.serverSend({ type: "reconnected", kept_conversation: true });
  assert.equal(t.conv.state, "listening");
  assert.equal(t.events.fallback.length, 0, "재연결은 대체 경로 신호가 아니다");
  console.log("  ⑧ reconnecting/reconnected 상태 표시");
}

const flush = () => new Promise((r) => setImmediate(r));

// ⑨ ready 뒤 끊김 → 대체하지 않고 자동 재연결(resume:true), 재연결 중 전송 정지
{
  const t = setup();
  const ws = await openReady(t);
  ws.serverSend(new Int16Array(2400).buffer);
  ws.serverClose(1006);
  assert.equal(t.events.fallback.length, 0, "ready 뒤 끊김은 대체하지 않는다");
  assert.equal(t.conv.state, "reconnecting");
  assert.equal(t.conv.reconnecting, true);
  assert.equal(t.player.pushed.length, 0, "끊기면 남은 소리를 멈춘다");
  t.mic.speak();
  t.timers.tick(999);
  assert.equal(FakeSocket.last, ws, "1초 전에는 다시 붙지 않는다");
  t.timers.tick(1);
  const ws2 = FakeSocket.last;
  assert.notEqual(ws2, ws, "1초 뒤 새 소켓");
  ws2.serverOpen();
  assert.deepEqual(ws2.json()[0], { mode: "handsfree", session_id: "S1", profile: PROFILE, resume: true },
    "다시 붙을 때 같은 session_id·profile에 resume:true");
  t.mic.speak();
  t.timers.tick(3000);
  assert.equal(ws2.sent.length, 1, "ready 전에는 마이크·사진을 보내지 않는다");
  ws2.serverSend({ type: "ready", model: "m", mode: "handsfree", session_id: "S1", resumed: true });
  await flush();
  assert.equal(t.events.reconnected.length, 1);
  assert.equal(t.events.reconnected[0].resumed, true);
  assert.equal(t.events.ready.length, 1, "onReady는 처음 한 번만(인사 처리 구분)");
  assert.equal(t.conv.state, "listening");
  t.mic.speak();
  t.timers.tick(3000);
  assert.equal(ws2.binary().length, 1, "재연결 뒤 마이크 재개");
  assert.equal(ws2.json().filter((m) => m.type === "frame").length, 1, "재연결 뒤 사진 재개");
  console.log("  ⑨ ready 뒤 끊김 → 1초 뒤 resume:true로 재연결, 그 사이 전송 정지, 재개");
}

// ⑩ ready 뒤 error 메시지도 재연결. 간격 1·2·4·8·15초 뒤 15초 유지, 90초가 지나도 대체하지 않음, close()로 멈춤
{
  const t = setup();
  const ws = await openReady(t);
  ws.serverSend({ type: "error", message: "Gemini failed" });
  assert.equal(t.events.fallback.length, 0, "ready 뒤 error는 대체하지 않는다");
  assert.ok(ws.closedWith !== null, "error가 온 소켓은 닫는다");
  const startedAt = t.timers.now;
  const attemptsAt = [];
  let last = ws;
  while (t.timers.now - startedAt < 300000) { // 5분 동안 매번 실패시킨다
    t.timers.tick(500);
    if (FakeSocket.last !== last) {
      last = FakeSocket.last;
      attemptsAt.push((t.timers.now - startedAt) / 1000);
      last.serverOpen();
      assert.equal(last.json()[0].resume, true);
      last.serverClose(1006); // 이번 시도도 실패
      await flush();
    }
  }
  assert.deepEqual(attemptsAt.slice(0, 9), [1, 3, 7, 15, 30, 45, 60, 75, 90], "1·2·4·8초 뒤로 15초 간격");
  const gaps = attemptsAt.slice(4).map((x, i, a) => (i ? x - a[i - 1] : 15));
  assert.ok(gaps.every((g) => g === 15), "15초 간격을 계속 유지한다");
  assert.ok(attemptsAt.at(-1) >= 285, `5분 내내 시도한다(마지막 ${attemptsAt.at(-1)}초)`);
  assert.equal(t.events.fallback.length, 0, "90초가 지나도 onFallback을 부르지 않는다");
  assert.equal(t.conv.state, "reconnecting");
  assert.equal(t.conv.sendText("hi"), false, "재연결 중 글은 기존 /api/turn으로 가도록 false");
  t.conv.close();
  assert.equal(t.mic.stopped, 1, "close()하면 마이크를 멈춘다");
  assert.equal(t.timers.active, 0, "close()하면 재연결 타이머가 남지 않는다");
  const after = FakeSocket.last;
  t.timers.tick(60000);
  assert.equal(FakeSocket.last, after, "close() 뒤에는 다시 붙지 않는다");
  console.log(`  ⑩ ready 뒤 error → 5분간 ${attemptsAt.length}번 재연결(1,3,7,15,30,45… 15초 간격), onFallback 없음, close()로 멈춤`);
}

// ⑩-2 재연결 중 시도가 ready 없이 멈추면 시도별 시간 초과로 넘어간다
{
  const t = setup();
  const ws = await openReady(t);
  ws.serverClose(1006);
  t.timers.tick(1000);
  FakeSocket.last.serverOpen(); // ready가 오지 않는다
  t.timers.tick(12000);
  await flush();
  t.timers.tick(2000);
  const third = FakeSocket.last;
  third.serverOpen();
  third.serverSend({ type: "ready", model: "m", resumed: false });
  await flush();
  assert.equal(t.conv.state, "listening");
  assert.equal(t.events.fallback.length, 0);
  assert.equal(t.events.reconnected[0].resumed, false);
  console.log("  ⑩-2 재연결 시도가 ready 없이 12초 지나면 다음 시도로, resumed:false도 전달");
}

// ⑪ ready 전 실패(처음 연결): 바로 open() 거절 → app.js가 즉시 버튼 방식으로 대체. error 메시지(지금 서버는 artwork_id가 없으면 "unknown artwork"), 끊김, 시간 초과, 마이크 실패
{
  const t = setup();
  t.conv.prime();
  const opened = t.conv.open({ sessionId: "S1", profile: PROFILE, stream: {} });
  await Promise.resolve();
  FakeSocket.last.serverOpen();
  FakeSocket.last.serverSend({ type: "error", message: "unknown artwork" });
  await assert.rejects(opened, /unknown artwork/);
  assert.equal(t.events.fallback.length, 0, "ready 전 실패는 open() 거절로만 알린다");
  assert.equal(t.mic.stopped, 1, "마이크를 멈춘다");
  assert.equal(t.timers.active, 0, "시간 초과 타이머도 지운다");

  const c = setup();
  const o2 = c.conv.open({ sessionId: "S1", profile: PROFILE, stream: {} });
  await Promise.resolve();
  FakeSocket.last.serverClose(1006);
  await assert.rejects(o2, /closed/);

  const d = setup();
  const o3 = d.conv.open({ sessionId: "S1", profile: PROFILE, stream: {} });
  await Promise.resolve();
  FakeSocket.last.serverOpen(); // 연결은 됐지만 ready가 오지 않는다
  d.timers.tick(12000);
  await assert.rejects(o3, /ready in time/);
  assert.ok(FakeSocket.last.closedWith !== null, "시간 초과면 소켓을 닫는다");

  const e = setup();
  e.mic.fail = true;
  await assert.rejects(e.conv.open({ sessionId: "S1", profile: PROFILE, stream: {} }), /AudioWorklet/);
  console.log("  ⑪ ready 전 error·끊김·12초 시간 초과·마이크 실패 → open() 거절");
}

// ⑫ close(): 모두 멈추고 대체 신호는 보내지 않음
{
  const t = setup();
  const ws = await openReady(t);
  ws.serverSend(new Int16Array(2400).buffer);
  t.conv.close();
  assert.equal(ws.closedWith, 1000, "정상 종료 코드로 닫는다");
  assert.equal(t.mic.stopped, 1);
  assert.equal(t.timers.active, 0, "사진 전송 정지");
  assert.equal(t.player.pushed.length, 0, "재생 정지");
  t.mic.speak();
  t.timers.tick(9000);
  assert.equal(ws.binary().length, 0, "닫은 뒤 마이크를 보내지 않는다");
  assert.equal(ws.json().filter((m) => m.type === "frame").length, 0, "닫은 뒤 사진을 보내지 않는다");
  ws.serverClose(1000);
  ws.serverSend({ type: "said", text: "late" });
  assert.equal(t.events.fallback.length, 0, "직접 닫은 것은 대체 신호가 아니다");
  t.conv.close(); // 두 번 불러도 괜찮다
  console.log("  ⑫ close()가 마이크·사진·재생·소켓을 멈춤, 대체 신호 없음");
}

// ⑬ 음소거: 무음 600ms(6조각)를 보낸 뒤 멈춘다
{
  const t = setup();
  const ws = await openReady(t);
  t.mic.onChunk(new Int16Array(1600).fill(1234));
  t.conv.setMuted(true);
  for (let i = 0; i < 10; i++) t.mic.onChunk(new Int16Array(1600).fill(1234));
  const bins = ws.binary();
  assert.equal(bins.length, 1 + 6, "음소거 뒤 6조각(600ms)만 더 보낸다");
  for (const b of bins.slice(1)) {
    assert.equal(b.byteLength, 3200);
    assert.ok(new Int16Array(b).every((v) => v === 0), "음소거 뒤 조각은 무음이다(마이크 소리를 보내지 않는다)");
  }
  t.conv.setMuted(false);
  t.mic.onChunk(new Int16Array(1600).fill(7));
  assert.equal(new Int16Array(ws.binary().at(-1))[0], 7, "해제하면 다시 마이크 소리");
  t.conv.setMuted(true); t.conv.setMuted(true); // 두 번 눌러도 무음은 한 번만
  for (let i = 0; i < 10; i++) t.mic.speak();
  assert.equal(ws.binary().length, 8 + 6);
  console.log("  ⑬ 음소거 시 무음 600ms 뒤 정지");
}

// ⑭ 숨김·다시 보임: 숨기면 전송만 멈추고 소켓은 둔다, 보이면 재개
{
  const t = setup();
  const ws = await openReady(t);
  await t.conv.setVisible(false);
  assert.equal(t.conv.state, "paused");
  t.mic.speak();
  t.timers.tick(6000);
  assert.equal(ws.binary().length, 0, "숨김 중 마이크 전송 정지");
  assert.equal(ws.json().filter((m) => m.type === "frame").length, 0, "숨김 중 사진 전송 정지");
  assert.equal(ws.closedWith, null, "소켓은 닫지 않는다");
  await t.conv.setVisible(true);
  assert.equal(t.conv.state, "listening");
  t.mic.speak();
  t.timers.tick(3000);
  assert.equal(ws.binary().length, 1, "다시 보이면 마이크 재개");
  assert.equal(ws.json().filter((m) => m.type === "frame").length, 1, "다시 보이면 사진 재개");
  assert.equal(t.events.needsTap, 0);
  console.log("  ⑭ hidden에서 전송 정지(소켓 유지), visible에서 재개");
}

// ⑮ 숨김 중 소켓이 죽음 → 보이면 재연결, 소리 장치가 안 깨면 Tap to resume, 마이크 트랙 다시 얻기
{
  const t = setup();
  const ws = await openReady(t);
  await t.conv.setVisible(false);
  ws.readyState = 3; // 브라우저가 멈춰 있어 onclose를 아직 못 받았다
  t.player.ctxState = "suspended";
  t.mic.running = false;
  t.mic.ended = true;
  await t.conv.setVisible(true);
  assert.equal(t.events.needsTap, 1, "resume이 안 되면 onNeedsTap");
  assert.equal(t.conv.needsTap, true);
  assert.equal(t.events.micStreams.length, 1, "마이크 트랙이 끝났으면 getUserMedia로 다시 얻는다");
  assert.equal(t.mic.restarted.length, 1);
  assert.equal(t.conv.state, "reconnecting", "소켓이 죽었으면 재연결");
  t.timers.tick(1000);
  FakeSocket.last.serverOpen();
  assert.equal(FakeSocket.last.json()[0].resume, true);
  FakeSocket.last.serverSend({ type: "ready", model: "m", resumed: true });
  await flush();
  assert.equal(t.conv.state, "needs_tap", "다시 붙어도 소리가 멈춰 있으면 Tap to resume");
  t.player.ctxState = "running";
  t.mic.running = true;
  assert.equal(await t.conv.resumeAudio(), true, "누르면 resume");
  assert.equal(t.conv.needsTap, false);
  assert.equal(t.conv.state, "listening");
  console.log("  ⑮ 숨김 중 끊김 → 보이면 재연결, resume 실패 시 Tap to resume, ended 마이크 다시 얻기");
}

// ⑮-2 오래 꺼져 있다가(재연결이 15초 간격으로 기다리는 중) 보이면 기다리지 않고 즉시 재연결, 간격은 1초부터 다시
{
  const t = setup();
  const ws = await openReady(t);
  await t.conv.setVisible(false);
  ws.serverClose(1006);
  let last = ws;
  for (let i = 0; i < 400; i++) { // 꺼진 채 200초: 시도마다 실패
    t.timers.tick(500);
    if (FakeSocket.last !== last) { last = FakeSocket.last; last.serverClose(1006); await flush(); }
  }
  assert.equal(t.events.fallback.length, 0, "오래 꺼져 있어도 대체하지 않는다");
  const before = FakeSocket.last;
  await t.conv.setVisible(true);
  assert.notEqual(FakeSocket.last, before, "보이자마자 새 소켓(다음 15초를 기다리지 않는다)");
  const now1 = FakeSocket.last;
  now1.serverClose(1006); // 이 시도도 실패하면
  await flush();
  t.timers.tick(999);
  assert.equal(FakeSocket.last, now1, "1초 전에는 다음 시도가 없다");
  t.timers.tick(1);
  assert.notEqual(FakeSocket.last, now1, "간격이 1초부터 다시 시작된다");
  FakeSocket.last.serverOpen();
  FakeSocket.last.serverSend({ type: "ready", model: "m", resumed: true });
  await flush();
  assert.equal(t.conv.state, "listening");
  assert.equal(t.conv.reconnecting, false);
  console.log("  ⑮-2 200초 꺼져 있다가 보이면 즉시 재연결, 간격 1초부터 다시, 대체 없음");
}

// ⑯ 화면 꺼짐 막기(Wake Lock): 요청, 다시 보일 때 재요청, 미지원·거절은 조용히 한 번 안내
{
  const calls = [];
  let releaseHandler = null;
  const nav = { wakeLock: { request: async (kind) => {
    calls.push(kind);
    return { addEventListener: (ev, fn) => { if (ev === "release") releaseHandler = fn; }, release: async () => {} };
  } } };
  let warned = 0;
  const lock = createWakeLock({ nav, onUnsupported: () => { warned += 1; } });
  assert.equal(await lock.request(), true);
  assert.deepEqual(calls, ["screen"], "screen 잠금을 요청한다");
  assert.equal(lock.active, true);
  releaseHandler(); // 페이지가 숨겨지면 브라우저가 푼다
  assert.equal(lock.active, false);
  assert.equal(await lock.request(), true, "다시 보일 때 재요청");
  assert.equal(calls.length, 2);
  await lock.release();
  assert.equal(lock.active, false);
  assert.equal(warned, 0);

  let notes = 0;
  const none = createWakeLock({ nav: {}, onUnsupported: () => { notes += 1; } });
  assert.equal(await none.request(), false, "미지원이면 false, 예외 없음");
  assert.equal(await none.request(), false);
  assert.equal(notes, 1, "안내는 한 번만");

  let notes2 = 0;
  const denied = createWakeLock({
    nav: { wakeLock: { request: async () => { throw new DOMException("not allowed", "NotAllowedError"); } } },
    onUnsupported: () => { notes2 += 1; },
  });
  assert.equal(await denied.request(), false, "거절(iOS 18.3 이하 부분 지원 등)도 예외로 처리");
  assert.equal(notes2, 1);
  console.log("  ⑯ Wake Lock 요청·재요청·미지원·거절");
}

// ⑰ ping: ready 뒤 5초마다, 숨김 중에도, 닫히면 멈춤
{
  const t = setup();
  t.conv.prime();
  const opened = t.conv.open({ sessionId: "S1", profile: PROFILE, stream: {} });
  await Promise.resolve();
  const ws = FakeSocket.last;
  ws.serverOpen();
  t.timers.tick(10000);
  const pings = () => ws.json().filter((m) => m.type === "ping").length;
  assert.equal(pings(), 0, "ready 전에는 ping 없음");
  ws.serverSend({ type: "ready", model: "m" });
  await opened;
  assert.equal(PING_INTERVAL_MS, 5000);
  t.timers.tick(4999);
  assert.equal(pings(), 0);
  t.timers.tick(1);
  assert.equal(pings(), 1, "5초에 한 번");
  assert.deepEqual(ws.json().filter((m) => m.type === "ping")[0], { type: "ping" });
  await t.conv.setVisible(false);
  t.timers.tick(10000);
  assert.equal(pings(), 3, "숨김 중에도 보낸다(서버 30초 무응답 종료를 막는다)");
  ws.serverClose(1006); // 숨김 중 서버가 닫음 → 재연결 중
  t.timers.tick(500);
  assert.equal(pings(), 3, "소켓이 닫히면 보내지 않는다");
  t.conv.close();
  assert.equal(t.timers.active, 0, "close()하면 ping 타이머도 멈춘다");
  console.log("  ⑰ ping 5초 주기, ready 전 없음, 숨김 중에도 전송, 닫히면·close()로 멈춤");
}

// ⑱ 관람 기록(sessionStorage): 식별자만 저장, 지우기, 2시간 넘으면 무시, 깨진 기록·저장소 없음
{
  const mem = new Map();
  const storage = { getItem: (k) => (mem.has(k) ? mem.get(k) : null), setItem: (k, v) => mem.set(k, String(v)), removeItem: (k) => mem.delete(k) };
  let clock = 1_000_000;
  const store = createVisitStore({ storage, now: () => clock });
  assert.equal(store.load(), null, "기록이 없으면 null");
  store.save({ session_id: "S9", profile: PROFILE });
  const raw = JSON.parse([...mem.values()][0]);
  assert.deepEqual(Object.keys(raw).sort(), ["profile", "session_id", "started_at"], "식별자만 저장한다(대화·사진·음성 없음)");
  assert.deepEqual(store.load(), { session_id: "S9", profile: PROFILE, started_at: 1_000_000 });
  clock += 2 * 60 * 60 * 1000;
  assert.equal(store.load()?.session_id, "S9", "딱 2시간까지는 이어 간다");
  clock += 1;
  assert.equal(store.load(), null, "2시간이 넘으면 무시한다");
  assert.equal(mem.size, 0, "오래된 기록은 지운다");
  store.save({ session_id: "S10", profile: PROFILE });
  store.clear(); // END VISIT
  assert.equal(store.load(), null, "END VISIT에서 지운다");
  mem.set([...mem.keys()][0] || "aivy.liveVisit", "{not json");
  assert.equal(store.load(), null, "깨진 기록은 무시");
  const broken = createVisitStore({ storage: { getItem() { throw new Error("denied"); }, setItem() { throw new Error("denied"); }, removeItem() { throw new Error("denied"); } } });
  broken.save({ session_id: "X" });
  assert.equal(broken.load(), null, "저장소를 못 쓰면 조용히 null");
  console.log("  ⑱ sessionStorage 기록 저장·END VISIT 삭제·2시간 제한·깨진 기록·저장소 없음");
}

// ⑲ 새로고침 뒤 "Tap to continue": 같은 session_id로 resume:true, /api/session 없음 / 실패하면 기록 삭제
{
  const fetched = [];
  const realFetch = globalThis.fetch;
  globalThis.fetch = async (u) => { fetched.push(u); throw new Error("must not fetch"); };
  const cleared = [];
  const store = { clear: () => cleared.push(1) };
  const track = { stopped: false, stop() { this.stopped = true; } };
  const stream = { getTracks: () => [track] };

  const t = setup();
  const pending = continueSavedVisit({
    saved: { session_id: "S7", profile: PROFILE }, conversation: t.conv, store, getMedia: async () => stream,
  });
  assert.equal(t.player.started, 1, "누른 흐름 안에서 바로 prime(아이폰 소리 허용)");
  for (let i = 0; i < 3 && FakeSocket.last?.url !== "ws://test/ws/live"; i++) await Promise.resolve();
  await flush();
  const ws = FakeSocket.last;
  ws.serverOpen();
  assert.deepEqual(ws.json()[0], { mode: "handsfree", session_id: "S7", profile: PROFILE, resume: true },
    "저장된 session_id·profile로 resume:true");
  ws.serverSend({ type: "ready", model: "m", mode: "handsfree", session_id: "S7", resumed: true });
  const out = await pending;
  assert.equal(out.ready.resumed, true);
  assert.equal(out.stream, stream);
  assert.equal(t.events.ready.length, 1, "새로고침 뒤 첫 연결은 onReady(resumed로 인사 여부 구분)");
  assert.equal(t.conv.state, "listening");
  assert.deepEqual(fetched, [], "/api/session을 새로 만들지 않는다");
  assert.equal(cleared.length, 0);

  const f = setup();
  const failing = continueSavedVisit({
    saved: { session_id: "GONE", profile: PROFILE }, conversation: f.conv, store, getMedia: async () => stream,
  });
  await flush();
  FakeSocket.last.serverOpen();
  FakeSocket.last.serverSend({ type: "error", message: "unknown session" });
  await assert.rejects(failing, /unknown session/);
  assert.equal(cleared.length, 1, "실패하면 기록을 지운다(첫 화면으로)");
  assert.equal(track.stopped, true, "실패하면 다시 얻은 카메라·마이크를 멈춘다");
  assert.equal(f.mic.stopped, 1);

  const g = setup();
  track.stopped = false;
  await assert.rejects(continueSavedVisit({
    saved: { session_id: "S7", profile: PROFILE }, conversation: g.conv, store,
    getMedia: async () => { throw new Error("NotAllowedError"); },
  }), /NotAllowed/);
  assert.equal(cleared.length, 2, "카메라·마이크 거부도 실패로 기록 삭제");
  assert.deepEqual(fetched, []);
  globalThis.fetch = realFetch;
  console.log("  ⑲ 새로고침 뒤 이어 가기: resume:true·/api/session 없음·onReady, 실패·장치 거부 시 기록 삭제·장치 정지");
}

console.log("live_conversation.js 검사 통과");

// 멈춤 버튼: 현재 턴의 늦은 음성은 버리고 다음 질문·마이크·사진은 유지한다.
{
  const t = setup();
  const ws = await openReady(t);
  const audio = new Int16Array(2400).buffer;
  ws.serverSend(audio);
  assert.equal(t.player.pushed.length, 1);
  t.conv.stopSpeaking();
  t.conv.stopSpeaking();
  assert.equal(t.player.pushed.length, 0);
  ws.serverSend(audio);
  ws.serverSend({ type: 'said', text: 'discarded continuation' });
  assert.equal(t.player.pushed.length, 0, 'late chunks must stay silent');
  assert.ok(!t.bubbles().some(([, text]) => text.includes('discarded continuation')));
  assert.equal(t.conv.ready, true);
  assert.equal(t.conv.muted, false);
  t.mic.speak();
  assert.equal(ws.binary().length, 1, 'microphone stays active');
  t.timers.tick(FRAME_INTERVAL_MS);
  assert.ok(ws.json().some(m => m.type === 'frame'), 'camera stays active');
  ws.serverSend({ type: 'turn_complete' });
  assert.equal(t.conv.sendText('Next question'), true);
  ws.serverSend(audio);
  assert.equal(t.player.pushed.length, 1, 'next response plays normally');
  ws.serverSend({ type: 'turn_complete' });
  t.conv.stopSpeaking(); // 큐만 남았거나 대기 중일 때 눌러도 다음 턴을 막지 않는다.
  ws.serverSend(audio);
  assert.equal(t.player.pushed.length, 1);
  t.conv.setMuted(true);
  t.conv.stopSpeaking();
  ws.serverSend(audio);
  assert.equal(t.player.pushed.length, 0, 'muted microphone still allows stopping output');
  assert.equal(t.conv.muted, true);
  ws.serverSend({ type: 'interrupted' });
  ws.serverSend(audio);
  assert.equal(t.player.pushed.length, 1, 'interruption begins a fresh response');
  t.conv.close();
}
console.log('PASS: stop narration, late chunks, next turn, mute and camera continuity');

// Priority pointing is wired through the real Live send/receive path.
{
  let detect, stopped = false;
  const t = setup({deps: {video: {}, createPointingDetector: ({onHand}) => {
    detect = onHand; return {start() {}, stop() {stopped = true;}};
  }}});
  const ws = await openReady(t);
  const hand = Array.from({length:21},()=>({x:.5,y:.7}));
  hand[0]={x:.5,y:.9};hand[5]={x:.4,y:.65};hand[6]={x:.4,y:.5};hand[7]={x:.4,y:.35};hand[8]={x:.4,y:.2};
  for(const b of [9,13,17]){hand[b]={x:.55,y:.65};hand[b+1]={x:.55,y:.5};hand[b+2]={x:.57,y:.6};hand[b+3]={x:.57,y:.7};}
  for(let n=0;n<=1500;n+=100)detect(hand,n,640,480);
  assert.equal(ws.json().filter(m=>m.type==='pointing_capture').length,1);
  t.timers.tick(3000);
  assert.equal(ws.json().filter(m=>m.type==='frame').length,0,'automatic frame is paused');
  ws.serverSend({type:'artwork', artwork_id:'stale'});
  assert.equal(t.events.artwork.length,0,'late automatic result ignored');
  ws.serverSend({type:'artwork', artwork_id:'selected',source:'pointing'});
  assert.equal(t.events.artwork[0].artwork_id,'selected');
  for(let n=1600;n<=4700;n+=100)detect(null,n,640,480);
  assert.equal(ws.json().filter(m=>m.type==='auto_resume').length,0,'wait for pointing result');
  ws.serverSend({type:'pointing_result',ok:true,message:'selected'});
  detect(null,4800,640,480);
  assert.equal(ws.json().filter(m=>m.type==='auto_resume').length,1);
  ws.serverSend({type:'auto_resumed'});
  t.timers.tick(2999);assert.equal(ws.json().filter(m=>m.type==='frame').length,0);
  t.timers.tick(1);assert.equal(ws.json().filter(m=>m.type==='frame').length,1);
  t.conv.close();assert.equal(stopped,true);
}
console.log('PASS: Live pointing priority, stale result filtering, pending wait, automatic restart and detector cleanup');
