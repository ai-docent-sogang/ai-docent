// 운영 화면(static/admin.js)의 순수 함수 검사. 담당: FE1.
//
// 실행: node tests/test_admin_view.mjs
//
// DOM을 흉내내지 않는다. admin.js는 document가 없으면 DOM 부분을 아예 건너뛰므로
// 가져오기만 해도 순수 함수를 쓸 수 있다. fetch는 가짜를 인자로 넣는다.

import assert from "node:assert";

const admin = await import(new URL("../static/admin.js", import.meta.url));

const LABELS = ["fact", "artist", "meaning", "context", "technique", "comparison",
                "navigation", "request", "other", "unknown"];

function stats() {
  return {
    source_kind: "team_rehearsal",
    range: { from: "2026-11-19", to: "2026-11-19", files: ["visits-20261119.jsonl"],
             attribution: "visit_start의 시각이 든 날의 관람으로 센다" },
    visits: { total: 2, ended: 1, no_visit_end: 1,
              duration_s: { n: 1, median: 90, mean: 90, total: 90 } },
    artworks: [{
      artwork_id: "KHD_SSIREUM", title_en: "Wrestling", on_view: true,
      identifies: 3, dwells: 2, revisit_dwells: 1,
      recognized_s: { n: 2, median: 35, mean: 35, total: 70, open_ended: 1 },
      questions: 5,
      labels: { fact: 2, artist: 1, meaning: 0, context: 0, technique: 0, comparison: 0,
                navigation: 1, request: 1, other: 0, unknown: 0 },
      groups: { interest: 3, control: 2, unclassified: 0 },
      outcomes: { answered: 4, no_source: 1, out_of_scope: 0, unknown: 0 },
      comparisons: 1,
      tokens: { input_audio: 10, input_image: 20, input_text: 30, output_audio: 40, total: 100 },
    }],
    totals: {
      questions: 5, labels: { ...LABELS.reduce((o, n) => ({ ...o, [n]: 0 }), {}), fact: 2, artist: 1,
                              navigation: 1, request: 1 },
      groups: { interest: 3, control: 2, unclassified: 0 },
      outcomes: { answered: 4, no_source: 1, out_of_scope: 0, unknown: 0 },
      questions_unassigned: 0, speech_turns: 0, artwork_unknown: 2,
    },
    transitions: [{ from: "KHD_SSIREUM", to: "JS_INWANG", count: 1 }],
    sequences: [{ visit: "3f2a9c01", path: ["KHD_SSIREUM", "JS_INWANG"] }],
    first_audio_ms: { n: 4, median: 1800, p90: 2400, unmeasured: 1, note: "약 1초 작다" },
    quality: { interrupted: 1 }, end_reasons: { visit_ended: 1 },
    artworks_without_records: ["LA_DOGS"], warnings: [], note: "visit은 폰 연결 1회다",
  };
}

// 1. 비율은 분자·분모를 그대로 쓰고 분모가 0이면 만들지 않는다
assert.equal(admin.ratio(3, 5), "3/5 (60%)");
assert.equal(admin.ratio(0, 7), "0/7 (0%)");
assert.equal(admin.ratio(0, 0), "N/A", "분모가 0이면 비율을 만들지 않는다");
assert.equal(admin.ratio(5, 0), "N/A");

assert.equal(admin.percent(3, 5), 60);
assert.equal(admin.percent(0, 7), 0);
assert.equal(admin.percent(5, 0), null, "분모가 0이면 막대를 그리지 않는다");

// 2. 초 표기
assert.equal(admin.seconds(45), "45초");
assert.equal(admin.seconds(90), "1분 30초");
assert.equal(admin.seconds(null), "", "값이 없으면 빈 칸이다");

// 3. 작품 관심 분포는 navigation·request를 분모에서 뺀다
const entry = stats().artworks[0];
assert.deepEqual(admin.interestShare(entry), { part: 3, whole: 3 }, "질문 5건 중 제어 2건을 뺀 3건이 분모");
assert.deepEqual(admin.interestShare({ questions: 6, groups: { interest: 3, control: 2, unclassified: 1 } }),
  { part: 3, whole: 4 }, "분류 실패는 분모에 남고 제어만 빠진다");
