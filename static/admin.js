// 운영 화면의 동작. 담당: FE1.
//
// 같이 보는 파일: admin.html (화면), server/admin.py (API), server/visit_stats.py (집계 수식),
//               docs/api.md의 "운영 API" 절, docs/FE1/FE1_관람분석_측정계획.md (지표 사전)
//
// 관람객 화면이 아니다. 관람객 화면은 index.html(FE2)이고 style.css를 함께 쓰지 않는다.
//
// 비율은 서버가 만들지 않는다. 분자와 분모를 받아 여기서 `a/b (p%)`로 찍고 분모가 0이면
// N/A로 둔다. 작품 이름은 config.js의 사본을 쓰지 않고 API 응답의 title_ko·artist를 쓴다(artworkName).
//
// 아래쪽 render*()만 DOM을 만진다. 위쪽 함수는 DOM 없이 돌아가고 tests/test_admin_view.mjs가
// 그것만 시험한다.

export const GROUP_NAMES = {
  interest: "작품에 대한 관심",
  control: "앱·관람 조작",
  unclassified: "분류 실패",
};

// 라벨·덩이·대상 분류(L1)의 한국어 이름과 설명. 마우스를 올리거나 키보드로 고르거나 눌렀을 때 보인다.
// 라벨 설명은 server/question_labels.py의 LABEL_GUIDE(모델이 보는 정의)를 옮긴 것이다. 그쪽 뜻이 바뀌면
// 여기도 같이 고친다. 키가 LABELS·GROUPS·focus_catalog의 L1과 하나라도 어긋나면 tests/test_admin_help.py가 깨진다.
export const LABEL_HELP = {
  fact: { name: "사실", desc: "작품 자체의 확인할 수 있는 속성(제작 시기, 크기, 지정 문화유산, 재료, 소장처)을 묻는다.",
    example: "이 그림은 언제 그려졌어요?" },
  artist: { name: "작가", desc: "작품을 만든 사람을 묻는다. 어떤 사람이었는지, 생애, 경력, 평판, 다른 작품.",
    example: "김홍도는 어떤 사람이에요?" },
  meaning: { name: "의미", desc: "그림 속 무언가가 무엇을 뜻하거나 상징하는지, 장면에서 무슨 일이 일어나는지 묻는다.",
    example: "가운데 아이는 왜 울고 있어요?" },
  context: { name: "배경", desc: "작품을 왜, 누구를 위해 만들었는지, 역사적 배경이나 쓰임을 묻는다. 작가 개인에 관한 질문은 '작가'다.",
    example: "이 그림은 누구에게 주려고 그렸어요?" },
  technique: { name: "기법", desc: "어떻게 만들었는지 묻는다. 붓질, 안료, 먹 다루기, 구도 잡는 법, 보존 상태.",
    example: "바위를 이렇게 진하게 칠한 방법이 뭐예요?" },
  comparison: { name: "비교", desc: "이 작품을 다른 작품, 작가, 시대, 전통과 비교해 달라고 한다.",
    example: "세잔의 그림과 비교하면 어때요?" },
  navigation: { name: "관람 안내", desc: "박물관 이용이나 규칙을 묻는다. 무엇이 어디 있는지, 관람 시간, 사진 촬영, 앱 사용법.",
    example: "여기서 사진 찍어도 돼요?" },
  request: { name: "해설 요청", desc: "새 정보가 아니라 말하는 방식을 바꿔 달라고 한다. 더 짧게, 더 자세히, 다시, 천천히, 다른 언어로.",
    example: "조금 더 짧게 말해 줘요." },
  other: { name: "기타", desc: "분명한 질문이지만 위 라벨 어디에도 맞지 않는다.",
    example: "오늘 저녁은 뭘 먹으면 좋을까요?" },
  unknown: { name: "분류 불가", desc: "질문이 아니거나, 알아들을 수 없거나, 분류할 수 없다. 분류 보고가 없는 턴도 여기로 센다.",
    example: "음… 아, 잠깐만요." },
};

/** 덩이 설명. 이름은 GROUP_NAMES를 쓴다. 묶음은 question_labels.GROUPS를 따른다. */
export const GROUP_HELP = {
  interest: { desc: "작품에 대한 궁금증. 사실·작가·의미·배경·기법·비교 라벨이다. 작품 관심 비율의 분자다.",
    example: "가운데 아이는 왜 울고 있어요?" },
  control: { desc: "작품이 아니라 관람·앱 조작에 관한 말. 관람 안내·해설 요청 라벨이다. 작품 관심 비율의 분모에서 뺀다.",
    example: "조금 더 짧게 말해 줘요." },
  unclassified: { desc: "어느 라벨에도 넣지 못한 말. 기타·분류 불가 라벨이다. 비율이 높으면 분류 기준을 점검한다.",
    example: "음… 아, 잠깐만요." },
};

/** 질문 대상의 공통 분류(data/focus_catalog.json의 L1). 작품마다 정한 세부 대상(L2)은 카탈로그의 name_ko를 쓴다. */
export const FOCUS_L1_HELP = {
  whole: { name: "작품 전체", desc: "특정 부분이 아니라 작품 전체나 장면 전체를 가리킨다.", example: "이 그림은 전체적으로 무슨 장면이에요?" },
  figure: { name: "인물", desc: "그림 속 사람, 그 표정·몸짓·자세를 가리킨다.", example: "오른쪽 사람은 누구예요?" },
  animal_plant: { name: "동식물", desc: "그림 속 동물, 곤충, 나무, 꽃 같은 생물을 가리킨다.", example: "이 벌레는 무슨 곤충이에요?" },
  nature: { name: "자연 경관", desc: "산, 바위, 물, 안개, 하늘 같은 자연 풍경을 가리킨다.", example: "이 바위는 어디에 있는 바위예요?" },
  object: { name: "사물", desc: "옷, 모자, 신발, 도구, 그릇처럼 그림 속 물건을 가리킨다.", example: "앞에 놓인 신발은 왜 있어요?" },
  text: { name: "글씨", desc: "제목, 제발, 서명처럼 화면에 쓴 글씨를 가리킨다.", example: "위에 쓴 글씨는 무슨 뜻이에요?" },
  seal: { name: "인장", desc: "화면에 찍힌 도장을 가리킨다.", example: "빨간 도장은 누구 거예요?" },
  composition: { name: "구도", desc: "화면 배치, 시점, 원근처럼 그림을 짠 방식을 가리킨다.", example: "왜 사람들을 둥글게 배치했어요?" },
  material_format: { name: "재료·형식", desc: "종이·비단, 먹·안료, 크기, 족자·화첩 같은 재료와 형식을 가리킨다.", example: "이건 종이에 그린 거예요?" },
  condition_display: { name: "보존·전시", desc: "작품의 보존 상태나 전시 방식(조명, 진열장, 표구)을 가리킨다.", example: "왜 이렇게 어둡게 전시해요?" },
  off_artwork: { name: "작품 밖", desc: "작품 화면에 없는 것을 가리킨다.", example: "이 그림 말고 다른 작품도 있어요?" },
};