assert.equal(admin.ratio(admin.interestShare({ questions: 2, groups: { control: 2 } }).part,
  admin.interestShare({ questions: 2, groups: { control: 2 } }).whole), "N/A", "제어 질문뿐이면 N/A");
const rows = admin.artworkRows(stats());
assert.equal(rows[0].interest, "3/3 (100%)", "관심 질문 3건 / 제어를 뺀 질문 3건");
assert.equal(rows[0].recognized, "1분 10초");
assert.equal(rows[0].openEnded, 1, "하한값 구간 수를 들고 간다");
assert.equal(rows[0].noSource, 1);
assert.equal(rows[0].title, "Wrestling", "제목은 응답의 title_en만 쓴다");

// 4. 꺼진 작품은 표에서 표시된다
const off = stats();
off.artworks[0].on_view = false;
assert.equal(admin.artworkRows(off)[0].onView, false);

// 5. 라벨 이름을 화면에 박아 두지 않고 응답에서 꺼낸다
assert.deepEqual(admin.labelNames(stats()), LABELS);

// 6. 라벨 탭은 같은 응답을 다시 쓴다 (서버를 또 부르지 않는다)
let calls = 0;
const fakeFetch = async () => {
  calls += 1;
  return { ok: true, json: async () => stats() };
};
const loaded = await admin.loadStats({ fromDay: "2026-11-19", toDay: "2026-11-19",
                                     sourceKind: "team_rehearsal" }, fakeFetch);
assert.equal(calls, 1, "집계는 한 번만 받아 온다");
const labelled = admin.labelRows(loaded, admin.labelNames(loaded));
assert.equal(calls, 1, "라벨 표를 만들 때 서버를 다시 부르지 않는다");
assert.deepEqual(labelled[0].counts, [2, 1, 0, 0, 0, 0, 1, 1, 0, 0]);
assert.equal(labelled[0].questions, 5);

// 7. 쿼리에 기간과 자료 종류를 담는다
let seen = "";
await admin.loadStats({ fromDay: "2026-11-01", toDay: "2026-11-02", sourceKind: "mock" },
                    async (url) => { seen = url; return { ok: true, json: async () => stats() }; });
assert.ok(seen.includes("from_day=2026-11-01") && seen.includes("to_day=2026-11-02")
          && seen.includes("source_kind=mock"), seen);

// 8. 실패하면 알아볼 수 있게 던진다
await assert.rejects(
  () => admin.loadStats({ fromDay: "x", toDay: "x", sourceKind: "mock" },
                      async () => ({ ok: false, status: 400 })),
  /400/);

// 9. 켜고 끄기는 POST로 보내고 본문에 on_view를 담는다
let sent = null;
const body = await admin.setOnView("KHD_SEODANG", false, async (url, init) => {
  sent = { url, init };
  return { ok: true, json: async () => ({ changed: true, artworks: [], off: ["KHD_SEODANG"] }) };
});
assert.equal(sent.init.method, "POST");
assert.deepEqual(JSON.parse(sent.init.body), { on_view: false });
assert.ok(sent.url.endsWith("/api/admin/artworks/KHD_SEODANG/on_view"), sent.url);
assert.deepEqual(body.off, ["KHD_SEODANG"], "응답의 목록으로 화면을 다시 그린다");

// 10. 덩이 이름 셋을 들고 있다
assert.deepEqual(Object.keys(admin.GROUP_NAMES), ["interest", "control", "unclassified"]);

// 11. 기본 날짜는 UTC가 아니라 로컬 날짜다(한국 00~09시에 어제가 나오던 버그)
assert.equal(admin.localDay(new Date(2026, 10, 20, 0, 30)), "2026-11-20", "로컬 00:30은 그날이다");
assert.equal(admin.localDay(new Date(2026, 10, 20, 23, 59)), "2026-11-20");
assert.equal(admin.localDay(new Date(2026, 0, 5, 9, 0)), "2026-01-05", "월·일은 0을 채운다");