/** 대시보드 작품별 현황 표의 열 설명. 열 이름에 마우스를 올리거나 키보드로 고르면 보인다. */
export const COLUMN_HELP = {
  visits_with_dwell: { name: "본 관람 수", desc: "그 작품을 한 번이라도 인식한 관람 수. 한 관람에서 여러 번 봐도 1로 센다.",
    example: "한 관람객이 씨름을 두 번 비추어도 1" },
  questions: { name: "질문 수", desc: "도슨트가 작품 사실을 조회한 질문만 센다. 조회 없이 답한 말은 세지 않는다.",
    example: "이 그림은 언제 그려졌어요?" },
  // 요약 칸 "자료가 부족했던 질문이 많은 곳"(focus의 미답, 관람별로 묶어 셈)과 기준이 다르다. 이 열은 턴 단위 no_source다.
  no_source: { name: "자료 없음", desc: "DB에 답이 없어 '모른다'고 답한 질문 수(턴 단위). 기록의 outcome no_source이고 관람별로 묶지 않는다. 많으면 그 작품의 콘텐츠를 보강할 후보다.",
    example: "이 그림을 그릴 때 작가는 몇 살이었어요?" },
};

/** 라벨·덩이·대상·열의 표시 이름과 설명. 표에 없는 값은 설명 없이 원래 값을 이름으로 쓴다. */
export function helpFor(kind, key) {
  if (kind === "column") return COLUMN_HELP[key] || { name: key };
  if (kind === "label") return LABEL_HELP[key] || { name: key };
  if (kind === "group") return GROUP_HELP[key] ? { name: GROUP_NAMES[key], ...GROUP_HELP[key] } : { name: key };
  if (kind === "focus") return FOCUS_L1_HELP[key] || { name: key };
  return { name: key };
}

/** 연결·품질 기록의 이름. 여기에 없는 값은 기록에 적힌 이름을 그대로 보여 준다. */
export const QUALITY_NAMES = {
  reconnect: "다시 연결", resumed: "이어서 재개", interrupted: "끼어들기", phone_closed: "휴대폰 닫음",
  replaced: "다른 기기로 교체",
};
export const END_REASON_NAMES = { visit_ended: "정상 종료", expired: "방치로 만료" };

/** 관람객 화면의 지역·연령 선택값 이름. 서버(visit_log.REGIONS·AGE_GROUPS)가 정한 값만 온다. */
export const REGION_NAMES = {
  "north-america": "북미", europe: "유럽", china: "중국", japan: "일본",
  other: "그 밖", unset: "선택 없음", unrecorded: "기록 이전",
};
export const AGE_NAMES = { teen: "10대", young_adult: "20~39세", middle: "40~59세", senior: "60세 이상", none: "선택 없음", unset: "선택 없음", unrecorded: "기록 이전" };