// 12. 관람객 구성: 지역별·연령별 합계만, 숨긴 칸은 <5, 0건 칸은 빼고, 이름표를 붙인다
const withProfiles = {
  visits: { total: 9 },
  profiles: {
    region: {
      "north-america": { visits: 0, speech_turns: 0, questions: 0 },
      japan: { visits: 6, speech_turns: 12, questions: 6 },
      europe: { visits: null, speech_turns: null, questions: null, suppressed: true },
      unset: { visits: 2, speech_turns: 0, questions: 0 },
      unrecorded: { visits: 1, speech_turns: 3, questions: 1 },
    },
    age_group: { "60+": { visits: 6, speech_turns: 12, questions: 6 } },
    small_cell: 5, note: "화면 선택값이다",
  },
};
const regionRows = admin.profileRows(withProfiles, "region");
assert.deepEqual(regionRows.map((r) => r.key), ["japan", "europe", "unset", "unrecorded"], "0건 칸은 뺀다");
assert.deepEqual(regionRows[0], { key: "japan", name: "일본", visits: "6", questions: "6/12 (50%)", pct: 67 });
assert.equal(regionRows[1].visits, "<5", "숨긴 칸은 <5");
assert.equal(regionRows[1].questions, "<5");
assert.equal(regionRows[1].pct, null, "숨긴 칸은 막대를 그리지 않는다");
assert.equal(regionRows[2].name, "선택 없음");
assert.equal(regionRows[2].questions, "N/A", "말한 턴이 0이면 N/A");
assert.equal(regionRows[3].name, "기록 이전");
assert.equal(admin.profileRows(withProfiles, "age_group")[0].name, "60+", "연령은 값 그대로 보인다");
assert.deepEqual(admin.profileRows({ visits: { total: 0 } }, "region"), [], "profiles가 없어도 깨지지 않는다");
assert.equal(admin.count(0), "0");
assert.equal(admin.count(null), "<5");

// 13. 작품별 질문 Top 3: 서버가 정한 순서를 그대로 쓰고 이름만 붙인다. 숨긴 값(null)은 —
const withTop = stats();
withTop.question_focus = { note: "앱 이용자 기준, n=9", artwork_top: [
  { artwork_id: "KHD_SSIREUM", questions: null, questions_min: 12, unanswered: 5, top: [
    { label: "meaning", focus: "wrestlers", focus_name: "두 씨름꾼", total: 12, unanswered: 5, indeterminate: 0 },
    { label: "context", focus: "whole", focus_name: "whole", total: "<5", unanswered: null, indeterminate: null },
  ] },
  { artwork_id: "JS_INWANG", questions: "<5", unanswered: 0, top: [] },
] };
const top = admin.topCards(withTop);
assert.deepEqual(top.map((c) => c.artworkId), ["KHD_SSIREUM", "JS_INWANG"], "서버 순서 그대로");
assert.equal(top[0].title, "Wrestling", "제목은 응답의 title_en");
assert.equal(top[1].title, "JS_INWANG", "제목이 없으면 ID");
assert.equal(top[0].questions, "—", "숨긴 합계는 —");
assert.equal(top[0].unanswered, "5");
assert.equal(top[0].questionsMin, 12, "숨긴 합계는 보이는 칸의 합을 하한으로 든다");
assert.equal(top[1].questionsMin, null);
assert.equal(top[0].top[0].text, "의미 · 두 씨름꾼 — 12건");
assert.equal(top[0].top[1].text, "배경 · 작품 전체 — <5건", "공통 분류 대상은 한국어 이름");
assert.equal(top[0].top[1].unanswered, "—");
assert.deepEqual(top[1].top, [], "조합이 없으면 빈 목록");
assert.deepEqual(admin.topCards(stats()), [], "question_focus가 없어도 깨지지 않는다");

// 14. 설명: 이름·설명·예시 질문을 함께 든다. 표에 없는 값은 이름만 돌려준다
for (const [kind, key] of [["label", "fact"], ["group", "control"], ["focus", "seal"]]) {
  const help = admin.helpFor(kind, key);
  assert.ok(help.name && help.desc && help.example, `${kind}:${key}`);
}
assert.equal(admin.helpFor("group", "interest").name, admin.GROUP_NAMES.interest);
assert.deepEqual(admin.helpFor("focus", "chima_rock"), { name: "chima_rock" }, "작품별 세부 대상은 설명 없음");