/** HTML에 넣을 글자를 이스케이프한다. 작품 이름·기록 값은 모두 이것을 거쳐 화면에 들어간다. */
export function escapeHtml(text) {
  return String(text ?? "").replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

/** 작가 칸의 괄호(생몰년 등)를 뺀다. "겸재 정선(1676~1759)" → "겸재 정선". */
export function artistShort(artist) {
  return String(artist ?? "").replace(/\s*[(（][^()（）]*[)）]/g, "").replace(/\s+/g, " ").trim();
}

/**
 * 작품 이름. 제목은 data/artworks.csv의 title_ko를 그대로 쓰고(손으로 줄이거나 고치지 않는다), 작가는 괄호를 뺀다.
 * title_ko가 없으면 title_en, 그것도 없으면 작품 ID다. ID가 비면(작품 미정 줄) "(작품 미정)"이다.
 * text는 "제목 · 작가"이고 작가가 없으면 제목만이다.
 */
export function artworkName(id, source) {
  const s = source || {};
  const title = s.title_ko || s.title_en || id || "(작품 미정)";
  const artist = artistShort(s.artist);
  return { id: id || "", title, artist, text: artist ? `${title} · ${artist}` : title };
}

/**
 * 집계 응답에서 작품 ID → 이름을 찾는 함수. 서버의 artwork_names(전체 작품)가 우선이고,
 * 없으면 artworks 줄에 붙은 제목을 쓴다(관람 순서·전환처럼 ID만 오는 곳도 이걸로 이름을 붙인다).
 */
export function nameIndex(stats) {
  const table = {};
  ((stats && stats.artworks) || []).forEach((a) => { if (a.artwork_id) table[a.artwork_id] = a; });
  Object.entries((stats && stats.artwork_names) || {}).forEach(([id, n]) => { table[id] = { ...table[id], ...n }; });
  return (id) => artworkName(id, table[id]);
}

/**
 * 작품 이름의 HTML. 모든 글자는 이스케이프한다.
 * - inline: 목록·요약 줄. "제목 · 작가"
 * - stack: 표의 작품 칸. 제목 한 줄, 작가는 아래 작은 줄
 * - short: 칩·접는 줄 안의 표처럼 좁은 곳. 제목만 보이고 "제목 · 작가"는 title(마우스 설명)에 둔다
 */
export function nameHtml(name, mode = "inline") {
  const title = escapeHtml(name.title);
  const artist = escapeHtml(name.artist);
  if (mode === "short") return `<span class="aw-name" title="${escapeHtml(name.text)}">${title}</span>`;
  if (mode === "stack") {
    return `<div class="name">${title}</div>${artist ? `<div class="xs muted">${artist}</div>` : ""}`;
  }
  return `<span class="name">${title}</span>${artist ? `<span class="muted"> · ${artist}</span>` : ""}`;
}

/** 숫자 칸. 실제 관람객 자료에서 서버가 숨긴 작은 칸(null)은 `<5`로 찍는다. */
export function count(value) {
  return value === null || value === undefined ? "<5" : String(value);
}

/**
 * 관람객 구성 카드의 줄. 지역별·연령별 합계만 있고 교차표는 없다.
 * 관람이 0건인 칸은 뺀다. 숨긴 칸은 막대 없이 `<5`로 보인다.
 */
export function profileRows(stats, field) {
  const cells = ((stats.profiles || {})[field]) || {};
  const names = field === "region" ? REGION_NAMES : AGE_NAMES;
  const total = (stats.visits || {}).total || 0;
  return Object.entries(cells)
    .filter(([, c]) => c.visits !== 0)
    .map(([key, c]) => ({
      key,
      name: names[key] || key,
      visits: count(c.visits),
      questions: c.suppressed ? "<5" : ratio(c.questions, c.speech_turns),
      pct: c.suppressed ? null : percent(c.visits, total),
    }));
}

/** 관람 흐름 카드에 보여 줄 최대 개수. 관람이 늘면 목록이 끝없이 길어지므로 앞쪽만 보이고 나머지는 개수로 알린다. */
export const MAX_SEQUENCES = 6;
export const MAX_TRANSITIONS = 10;

/** 분류 실패가 이 비율 이상이면 분류 기준을 점검하라고 알린다. */
export const UNCLASSIFIED_ALERT = 0.5;

/** 분자/분모를 `4/7 (57%)`로 찍는다. 분모가 0이면 비율을 만들지 않는다. */
export function ratio(part, whole) {
  if (!whole) return "N/A";
  return `${part}/${whole} (${Math.round((part / whole) * 100)}%)`;
}

/** 막대에 쓸 백분율(정수). 분모가 0이면 null이라 막대를 그리지 않는다. */
export function percent(part, whole) {
  return whole ? Math.round((part / whole) * 100) : null;
}

/** 로컬 날짜를 `YYYY-MM-DD`로 찍는다. toISOString은 UTC라 한국 00~09시에 어제가 나온다. */
export function localDay(date) {
  const pad = (n) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

/** 초를 `1분 10초`로 찍는다. 값이 없으면 빈 칸이다. */
export function seconds(value) {
  if (value === null || value === undefined) return "";
  const whole = Math.round(value);
  return whole < 60 ? `${whole}초` : `${Math.floor(whole / 60)}분 ${whole % 60}초`;
}

/** 관심 질문 비율. 분모에서 앱 조작 질문(navigation·request, control 덩이)을 뺀다. */
export function interestShare(entry) {
  const groups = entry.groups || {};
  return { part: groups.interest || 0, whole: (entry.questions || 0) - (groups.control || 0) };
}

/**
 * 작품별 현황 표의 한 줄씩. 서버가 준 순서를 그대로 쓴다.
 * 대시보드는 visitsWithDwell·questions·noSource만 보이고, 나머지 열은 운영 점검 탭의 전체 표에 있다.
 */
export function artworkRows(stats) {
  const nameOf = nameIndex(stats);
  return (stats.artworks || []).map((entry) => ({
    artworkId: entry.artwork_id || "(작품 미정)",
    name: nameOf(entry.artwork_id),
    title: nameOf(entry.artwork_id).title,
    onView: entry.on_view !== false,
    visitsWithDwell: entry.visits_with_dwell || 0,
    identifies: entry.identifies || 0,
    dwells: entry.dwells || 0,
    revisits: entry.revisit_dwells || 0,
    recognized: seconds((entry.recognized_s || {}).total),
    openEnded: (entry.recognized_s || {}).open_ended || 0,
    questions: entry.questions || 0,
    interest: ratio(interestShare(entry).part, interestShare(entry).whole),
    noSource: (entry.outcomes || {}).no_source || 0,
    comparisons: entry.comparisons || 0,
    tokens: (entry.tokens || {}).total || 0,
  }));
}

/** 질문 라벨 탭. 원라벨 10개를 작품별로 늘어놓는다. 서버를 다시 부르지 않는다. */
export function labelRows(stats, labels) {
  const nameOf = nameIndex(stats);
  return (stats.artworks || []).map((entry) => ({
    artworkId: entry.artwork_id || "(작품 미정)",
    name: nameOf(entry.artwork_id),
    title: nameOf(entry.artwork_id).title,
    counts: labels.map((name) => (entry.labels || {})[name] || 0),
    questions: entry.questions || 0,
  }));
}

/** 응답에 실제로 들어 있는 라벨 이름을 순서대로 꺼낸다. 화면에 라벨을 박아 두지 않는다. */
export function labelNames(stats) {
  return Object.keys((stats.totals || {}).labels || {});
}

/**
 * 작품별 질문 Top 3 탭의 카드. 순위·숫자는 서버(focus_stats._artwork_top)가 정해 보낸다.
 * 서버에서 셈하는 까닭: 같은 관람·작품·라벨·대상을 1건으로 묶는 일과 작은 칸 가리기를
 * "질문 라벨별 상위 대상" 표와 같은 코드로 해야 두 화면의 숫자가 어긋나지 않는다.
 * 여기서는 이름만 붙인다. 숨긴 값(null)은 —로 찍는다.
 */
export function topCards(stats) {
  const focus = stats.question_focus || {};
  const nameOf = nameIndex(stats);
  const shown = (value) => (value === null || value === undefined ? "—" : String(value));
  return (focus.artwork_top || []).map((card) => ({
    artworkId: card.artwork_id,
    name: nameOf(card.artwork_id),
    title: nameOf(card.artwork_id).title,
    questions: shown(card.questions),
    questionsMin: card.questions_min ?? null,
    unanswered: shown(card.unanswered),
    top: card.top.map((r) => {
      const labelName = helpFor("label", r.label).name;
      const focusName = FOCUS_L1_HELP[r.focus] ? FOCUS_L1_HELP[r.focus].name : (r.focus_name || r.focus);
      return { label: r.label, labelName, focus: r.focus, focusName, total: shown(r.total),
               unanswered: shown(r.unanswered), text: `${labelName} · ${focusName} — ${shown(r.total) === "—" ? "—" : `${shown(r.total)}건`}` };
    }),
  }));
}

/** 서버가 보낸 칸 값이 화면에 그대로 보이는 정수인지. "<5"와 null(—)은 숨긴 값이라 셈과 순위에 넣지 않는다. */
const isShown = (value) => Number.isInteger(value);
const shownText = (value) => (value === null || value === undefined ? "—" : String(value));
const SUMMARY_N = 3;

/**
 * 대시보드 요약: 많이 본 작품 Top 3.
 * "많이 본"은 visits_with_dwell(그 작품을 인식한 구간이 한 번이라도 있었던 관람 수)로 센다.
 * identifies(인식 보고 수)는 한 관람에서 여러 번 오르고, dwells(구간 수)는 재방문도 따로 세므로
 * "몇 관람이 그 작품을 봤는가"와 다르다. 같으면 질문이 많은 쪽, 그다음 작품 ID 순이다.
 * 숫자를 가리지 않는다. 이 값은 작품별 현황 표의 구간 − 재방문과 같고 그 표도 가리지 않으므로,
 * 여기서만 <5로 바꿔도 표에서 그대로 계산된다. 작품 미정 줄과 0건은 뺀다.
 */
export function mostViewed(stats) {
  const nameOf = nameIndex(stats);
  return (stats.artworks || [])
    .filter((a) => a.artwork_id && (a.visits_with_dwell || 0) > 0)
    .map((a) => ({ artworkId: a.artwork_id, name: nameOf(a.artwork_id), title: nameOf(a.artwork_id).text,
                   visits: a.visits_with_dwell, questions: a.questions || 0 }))
    .sort((x, y) => y.visits - x.visits || y.questions - x.questions || x.artworkId.localeCompare(y.artworkId))
    .slice(0, SUMMARY_N);
}

/**
 * 대시보드 요약: 자료가 부족했던 질문이 많은 곳(작품 × 라벨 × 대상) Top 3.
 * 기준은 focus_stats의 미답(근거 부족 포함, 관람·작품·라벨·대상별로 묶어 셈, 작은 칸 가림)이고,
 * 작품 표의 '자료 없음'(턴 단위 no_source)과 다르다. 화면에도 그렇게 적는다.
 * question_focus에 이미 공개한 칸(top_by_label, artwork_top의 top)만 쓴다. 두 곳의 칸은 서버의 같은
 * 셈(_top_cell)이라 값이 같으므로 (작품, 라벨, 대상)으로 한 번만 센다. 질문 원문은 쓰지 않는다.
 * 미답이 "<5"나 —(null)인 칸은 값을 모르는 칸으로 보고 순위에서 뺀다. 보이는 정수 미답이 1 이상인
 * 칸만 줄 세운다. 그런 칸이 하나도 없으면 빈 목록이고 화면은 "기록이 적어 표시하지 않음"을 쓴다.
 */
export function unansweredTop(stats) {
  const focus = stats.question_focus || {};
  const nameOf = nameIndex(stats);
  const cells = new Map();
  const add = (label, cell) => {
    const key = `${cell.artwork_id}|${label}|${cell.focus}`;
    if (!cells.has(key)) cells.set(key, { label, ...cell });
  };
  Object.entries(focus.top_by_label || {}).forEach(([label, entries]) => entries.forEach((c) => add(label, c)));
  (focus.artwork_top || []).forEach((card) => (card.top || [])
    .forEach((c) => add(c.label, { artwork_id: card.artwork_id, ...c })));
  const order = Object.keys(LABEL_HELP);
  return [...cells.values()]
    .filter((c) => isShown(c.unanswered) && c.unanswered > 0)
    .sort((x, y) => y.unanswered - x.unanswered || (isShown(y.total) ? y.total : 0) - (isShown(x.total) ? x.total : 0)
      || order.indexOf(x.label) - order.indexOf(y.label)
      || `${x.artwork_id}|${x.focus}`.localeCompare(`${y.artwork_id}|${y.focus}`))
    .slice(0, SUMMARY_N)
    .map((c) => {
      const labelName = helpFor("label", c.label).name;
      const focusName = FOCUS_L1_HELP[c.focus] ? FOCUS_L1_HELP[c.focus].name : (c.focus_name || c.focus);
      const name = nameOf(c.artwork_id);
      const title = name.text;
      return { artworkId: c.artwork_id, name, title, label: c.label, labelName, focus: c.focus, focusName,
               unanswered: c.unanswered, text: `${title} · ${labelName} · ${focusName} — 미답 ${c.unanswered}건` };
    });
}

/**
 * 대시보드 요약: 바로 볼 것. 기준을 넘은 것만 한 줄씩 돌려준다. 없으면 빈 목록이다.
 * 분류 실패 비율은 질문 분류 탭의 알림과 같은 기준(UNCLASSIFIED_ALERT)이다.
 */
export function alertLines(stats) {
  const lines = [];
  const total = (stats.totals || {}).questions || 0;
  const unclassified = ((stats.totals || {}).groups || {}).unclassified || 0;
  if (total && unclassified / total >= UNCLASSIFIED_ALERT) {
    lines.push(`분류 실패 ${percent(unclassified, total)}% (${unclassified}/${total}) — 분류 기준을 점검하세요`);
  }
  const noSource = (stats.artworks || []).filter((a) => ((a.outcomes || {}).no_source || 0) > 0);
  if (noSource.length) {
    // 작품 제목은 길어서 한 줄에 다 넣지 않는다. 작품별 숫자는 아래 작품별 현황 표의 "자료 없음" 열에 있다.
    // no_source는 확인된 사실에 답이 없어 '모른다'고 한 질문이다(server/question_labels.OUTCOME_GUIDE).
    const n = noSource.reduce((sum, a) => sum + a.outcomes.no_source, 0);
    lines.push(`DB에 자료가 없어 '모른다'고 답한 질문 ${n}건 (작품 ${noSource.length}개) · 작품 표 '자료 없음' 열`);
  }
  const warnings = stats.warnings || [];
  if (warnings.length) lines.push(`집계에서 뺀 기록 ${warnings.length}건 — 아래 경고를 확인하세요`);
  return lines;
}

/** 질문 분류 탭의 라벨 순서. 질문 대상 집계는 작품 관심 라벨과 기타만 센다(server/focus_stats.collect). */
export const FOCUS_LABELS = ["fact", "artist", "meaning", "context", "technique", "comparison", "other"];
export const FOCUS_FOLD_ROWS = 5;

/**
 * "질문 라벨별 상위 대상"을 라벨마다 접는 줄의 요약.
 * 라벨 전체 질문 수는 서버가 따로 내지 않는다. 그래서 새 합계를 만들지 않고, 표에 정확히 보이는 칸
 * (정수)만 더해 "상위 대상 질문"으로 적는다. 숨긴 칸이 섞이면 "최소 N건", 모두 숨긴 칸이면 —다.
 * 어느 것도 표에서 이미 더해 볼 수 있는 값이라 새로 드러나는 것이 없다.
 * 가장 많은 대상은 서버 순서의 첫 칸이고, 그 칸의 전체 수가 숨긴 값이면 이름을 적지 않는다.
 * 처음에 펼칠 라벨은 보이는 합이 가장 큰 라벨 하나다(같으면 앞 순서).
 */
export function labelFolds(stats) {
  const focus = stats.question_focus || {};
  const byLabel = focus.top_by_label || {};
  const nameOf = nameIndex(stats);
  const labels = [...FOCUS_LABELS, ...Object.keys(byLabel).filter((l) => !FOCUS_LABELS.includes(l))];
  const folds = labels.map((label) => {
    const entries = byLabel[label] || [];
    const shownSum = entries.reduce((sum, r) => sum + (isShown(r.total) ? r.total : 0), 0);
    const hidden = entries.some((r) => !isShown(r.total));
    const count = !entries.length ? "0건" : !hidden ? `${shownSum}건` : shownSum ? `최소 ${shownSum}건` : "—";
    const first = entries[0];
    let topText = "";
    if (first && isShown(first.total)) {
      const focusName = FOCUS_L1_HELP[first.focus] ? FOCUS_L1_HELP[first.focus].name : (first.focus_name || first.focus);
      // 한 줄 요약이라 작품은 한국어 제목만 적는다(작가는 펼친 표의 마우스 설명에 있다).
      topText = ` · 가장 많은 대상: ${focusName}(${nameOf(first.artwork_id).title}, ${first.total}) · 미답 ${shownText(first.unanswered)}`;
    } else if (first) {
      topText = " · 가장 많은 대상: 표시하지 않음(모두 5건 미만)";
    }
    const name = helpFor("label", label).name;
    // 기록 없는 라벨은 흐리게 하지 않고 글로 알린다(색 대비를 지키고 색만으로 상태를 알리지 않게).
    const detail = entries.length ? `상위 대상 질문 ${count}${topText}` : "기록 없음";
    return { label, name, entries, empty: !entries.length, shownSum, open: false,
             count, detail, text: `${name} ▸ ${detail}`,
             head: entries.slice(0, FOCUS_FOLD_ROWS), rest: entries.slice(FOCUS_FOLD_ROWS) };
  });
  const best = folds.filter((f) => !f.empty).reduce((a, f) => (!a || f.shownSum > a.shownSum ? f : a), null);
  if (best) best.open = true;
  return folds;
}

/** 화면 테마. 기본은 원래의 어두운 테마이고, 밝은 테마는 운영자가 머리글 단추로 고른다. */
export const THEME_KEY = "admin-theme";
export function storedTheme(storage) {
  try {
    return storage && storage.getItem(THEME_KEY) === "light" ? "light" : "dark";
  } catch {
    return "dark";
  }
}

/** 기간과 자료 종류로 집계를 받아 온다. fetch를 인자로 받아 시험에서 가짜를 넣는다. */
export async function loadStats({ fromDay, toDay, sourceKind }, fetchImpl = fetch) {
  const query = new URLSearchParams({ from_day: fromDay, to_day: toDay, source_kind: sourceKind });
  const response = await fetchImpl(`/api/admin/stats?${query}`);
  if (!response.ok) throw new Error(`집계를 받지 못했다 (${response.status})`);
  return response.json();
}

/** 작품 목록과 켜짐·꺼짐을 받아 온다. */
export async function loadArtworks(fetchImpl = fetch) {
  const response = await fetchImpl("/api/admin/artworks");
  if (!response.ok) throw new Error(`작품 목록을 받지 못했다 (${response.status})`);
  return response.json();
}

/** 작품을 켜거나 끈다. 응답에 목록이 함께 오므로 그것으로 화면을 다시 그린다. */
export async function setOnView(artworkId, onView, fetchImpl = fetch) {
  const response = await fetchImpl(`/api/admin/artworks/${encodeURIComponent(artworkId)}/on_view`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ on_view: onView }),
  });
  if (!response.ok) throw new Error(`바꾸지 못했다 (${response.status})`);
  return response.json();
}