// 15. 늘 같은 주의 문구(첫 소리 측정·visit 정의)는 대시보드 위에 띄우지 않는다
const source = await (await import("node:fs/promises")).readFile(new URL("../static/admin.js", import.meta.url), "utf8");
assert.ok(!/\[f\.note, stats\.note\]/.test(source) && !source.includes("${esc(f.note)}"), "고정 주의 문구를 그리지 않는다");

// 16. 대시보드 요약: 많이 본 작품은 인식한 관람 수(visits_with_dwell) 순, 같으면 질문이 많은 순
const viewedStats = { source_kind: "mock", artworks: [
  { artwork_id: "A", title_en: "Alpha", visits_with_dwell: 7, identifies: 30, questions: 1 },
  { artwork_id: "B", title_en: "Beta", visits_with_dwell: 9, identifies: 9, questions: 0 },
  { artwork_id: "C", title_en: "Gamma", visits_with_dwell: 7, identifies: 7, questions: 4 },
  { artwork_id: "D", title_en: "Delta", visits_with_dwell: 2, questions: 9 },
  { artwork_id: "", visits_with_dwell: 50, questions: 3 },
  { artwork_id: "E", title_en: "Eps", visits_with_dwell: 0, questions: 9 },
] };
assert.deepEqual(admin.mostViewed(viewedStats).map((r) => r.artworkId), ["B", "C", "A"],
  "인식 보고 수가 아니라 관람 수로, 같으면 질문 많은 순, 작품 미정·0건은 뺀다");
assert.equal(admin.mostViewed(viewedStats)[0].visits, 9);
const visitorViewed = admin.mostViewed({ ...viewedStats, source_kind: "visitor",
  artworks: [{ artwork_id: "D", visits_with_dwell: 2, questions: 9 }, { artwork_id: "F", visits_with_dwell: 3, questions: 1 },
             { artwork_id: "G", visits_with_dwell: 5, questions: 0 }] });
assert.deepEqual(visitorViewed.map((r) => [r.artworkId, r.visits]), [["G", 5], ["F", 3], ["D", 2]],
  "작품별 현황 표처럼 가리지 않는다(구간−재방문으로 표에서 계산되므로 여기서만 가려도 소용없다)");
assert.deepEqual(admin.mostViewed({ artworks: [] }), []);

// 17. 답하지 못한 질문 Top 3: 보이는 정수 미답만 줄 세우고, 숨긴 값(<5, null)은 넣지 않는다
const gapStats = { artworks: [{ artwork_id: "KHD_SSIREUM", title_en: "Wrestling" }], question_focus: {
  top_by_label: {
    meaning: [
      { artwork_id: "KHD_SSIREUM", focus: "wrestlers", focus_name: "두 씨름꾼", total: 12, unanswered: 6, indeterminate: 0 },
      { artwork_id: "JS_INWANG", focus: "chima_rock", focus_name: "치마바위", total: 20, unanswered: null, indeterminate: null },
      { artwork_id: "JS_INWANG", focus: "whole", focus_name: "whole", total: 8, unanswered: "<5", indeterminate: 0 },
    ],
    fact: [
      { artwork_id: "JS_INWANG", focus: "whole", focus_name: "whole", total: 9, unanswered: 6, indeterminate: 0 },
      { artwork_id: "LA_DOGS", focus: "dog", focus_name: "개", total: 5, unanswered: 0, indeterminate: 5 },
    ],
  },
  artwork_top: [{ artwork_id: "KHD_SSIREUM", questions: 12, unanswered: 6, top: [
    { label: "meaning", focus: "wrestlers", focus_name: "두 씨름꾼", total: 12, unanswered: 6, indeterminate: 0 },
    { label: "context", focus: "whole", focus_name: "whole", total: 7, unanswered: 5, indeterminate: 2 },
  ] }],
} };
const gaps = admin.unansweredTop(gapStats);
assert.deepEqual(gaps.map((r) => [r.artworkId, r.label, r.focus, r.unanswered]),
  [["KHD_SSIREUM", "meaning", "wrestlers", 6], ["JS_INWANG", "fact", "whole", 6], ["KHD_SSIREUM", "context", "whole", 5]],
  "같은 칸은 한 번만, 미답이 같으면 질문 많은 순, null·<5·0은 빠진다");
assert.equal(gaps[0].text, "Wrestling · 의미 · 두 씨름꾼 — 미답 6건");
assert.equal(gaps[1].text, "JS_INWANG · 사실 · 작품 전체 — 미답 6건", "제목이 없으면 ID, 공통 대상은 한국어 이름");
assert.ok(!JSON.stringify(gaps).includes("text\":\"이 그림"), "질문 원문을 쓰지 않는다");
const allHidden = { question_focus: { top_by_label: { meaning: [
  { artwork_id: "X", focus: "whole", total: "<5", unanswered: "<5", indeterminate: null },
  { artwork_id: "Y", focus: "whole", total: 30, unanswered: null, indeterminate: null }] } } };
assert.deepEqual(admin.unansweredTop(allHidden), [], "보이는 미답이 없으면 빈 목록(화면은 '기록이 적어 표시하지 않음')");
assert.deepEqual(admin.unansweredTop(stats()), [], "question_focus가 없어도 깨지지 않는다");

// 18. 바로 볼 것: 기준을 넘은 것만 한 줄씩
assert.deepEqual(admin.alertLines(stats()), ["DB에 자료가 없어 '모른다'고 답한 질문 1건 (작품 1개) · 작품 표 '자료 없음' 열"]);
const calm = stats();
calm.artworks[0].outcomes.no_source = 0;
assert.deepEqual(admin.alertLines(calm), [], "기준을 넘은 것이 없으면 빈 목록(화면은 '특이 사항 없음')");
const noisy = { ...calm, warnings: ["깨진 줄", "start_bucket"],
  totals: { questions: 10, groups: { interest: 5, unclassified: 5 } } };
const noisyLines = admin.alertLines(noisy);
assert.equal(noisyLines.length, 2);
assert.ok(noisyLines[0].startsWith("분류 실패 50% (5/10)"), noisyLines[0]);
assert.ok(noisyLines[1].includes("2건"), noisyLines[1]);
assert.deepEqual(admin.alertLines({ ...calm, totals: { questions: 10, groups: { unclassified: 4 } } }), [],
  "기준(UNCLASSIFIED_ALERT) 아래는 알리지 않는다");

// 19. 라벨 접는 줄: 보이는 칸만 더하고, 숨긴 칸이 있으면 '최소', 모두 숨기면 —. 가장 많은 라벨 하나만 펼친다
const folds = admin.labelFolds(gapStats);
assert.deepEqual(folds.map((f) => f.label), admin.FOCUS_LABELS, "질문 대상 라벨 순서, 기록 없는 라벨도 줄이 있다");
const meaningFold = folds.find((f) => f.label === "meaning");
assert.equal(meaningFold.text, "의미 ▸ 상위 대상 질문 40건 · 가장 많은 대상: 두 씨름꾼(Wrestling, 12) · 미답 6",
  "한국어 제목이 없으면 영문 제목");
const factFold = folds.find((f) => f.label === "fact");
assert.equal(factFold.count, "14건");
assert.deepEqual(folds.filter((f) => f.open).map((f) => f.label), ["meaning"], "가장 많은 라벨 하나만 펼친다");
assert.ok(folds.find((f) => f.label === "artist").empty, "기록 없는 라벨은 비어 있다고 표시");
assert.equal(folds.find((f) => f.label === "artist").count, "0건");
assert.equal(folds.find((f) => f.label === "artist").text, "작가 ▸ 기록 없음", "빈 라벨은 흐림이 아니라 글로 알린다");
const hiddenFolds = admin.labelFolds({ question_focus: { top_by_label: {
  meaning: [{ artwork_id: "X", focus: "whole", total: 9, unanswered: null, indeterminate: null },
            { artwork_id: "Y", focus: "whole", total: "<5", unanswered: "<5", indeterminate: 0 }],
  fact: [{ artwork_id: "Z", focus: "whole", total: "<5", unanswered: "<5", indeterminate: null }] } } });