// ---------------------------------------------------------------- 여기서부터 DOM

if (typeof document !== "undefined") {
  const $ = (id) => document.getElementById(id);
  const esc = escapeHtml;
  let stats = null;          // 대시보드가 받아 둔 집계. 라벨 탭이 다시 부르지 않고 이걸 쓴다.
  let artworksBody = null;   // 켜기/끄기 창의 마지막 응답. 검색은 이걸 거른다.

  const today = new Date();
  const name = (map, key) => map[key] || key;
  const chips = (items) => items.map((x) => `<span class="chip">${esc(x)}</span>`).join("");
  // 작품 이름 칩. 이미 이스케이프한 HTML을 받는다. 한글 제목은 고정폭 글꼴에서 벌어져 보여 본문 글꼴을 쓴다(.chip.aw).
  const htmlChips = (items) => items.map((x) => `<span class="chip aw">${x}</span>`).join("");

  /**
   * 설명이 붙는 이름. 설명은 화면에 하나만 있는 #tooltip 상자에 띄운다. 표가 가로 스크롤 상자 안에
   * 있어 그 안에 띄우면 잘리기 때문이다. 화면 읽기 프로그램은 aria-describedby로 숨은 설명을 읽는다.
   */
  let tipCount = 0;
  function tip(kind, key, text) {
    const help = helpFor(kind, key);
    const label = esc(text ?? help.name);
    if (!help.desc) return label;
    const id = `help-${++tipCount}`;
    return `<span class="tip" tabindex="0" aria-describedby="${id}" data-name="${esc(help.name)}" data-desc="${esc(help.desc)}"
      data-example="${esc(help.example)}">${label}</span><span hidden id="${id}">${esc(help.desc)} 예: ${esc(help.example)}</span>`;
  }

  function showTip(target) {
    const box = $("tooltip");
    box.innerHTML = `<b>${esc(target.dataset.name)}</b> ${esc(target.dataset.desc)}<span class="ex">예: “${esc(target.dataset.example)}”</span>`;
    box.hidden = false;
    const at = target.getBoundingClientRect();
    const width = box.offsetWidth;
    box.style.left = `${Math.max(8, Math.min(at.left, window.innerWidth - width - 8))}px`;
    const below = at.bottom + 6;
    box.style.top = `${below + box.offsetHeight > window.innerHeight ? Math.max(8, at.top - box.offsetHeight - 6) : below}px`;
  }

  function hideTip() { $("tooltip").hidden = true; }

  // 마우스, 키보드(Tab), 터치(누르면 포커스가 간다) 모두 같은 상자를 띄운다.
  function bindTips() {
    const find = (event) => event.target.closest && event.target.closest(".tip");
    document.addEventListener("mouseover", (e) => { const t = find(e); if (t) showTip(t); });
    document.addEventListener("mouseout", (e) => { if (find(e) && document.activeElement !== find(e)) hideTip(); });
    document.addEventListener("focusin", (e) => { const t = find(e); if (t) showTip(t); else hideTip(); });
    document.addEventListener("focusout", (e) => { if (find(e)) hideTip(); });
    // 접는 줄(summary) 안의 이름을 눌렀을 때는 설명만 띄우고 줄을 여닫지 않는다.
    document.addEventListener("click", (e) => {
      const t = find(e);
      if (!t) return;
      if (t.closest("summary")) e.preventDefault();
      t.focus();
      showTip(t);
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") { hideTip(); return; }
      // 접는 줄 안의 이름에서 Enter·Space는 마우스 클릭처럼 설명만 띄우고 줄을 여닫지 않는다.
      // 줄(summary) 자체에 포커스가 있을 때는 그대로 여닫힌다.
      const t = find(e);
      if (t && t.closest("summary") && (e.key === "Enter" || e.key === " ")) {
        e.preventDefault();
        showTip(t);
      }
    });
    window.addEventListener("scroll", hideTip, true);
  }

  function stat(label, value, note) {
    return `<div class="card stat"><div class="label">${label}</div>
      <div class="value">${value}</div><div class="note">${note}</div></div>`;
  }

  function secondsLabel(ms) {
    return ms === null || ms === undefined ? "N/A" : `${(ms / 1000).toFixed(1)}초`;
  }

  /** 대시보드 맨 위 요약 세 칸. 숫자는 위 순수 함수(mostViewed·unansweredTop·alertLines)가 정한다. */
  function renderSummary() {
    const viewed = mostViewed(stats);
    const gaps = unansweredTop(stats);
    const alerts = alertLines(stats);
    const list = (items) => `<ol class="top">${items.join("")}</ol>`;
    $("summary").innerHTML = `<div class="card pad sum-card">
        <h2>많이 본 작품 Top 3</h2>
        <p class="xs muted">그 작품을 인식한 관람 수 순, 같으면 질문이 많은 순</p>
        ${viewed.length ? list(viewed.map((r) => `<li>${nameHtml(r.name)}
          — 관람 <b class="tnum">${esc(r.visits)}</b>건 <small class="muted">· 질문 ${r.questions}건</small></li>`))
          : `<p class="xs muted sum-empty">인식 기록 없음</p>`}</div>
      <div class="card pad sum-card">
        <h2>자료가 부족했던 질문이 많은 곳</h2>
        <p class="xs muted">관람별로 묶어 셈 · 표의 '자료 없음'과 기준이 다름</p>
        <p class="xs muted">작품 × 라벨 × 대상, 보이는 미답 수 순 · &lt;5·—는 순위에 넣지 않음</p>
        ${gaps.length ? list(gaps.map((r) => `<li>${nameHtml(r.name)} · ${tip("label", r.label, r.labelName)} ·
          ${tip("focus", r.focus, r.focusName)} — 미답 <b class="tnum">${r.unanswered}</b>건</li>`))
          : `<p class="xs muted sum-empty">기록이 적어 표시하지 않음</p>`}</div>
      <div class="card pad sum-card">
        <h2>바로 볼 것</h2>
        ${alerts.length ? `<ul class="alerts">${alerts.map((line) =>
            `<li><span class="alert-mark">확인</span> ${esc(line)}</li>`).join("")}</ul>`
          : `<p class="sum-ok"><span class="ok-mark">정상</span> 특이 사항 없음</p>`}</div>`;
  }

  /**
   * 대시보드: 운영자가 매일 볼 것만. 요약 세 칸, 관람 수·관람 시간, 작품별 현황 네 열,
   * 아직 아무도 보지 않은 작품, 관람객 구성. 나머지 숫자는 renderOps()가 운영 점검 탭에 그린다(지우지 않았다).
   */
  function renderDashboard() {
    if (!stats) return;
    renderSummary();
    const v = stats.visits;
    const d = v.duration_s || {};
    $("stats").innerHTML =
      stat("관람 수", `${v.total}건`, "기간 안에 시작한 관람") +
      stat("관람 시간 (중앙값)", seconds(d.median) || "N/A",
           `평균 ${seconds(d.mean) || "N/A"} · 끝난 시각이 있는 관람 ${d.n ?? 0}건으로 계산`);
    // 늘 같은 주의 문구(f.note, stats.note)는 띄우지 않는다. 있을 때만 의미가 있는 경고만 띄운다.
    $("notices").innerHTML = ((stats.warnings || []).length
        ? `<div class="notice">집계에서 뺀 기록: ${esc(stats.warnings.join(" / "))}</div>` : "");

    $("artwork-head").innerHTML = `<tr><th>작품</th>${["visits_with_dwell", "questions", "no_source"]
      .map((key) => `<th class="num">${tip("column", key)}</th>`).join("")}</tr>`;
    $("artworks").innerHTML = artworks().map((r) => `<tr>
        <td class="title">${nameHtml(r.name, "stack")}${r.onView ? "" : `<div class="xs muted">(꺼짐)</div>`}</td>
        <td class="num">${r.visitsWithDwell}</td><td class="num">${r.questions}</td>
        <td class="num${r.noSource ? " alert" : ""}">${r.noSource}</td></tr>`).join("");

    const nameOf = nameIndex(stats);
    const unseen = stats.artworks_without_records || [];
    $("unseen").innerHTML = `<h2>아직 아무도 보지 않은 작품 (${unseen.length})</h2>
      <p class="xs muted">기간 안에 인식·질문 기록이 하나도 없는 작품</p>
      <div class="chips">${unseen.length ? htmlChips(unseen.map((id) => nameHtml(nameOf(id))))
        : `<span class="muted">없음</span>`}</div>`;

    const profileList = (field) => profileRows(stats, field).map((r) => `<div class="prow">
        <span class="pname">${esc(r.name)}</span>
        ${r.pct === null ? `<span class="muted xs">막대 없음</span>`
          : `<div class="track"><div class="fill" style="width:${r.pct}%"></div></div>`}
        <span class="xs">관람 ${esc(r.visits)}건 · 조회 질문/말한 턴 ${esc(r.questions)}</span></div>`).join("")
      || `<p class="xs muted">기록 없음</p>`;
    const small = (stats.profiles || {}).small_cell;
    // 방문 목적은 아직 관람 기록과 집계에 없어서 보이지 않는다(서버에 칸이 생기면 여기에 더한다).
    $("profiles").innerHTML = `<h2>관람객 구성 (화면 선택값)</h2>
      <p class="sub">지역</p>${profileList("region")}
      <p class="sub" style="margin-top:16px">연령</p>${profileList(stats.profiles?.age_band ? "age_band" : "age_group")}
      <p class="details">${esc((stats.profiles || {}).note || "")}${
        small ? ` · 실제 관람객 자료라 ${small}건 미만 칸은 &lt;5로 숨겼다` : ""} · 지역×연령 교차표는 만들지 않는다</p>`;
    renderOps();
  }

  /** 운영 점검 탭: 개발·점검용 숫자. 대시보드에서 옮겨 온 것이고 값과 계산은 그대로다. */
  function renderOps() {
    const v = stats.visits;
    const f = stats.first_audio_ms;
    const t = stats.totals;
    const nameOf = nameIndex(stats);
    $("ops-stats").innerHTML =
      stat("관람 기록", `${v.total}건`, `종료 기록 ${v.ended}건 · 없음 ${v.no_visit_end}건 · 길이 중앙값 ${seconds(v.duration_s.median) || "N/A"}`) +
      stat("작품 사실을 조회한 질문", `${t.questions}건`,
           `말한 턴 중 ${ratio(t.questions, t.speech_turns)} · 조회 없이 답한 턴은 세지 않는다`) +
      stat("작품 미정 질문", `${t.questions_unassigned}건`, `인식 실패 ${t.artwork_unknown}건`) +
      stat("첫 소리까지", secondsLabel(f.median),
           `중앙값 · 느린 경우(p90) ${secondsLabel(f.p90)} · 못 잰 것 ${f.unmeasured}건`);

    $("ops-artworks").innerHTML = artworks().map((r) => {
      const share = interestShare(r.entry);
      const pct = percent(share.part, share.whole);
      const bar = pct === null ? `<span class="muted">N/A</span>` :
        `<div class="bar"><div class="track"><div class="fill" style="width:${pct}%"></div></div>
         <span class="xs">${ratio(share.part, share.whole)}</span></div>`;
      return `<tr>
        <td class="title">${r.entry.artwork_id ? nameHtml(r.name, "stack") : `<div class="name none">${esc(r.title)}</div>`}${
          r.onView ? "" : `<div class="xs muted">(꺼짐)</div>`}
          ${r.entry.artwork_id ? `<div class="mono xs muted">${esc(r.artworkId)}</div>` : ""}</td>
        <td class="num">${r.identifies}</td><td class="num">${r.dwells}</td><td class="num">${r.revisits}</td>
        <td class="num">${r.openEnded ? `${r.recognized} <small class="muted">(하한)</small>` : r.recognized}</td>
        <td class="num">${r.questions}</td><td>${bar}</td>
        <td class="num${r.noSource ? " alert" : ""}">${r.noSource}</td>
        <td class="num">${r.comparisons}</td><td class="num">${r.tokens}</td></tr>`;
    }).join("");

    // 칩은 좁아서 한국어 제목만 보이고 "제목 · 작가"는 마우스 설명(title)에 둔다.
    const short = (id) => nameHtml(nameOf(id), "short");
    const allSequences = stats.sequences || [];
    const sequences = allSequences.slice(0, MAX_SEQUENCES).map((s) =>
      `<div class="chips">${s.path.map((id, i) => (i ? `<span>→</span>` : "") + htmlChips([short(id)])).join("")}</div>`).join("") +
      (allSequences.length > MAX_SEQUENCES ? `<p class="xs muted">외 ${allSequences.length - MAX_SEQUENCES}건</p>` : "");
    const allTransitions = (stats.transitions || []).map((x) => `${short(x.from)} → ${short(x.to)} ${esc(x.count)}`);
    const transitions = allTransitions.slice(0, MAX_TRANSITIONS);
    const moreTransitions = allTransitions.length - transitions.length;
    $("flow").innerHTML = `<h2>관람 흐름</h2>
      <p class="sub">관람 순서</p>${sequences || `<p class="xs muted">없음</p>`}
      <p class="sub" style="margin-top:16px">작품 간 전환</p>
      <div class="chips">${transitions.length ? htmlChips(transitions) : `<span class="muted">없음</span>`}${
        moreTransitions > 0 ? `<span class="muted">외 ${moreTransitions}개</span>` : ""}</div>`;

    const tiles = (counts, names) => Object.entries(counts || {}).map(([k, n]) =>
      `<div class="tile"><dt>${esc(name(names, k))}</dt><dd>${n}회</dd></div>`).join("");
    $("health").innerHTML = `<h2>연결 상태</h2>
      <dl class="tiles">${tiles(stats.quality, QUALITY_NAMES) || `<p class="xs muted">기록 없음</p>`}</dl>
      <p class="sub" style="margin-top:16px">종료 이유</p>
      <dl class="tiles">${tiles(stats.end_reasons, END_REASON_NAMES) || `<p class="xs muted">기록 없음</p>`}</dl>
      <p class="details">읽은 파일 ${esc((stats.range.files || []).join(", ") || "없음")} · ${esc(stats.range.attribution)}</p>`;
  }

  function artworks() {
    return artworkRows(stats).map((row, i) => ({ ...row, entry: stats.artworks[i] }));
  }

  function renderFocusStats() {
    const root = $("focus-stats");
    if (!root) return;
    const focus = stats.question_focus;
    if (!focus) { root.innerHTML = ""; return; }
    const table = (head, rows) => !rows.length ? '<p class="xs muted">기록 없음</p>' :
      `<div class="table-scroll"><table><thead><tr>${head.map((x) => `<th>${esc(x)}</th>`).join("")}
      </tr></thead><tbody>${rows.map((row) => `<tr>${row.map((x) =>
        `<td>${x && x.html !== undefined ? x.html : esc(x ?? "—")}</td>`).join("")}</tr>`)
      .join("")}</tbody></table></div>`;
    // 라벨과 공통 분류(L1) 대상에는 설명을 붙인다. 작품별 세부 대상은 ID 그대로 둔다.
    // 작품 칸은 좁아서 한국어 제목만 보이고 작가는 마우스 설명(title)에 둔다.
    const nameOf = nameIndex(stats);
    const aw = (id) => ({ html: nameHtml(nameOf(id), "short") });
    const lab = (label) => ({ html: tip("label", label, label) });
    const tgt = (target, text) => ({ html: tip("focus", target, text ?? target) });
    const cards = [
      ["작품별 세부 대상", ["작품", "대상", "질문"], focus.artwork_focus.map((r) => [aw(r.artwork_id), tgt(r.focus), r.questions])],
      ["작품별 미답", ["작품", "미답"], focus.artwork_gaps.map((r) => [aw(r.artwork_id), r.questions])],
      ["의도와 대상", ["작품", "라벨", "대상", "질문"], focus.label_focus.map((r) => [aw(r.artwork_id), lab(r.label), tgt(r.focus), r.questions])],
      ["해설 방식과 질문 라벨", ["방식", "라벨", "질문"], focus.guide_style_labels.map((r) => [r.guide_style, lab(r.label), r.questions])],
      ...[["연령대별 질문 관람", focus.age_question_rates],
        ["언어별 근거 부족 관람", focus.language_evidence_gap_rates],
        ["비교 문화권별 후속 질문", focus.region_followup_rates]]
        .map(([title, entries]) => [title, ["설정", "해당", "대상"], entries.map((r) => [r.value, r.numerator, r.n])]),
    ];
    // 라벨마다 접는 줄 하나. 처음에는 질문이 가장 많은 라벨만 펼친다(labelFolds). 숫자와 가림은 서버 값 그대로다.
    const rowsOf = (entries) => entries.map((r) =>
      [aw(r.artwork_id), tgt(r.focus, r.focus_name || r.focus), r.total, r.unanswered, r.indeterminate]);
    const head = ["작품", "대상", "전체", "미답", "판정 불가"];
    const folds = labelFolds(stats).map((f) => {
      const summary = `${tip("label", f.label, f.name)} ▸ ${esc(f.detail)}`;
      const body = f.empty ? '<p class="xs muted">기록 없음</p>' : table(head, rowsOf(f.head)) + (f.rest.length
        ? `<details class="more"><summary>더 보기 (${f.rest.length}개)</summary>${table(head, rowsOf(f.rest))}</details>` : "");
      return `<details class="fold${f.empty ? " empty" : ""}"${f.open ? " open" : ""}>
        <summary>${summary}</summary><div class="fold-body">${body}</div></details>`;
    }).join("");
    root.innerHTML = `<div class="focus-section">
      <h2>질문 라벨별 상위 대상</h2>
      <p class="details">${esc(focus.note)} · 분류 누락 ${esc(focus.unclassified_turns)}턴. &lt;5는 소수 건수, —는 숨긴 값을 추정할 수 있어 함께 가린 값입니다.
        줄의 "상위 대상 질문"은 표에 정확히 보이는 칸만 더한 값이고, 숨긴 칸이 있으면 "최소"로 적습니다.</p>
      <div class="folds">${folds}</div>
      <details class="fold detail-group"><summary>자세한 집계</summary><div class="fold-body">
        <h3>별도 집계한 기타 대상</h3>
        ${table(["라벨", "주제", "질문", "라벨 미답 합계"], focus.other_by_label.flatMap((r) =>
          [[lab(r.label), "전체 기타 대상", null, r.unanswered],
            ...r.topics.map((t) => [lab(r.label), t.topic, t.count, null]),
            ...(r.remaining ? [[lab(r.label), "기타", r.remaining, null]] : [])]))}
        ${cards.map(([title, head, rows]) => `<details class="more"><summary>${esc(title)}</summary>${table(head, rows)}</details>`).join("")}
        <button id="download-focus" class="secondary" type="button">질문 대상 집계 JSON 저장</button>
      </div></details></div>`;
    $("download-focus").addEventListener("click", () => {
      const report = { source_kind: stats.source_kind, range: stats.range, question_focus: focus };
      const url = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2)], { type: "application/json" }));
      const link = document.createElement("a");
      link.href = url;
      link.download = "visitor-question-focus.json";
      link.click();
      URL.revokeObjectURL(url);
    });
  }

  function renderLabels() {
    if (!stats) return;
    const names = labelNames(stats);
    const groups = stats.totals.groups || {};
    const total = stats.totals.questions;
    $("groups-title").textContent = `작품 사실을 조회한 질문의 종류 (전체 ${total}건)`;
    $("groupbar").innerHTML = Object.keys(GROUP_NAMES).map((key) =>
      `<div class="tone-${key}" style="width:${total ? ((groups[key] || 0) / total) * 100 : 0}%"></div>`).join("");
    $("groups").innerHTML = Object.keys(GROUP_NAMES).map((key) => {
      const pct = percent(groups[key] || 0, total);
      return `<div class="group"><span class="dot tone-${key}"></span><div><div>${tip("group", key)}</div>
        <div class="n">${groups[key] || 0}건 <small>${pct === null ? "N/A" : `(${pct}%)`}</small></div></div></div>`;
    }).join("");
    const unclassified = total ? (groups.unclassified || 0) / total : 0;
    $("label-notice").innerHTML = unclassified >= UNCLASSIFIED_ALERT
      ? `<div class="notice">질문의 ${percent(groups.unclassified, total)}%가 분류되지 않았습니다. 분류 기준 점검이 필요합니다.</div>` : "";
    $("label-head").innerHTML = `<tr><th>작품</th>${
      names.map((n) => `<th class="c">${tip("label", n, n)}</th>`).join("")}<th class="c">합</th></tr>`;
    $("label-rows").innerHTML = labelRows(stats, names).map((r) => `<tr>
      <td class="title">${r.artworkId.startsWith("(") ? `<div class="name none">${esc(r.title)}</div>` : nameHtml(r.name, "stack")}</td>
      ${r.counts.map((n) => `<td class="${n ? "cellN" : "cell0"}">${n || "·"}</td>`).join("")}
      <td class="cellN">${r.questions}</td></tr>`).join("");
  }

  function renderTop() {
    if (!stats) return;
    const focus = stats.question_focus;
    const cards = topCards(stats);
    const n = (value) => esc(value === "—" ? value : `${value}건`);
    $("top-note").textContent = focus ? `${focus.note} · 라벨×대상 조합을 질문 수가 많은 순으로, 같으면 보이는 미답 수가`
      + " 많은 순으로 보여 줍니다. <5는 소수 건수, —는 다른 표와 맞춰 보면 숨긴 값을 알 수 있어 함께 가린 값입니다."
      + " 합계는 대상이 정해진 질문만 세고(기타 대상 제외), 5건 미만 칸이 있으면 숨기고 정확히 보이는 칸이 있으면 그 합을 '최소'로 적습니다." : "";
    $("top-cards").innerHTML = cards.map((c) => `<div class="card pad top-card">
        <h2>${esc(c.name.title)}</h2>${c.name.artist ? `<div class="xs muted">${esc(c.name.artist)}</div>` : ""}
        <p class="xs muted" style="margin-top:8px">작품 질문 ${c.questions === "—" && c.questionsMin !== null
          && c.questionsMin > 0 ? `— (최소 ${esc(c.questionsMin)}건)` : n(c.questions)} · 미답 ${n(c.unanswered)}</p>
        <ol class="top">${c.top.map((r) => `<li>${tip("label", r.label, r.labelName)} · ${tip("focus", r.focus, r.focusName)}
          — <b>${n(r.total)}</b> <small class="muted">미답 ${esc(r.unanswered)}</small></li>`).join("")}</ol></div>`).join("")
      || `<p class="xs muted">분류된 작품 질문이 없습니다.</p>`;
  }

  function renderOnView(body) {
    artworksBody = body;
    $("onview-note").textContent = body.note;
    const query = $("onview-search").value.trim().toLowerCase();
    const list = body.artworks.filter((a) => `${a.artwork_id} ${a.title_ko} ${a.artist} ${a.title_en}`
      .toLowerCase().includes(query));
    const onCount = body.artworks.filter((a) => a.on_view).length;
    $("count-on").textContent = `켜짐 ${onCount}`;
    $("count-off").textContent = `꺼짐 ${body.artworks.length - onCount}`;
    $("onview-rows").innerHTML = list.map((a) => { const n = artworkName(a.artwork_id, a); return `<li class="${a.on_view ? "" : "off"}">
      <div class="info"><div class="name">${esc(n.title)}</div><div class="xs muted">${esc(n.artist)}${n.artist ? " · " : ""}<span class="mono">${esc(a.artwork_id)}</span></div></div>
      <span class="state">${a.on_view ? "운영 중" : "꺼짐"}</span>
      <button class="switch" role="switch" aria-checked="${a.on_view}" data-id="${esc(a.artwork_id)}"
        aria-label="${esc(n.text)} ${a.on_view ? "끄기" : "켜기"}"></button></li>`; }).join("");
    $("onview-rows").querySelectorAll("button").forEach((button) => {
      button.addEventListener("click", async () => {
        button.disabled = true;
        try {
          renderOnView(await setOnView(button.dataset.id, button.getAttribute("aria-checked") !== "true"));
        } catch (error) {
          $("onview-note").textContent = String(error);
          button.disabled = false;
        }
        // 목록을 innerHTML로 다시 그리면 포커스가 body로 빠진다. 같은 작품의 스위치로 돌려준다(키보드로 이어서 쓰게).
        const again = [...$("onview-rows").querySelectorAll("button.switch")].find((b) => b.dataset.id === button.dataset.id);
        if (again) again.focus();
      });
    });
  }

  async function refresh() {
    $("status").textContent = "불러오는 중…";
    try {
      stats = await loadStats({
        fromDay: $("from").value, toDay: $("to").value, sourceKind: $("kind").value,
      });
      renderDashboard();
      renderLabels();
      renderFocusStats();
      renderTop();
      $("status").textContent = `자료 종류: ${stats.source_kind}`;
    } catch (error) {
      $("status").textContent = String(error);
    }
  }

  function showTab(tab) {
    ["dashboard", "labels", "top", "ops"].forEach((key) => {
      $(`tab-${key}`).hidden = key !== tab;
      $(`nav-${key}`).classList.toggle("on", key === tab);
    });
  }

  /**
   * 작품 켜기/끄기 창. 머리글의 톱니 단추로 연다(탭에서 옮겼다. 목록·API 호출·오류 표시는 그대로).
   * showModal이라 Esc로 닫히고 뒤 화면은 눌리지 않는다. 닫기 단추, 창 밖(배경) 클릭으로도 닫는다.
   * 닫히면 포커스를 톱니 단추로 돌려준다.
   */
  function bindOnViewDialog() {
    const dialog = $("onview-dialog");
    const opener = $("onview-open");
    opener.addEventListener("click", () => {
      dialog.showModal();
      $("onview-search").focus();
    });
    $("onview-close").addEventListener("click", () => dialog.close());
    // 창 안쪽은 .dialog-body가 꽉 채우므로, dialog 자체가 눌린 것은 배경(::backdrop)을 누른 것이다.
    dialog.addEventListener("click", (event) => { if (event.target === dialog) dialog.close(); });
    dialog.addEventListener("close", () => { hideTip(); opener.focus(); });
  }

  /** 밝은/어두운 테마. admin.html 머리의 짧은 스크립트가 처음 그리기 전에 같은 값을 붙여 깜빡임을 막는다. */
  function applyTheme(theme) {
    if (theme === "light") document.documentElement.dataset.theme = "light";
    else delete document.documentElement.dataset.theme;
    const button = $("theme-toggle");
    // 이름은 늘 "밝은 테마"로 두고 켜짐은 aria-pressed로 알린다(눌린 단추는 CSS가 표시를 바꾼다).
    button.setAttribute("aria-pressed", String(theme === "light"));
  }

  function bindTheme() {
    applyTheme(storedTheme(window.localStorage));
    $("theme-toggle").addEventListener("click", () => {
      const next = document.documentElement.dataset.theme === "light" ? "dark" : "light";
      try { window.localStorage.setItem(THEME_KEY, next); } catch { /* 저장이 막혀도 이번 화면에는 적용한다 */ }
      applyTheme(next);
    });
  }

  window.addEventListener("DOMContentLoaded", async () => {
    bindTheme();
    $("from").value = $("to").value = localDay(today);
    $("nav-dashboard").addEventListener("click", () => showTab("dashboard"));
    $("nav-labels").addEventListener("click", () => showTab("labels"));
    $("nav-top").addEventListener("click", () => showTab("top"));
    $("nav-ops").addEventListener("click", () => showTab("ops"));
    bindOnViewDialog();
    bindTips();
    $("reload").addEventListener("click", refresh);
    $("onview-search").addEventListener("input", () => artworksBody && renderOnView(artworksBody));
    showTab("dashboard");
    await refresh();
    try {
      renderOnView(await loadArtworks());
    } catch (error) {
      $("onview-note").textContent = String(error);
    }
  });
}