const hm = hiddenFolds.find((f) => f.label === "meaning");
assert.equal(hm.text, "의미 ▸ 상위 대상 질문 최소 9건 · 가장 많은 대상: 작품 전체(X, 9) · 미답 —",
  "숨긴 칸은 더하지 않고 '최소'로, 숨긴 미답은 —");
assert.equal(hiddenFolds.find((f) => f.label === "fact").text,
  "사실 ▸ 상위 대상 질문 — · 가장 많은 대상: 표시하지 않음(모두 5건 미만)", "모두 숨긴 칸이면 합도 이름도 적지 않는다");
const many = admin.labelFolds({ question_focus: { top_by_label: { fact: Array.from({ length: 8 }, (_, i) =>
  ({ artwork_id: `A${i}`, focus: "whole", total: 20 - i, unanswered: 0, indeterminate: 0 })) } } })[0];
assert.equal(many.head.length, admin.FOCUS_FOLD_ROWS, "펼치면 상위 5줄");
assert.equal(many.rest.length, 3, "나머지는 '더 보기' 안에");

// 20. 테마: 기본은 어두운 원래 테마, 저장값이 light일 때만 밝은 테마
assert.equal(admin.storedTheme(null), "dark");
assert.equal(admin.storedTheme({ getItem: () => null }), "dark");
assert.equal(admin.storedTheme({ getItem: () => "light" }), "light");
assert.equal(admin.storedTheme({ getItem: () => { throw new Error("blocked"); } }), "dark", "저장소가 막혀도 기본 테마");

// 21. 작품 이름: 한국어 제목(CSV 그대로) · 작가(괄호 뺌). 없으면 영문 제목, 그다음 ID
assert.equal(admin.artistShort("겸재 정선(1676~1759)"), "겸재 정선", "생몰년 괄호를 뺀다");
assert.equal(admin.artistShort("김홍도(1745~1806?)"), "김홍도");
assert.equal(admin.artistShort("전 신사임당(1504~1551)"), "전 신사임당");
assert.equal(admin.artistShort("작자 미상"), "작자 미상");
assert.equal(admin.artistShort(undefined), "");
const inwang = { title_ko: "정선필 인왕제색도", title_en: "Inwang", artist: "겸재 정선(1676~1759)" };
assert.equal(admin.artworkName("JS_INWANG", inwang).text, "정선필 인왕제색도 · 겸재 정선");
assert.equal(admin.artworkName("LIM", { title_ko: "끝없이 펼쳐진 강과 산 (이인문 필 강산무진도)", artist: "이인문" }).title,
  "끝없이 펼쳐진 강과 산 (이인문 필 강산무진도)", "제목의 괄호는 그대로 둔다");
assert.equal(admin.artworkName("X", { title_en: "Wrestling", artist: "" }).text, "Wrestling", "한국어 제목이 없으면 영문 제목");
assert.equal(admin.artworkName("X", {}).text, "X", "제목이 모두 없으면 ID");
assert.equal(admin.artworkName("", undefined).title, "(작품 미정)");
const named = { artworks: [{ artwork_id: "JS_INWANG", title_en: "Inwang", visits_with_dwell: 3, questions: 2,
                             outcomes: { no_source: 1 } }],
                artwork_names: { JS_INWANG: inwang, LA_DOGS: { title_ko: "어미개와 강아지", artist: "이암(1499~?)" } } };
const nameOf = admin.nameIndex(named);
assert.equal(nameOf("LA_DOGS").text, "어미개와 강아지 · 이암", "기록 없는 작품도 artwork_names로 이름을 붙인다");
assert.equal(nameOf("NOPE").text, "NOPE");
assert.equal(admin.mostViewed(named)[0].title, "정선필 인왕제색도 · 겸재 정선", "요약도 한국어 제목 · 작가");
const namedRow = admin.artworkRows(named)[0];
assert.deepEqual([namedRow.visitsWithDwell, namedRow.questions, namedRow.noSource], [3, 2, 1],
  "대시보드 네 열: 본 관람 수·질문 수·자료 없음");
assert.equal(namedRow.name.artist, "겸재 정선");
assert.equal(admin.labelRows(named, [])[0].title, "정선필 인왕제색도");
// 이름은 모두 이스케이프한다
const evil = admin.artworkName("<x>", { title_ko: "<b>\"t\"</b>", artist: "a&b'(1)" });
assert.equal(admin.nameHtml(evil), '<span class="name">&lt;b&gt;&quot;t&quot;&lt;/b&gt;</span><span class="muted"> · a&amp;b&#39;</span>');
assert.equal(admin.nameHtml(evil, "short"),
  '<span class="aw-name" title="&lt;b&gt;&quot;t&quot;&lt;/b&gt; · a&amp;b&#39;">&lt;b&gt;&quot;t&quot;&lt;/b&gt;</span>');
assert.ok(!admin.nameHtml(evil, "stack").includes("<b>"), "표 칸도 이스케이프");
assert.equal(admin.nameHtml(admin.artworkName("X", { title_ko: "제목" }), "stack"), '<div class="name">제목</div>',
  "작가가 없으면 둘째 줄을 만들지 않는다");
assert.equal(admin.helpFor("column", "no_source").name, "자료 없음", "열 설명이 있다");
assert.ok(admin.helpFor("column", "no_source").desc.startsWith("DB에 답이 없어 '모른다'고 답한 질문 수(턴 단위)"));

// 22. 화면 구성: 작품 켜기/끄기 탭은 없고 톱니 단추가 여는 창(dialog)이 있다. 운영 점검 탭이 있다
const { readFileSync } = await import("node:fs");
const html = readFileSync(new URL("../static/admin.html", import.meta.url), "utf-8");
const js = readFileSync(new URL("../static/admin.js", import.meta.url), "utf-8");
assert.ok(!html.includes("nav-onview") && !html.includes("tab-onview"), "켜기/끄기 탭이 없다");
assert.ok(/<dialog id="onview-dialog"[^>]*aria-labelledby="onview-title"/.test(html), "켜기/끄기 창이 dialog다");
assert.ok(/id="onview-open"[^>]*aria-label="작품 켜기\/끄기 설정"/.test(html.replace(/\s+/g, " ")), "톱니 단추에 이름이 있다");
assert.ok(html.includes('id="onview-close"') && html.includes('id="onview-rows"'), "닫기 단추와 목록이 창 안에 있다");
assert.ok(js.includes("showModal()") && js.includes("opener.focus()"), "showModal로 열고 닫히면 톱니 단추로 포커스를 돌린다");
assert.ok(!html.includes("답 못한") && !js.includes("답 못한"), "표의 no_source 열은 '자료 없음'으로 부른다");
assert.ok(js.includes("자료가 부족했던 질문이 많은 곳") && js.includes("표의 '자료 없음'과 기준이 다름"),
  "요약 칸은 표와 기준이 다르다고 적는다");
assert.ok(/again\.focus\(\)/.test(js), "켜기/끄기 뒤 같은 스위치로 포커스를 돌려준다");
assert.ok(html.includes('id="nav-ops"') && html.includes('id="tab-ops"'), "운영 점검 탭이 있다");
for (const id of ["ops-stats", "ops-artworks", "flow", "health"]) {
  assert.ok(html.indexOf(`id="${id}"`) > html.indexOf('id="tab-ops"'), `${id}는 운영 점검 탭에 있다`);
}
for (const id of ["summary", "stats", "notices", "artworks", "unseen", "profiles"]) {
  const at = html.indexOf(`id="${id}"`);
  assert.ok(at > html.indexOf('id="tab-dashboard"') && at < html.indexOf('id="tab-ops"'), `${id}는 대시보드에 있다`);
}

console.log("admin.js 검사 통과 (비율·N/A, 초 표기, 관심 분포 분모, 라벨 탭 재호출 없음, 쿼리·POST 본문)");
