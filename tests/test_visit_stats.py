"""관람 기록 집계(server/visit_stats.py) 시험.

담당: FE1. 집계 규칙은 docs/FE1/FE1_관람분석_측정계획.md의 지표 사전을 따른다.

pytest로는 수집되지 않는다. 이렇게 돌린다:
    PYTHONPATH=. uv run python tests/test_visit_stats.py

서버도 Gemini도 부르지 않는다. JSONL을 직접 써 넣고 집계 결과만 본다.
"""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import tests.sandbox  # noqa: F401  실제 기록 폴더에 쓰지 않게 막는다

from server import visit_log, visit_stats  # noqa: E402

PASS = FAIL = 0


def check(name, ok, detail=""):
    global PASS, FAIL
    if ok:
        PASS += 1
        print(f"  통과 · {name}" + (f" — {detail}" if detail else ""))
    else:
        FAIL += 1
        print(f"  실패 · {name}" + (f" — {detail}" if detail else ""))


def write(folder, day, lines):
    """`visits-YYYYMMDD.jsonl`에 줄을 덧붙인다. 기록 코드를 거치지 않고 직접 쓴다."""
    path = Path(folder) / f"visits-{day}.jsonl"
    with path.open("a", encoding="utf-8") as f:
        for line in lines:
            f.write(json.dumps(line, ensure_ascii=False) + "\n")
    return path


def row(visit_id, t, event, source_kind="team_rehearsal", **fields):
    return {"visit_id": visit_id, "t": t, "source_kind": source_kind, "event": event, **fields}


def started(visit_id, bucket, **fields):
    return row(visit_id, 0.0, "visit_start", start_bucket=bucket, season_id="", gallery="",
               ui_lang="en", mode="handsfree", model="m", voice="Kore", **fields)


def question(visit_id, t, artwork_id, label, outcome="answered", first_audio_ms=1800, grounded=True):
    return row(visit_id, t, "question", artwork_id=artwork_id, channel="voice", label=label,
               outcome=outcome, grounded=grounded, first_audio_ms=first_audio_ms)


print("\n1. 자정을 넘긴 관람 하나를 두 파일에서 모아 한 건으로 센다")
with tempfile.TemporaryDirectory() as tmp:
    write(tmp, "20261118", [started("v1", "2026-11-18T23:50"),
                            row("v1", 60.0, "artwork_identified", artwork_id="A", via="function")])
    write(tmp, "20261119", [row("v1", 1200.0, "artwork_identified", artwork_id="B", via="function"),
                            row("v1", 1500.0, "visit_end", reason="visit_ended", duration_s=1500,
                                counts={"question": 0})])
    out = visit_stats.collect("2026-11-18", "2026-11-18", "team_rehearsal", folder=Path(tmp))
    check("관람 한 건으로 센다", out["visits"]["total"] == 1, str(out["visits"]))
    check("종료까지 이어 붙인다", out["visits"]["ended"] == 1 and out["visits"]["no_visit_end"] == 0)
    check("두 파일을 모두 읽는다", len(out["range"]["files"]) == 2, str(out["range"]["files"]))
    check("작품 둘이 나온다", {a["artwork_id"] for a in out["artworks"]} == {"A", "B"},
          str([a["artwork_id"] for a in out["artworks"]]))

    after = visit_stats.collect("2026-11-19", "2026-11-19", "team_rehearsal", folder=Path(tmp))
    check("시작한 날에만 귀속한다(다음 날 조회에는 없다)", after["visits"]["total"] == 0,
          str(after["visits"]))
    check("귀속 규칙을 응답에 적는다", "visit_start" in out["range"]["attribution"])

print("\n2. 인식 구간은 특정 작품 인식부터 다른 작품 인식까지다")
with tempfile.TemporaryDirectory() as tmp:
    write(tmp, "20261119", [
        started("v1", "2026-11-19T10:00"),
        row("v1", 10.0, "artwork_identified", artwork_id="A", via="function"),
        row("v1", 40.0, "artwork_identified", artwork_id="B", via="function"),
        row("v1", 60.0, "artwork_identified", artwork_id="A", via="function"),
        row("v1", 100.0, "visit_end", reason="visit_ended", duration_s=100, counts={}),
    ])
    out = visit_stats.collect("2026-11-19", "2026-11-19", "team_rehearsal", folder=Path(tmp))
    by = {a["artwork_id"]: a for a in out["artworks"]}
    check("구간 셋이 생긴다", by["A"]["dwells"] == 2 and by["B"]["dwells"] == 1, str(by.keys()))
    check("A는 30초와 40초를 합쳐 70초", by["A"]["recognized_s"]["total"] == 70.0,
          str(by["A"]["recognized_s"]))
    check("B는 20초", by["B"]["recognized_s"]["total"] == 20.0, str(by["B"]["recognized_s"]))
    check("마지막 구간은 visit_end까지다", by["A"]["recognized_s"]["n"] == 2)
    check("A 재방문 한 번", by["A"]["revisit_dwells"] == 1, str(by["A"]["revisit_dwells"]))
    check("전환 둘(A→B, B→A)", sorted((t["from"], t["to"]) for t in out["transitions"])
          == [("A", "B"), ("B", "A")], str(out["transitions"]))
    check("관람 순서를 남긴다", out["sequences"][0]["path"] == ["A", "B", "A"],
          str(out["sequences"]))

print("\n3. 같은 작품 재보고는 구간을 쪼개지 않고 unknown은 구간을 끊지 않는다")
with tempfile.TemporaryDirectory() as tmp:
    write(tmp, "20261119", [
        started("v1", "2026-11-19T10:00"),
        row("v1", 10.0, "artwork_identified", artwork_id="A", via="function"),
        row("v1", 20.0, "artwork_identified", artwork_id="A", via="function"),
        row("v1", 30.0, "artwork_unknown", via="function"),
        row("v1", 40.0, "artwork_identified", artwork_id="A", via="function"),
        row("v1", 70.0, "visit_end", reason="visit_ended", duration_s=70, counts={}),
    ])
    out = visit_stats.collect("2026-11-19", "2026-11-19", "team_rehearsal", folder=Path(tmp))
    only = out["artworks"][0]
    check("구간은 하나다", only["dwells"] == 1, str(only["dwells"]))
    check("길이는 10초부터 70초까지 60초", only["recognized_s"]["total"] == 60.0,
          str(only["recognized_s"]))
    check("인식 보고 횟수는 따로 센다", only["identifies"] == 3, str(only["identifies"]))
    check("unknown은 전체에서만 센다", out["totals"]["artwork_unknown"] == 1)
    check("전환은 없다", out["transitions"] == [], str(out["transitions"]))

print("\n4. 종료 기록이 없으면 마지막 줄까지로 보고 하한값으로 표시한다")
with tempfile.TemporaryDirectory() as tmp:
    write(tmp, "20261119", [
        started("v1", "2026-11-19T10:00"),
        row("v1", 10.0, "artwork_identified", artwork_id="A", via="function"),
        question("v1", 50.0, "A", "fact"),
    ])
    out = visit_stats.collect("2026-11-19", "2026-11-19", "team_rehearsal", folder=Path(tmp))
    only = out["artworks"][0]
    check("종료가 없다고 표시한다", out["visits"]["no_visit_end"] == 1, str(out["visits"]))
    check("마지막 줄까지 40초", only["recognized_s"]["total"] == 40.0, str(only["recognized_s"]))
    check("하한값 구간 수를 따로 센다", only["recognized_s"]["open_ended"] == 1,
          str(only["recognized_s"]))

print("\n5. 자료 종류가 섞여 있어도 요청한 쪽만 센다 (모의와 실측을 합산하지 않는다)")
with tempfile.TemporaryDirectory() as tmp:
    write(tmp, "20261119", [
        started("v1", "2026-11-19T10:00"),
        question("v1", 20.0, "A", "fact"),
        started("v2", "2026-11-19T11:00", source_kind="mock"),
        row("v2", 5.0, "question", source_kind="mock", artwork_id="A", channel="voice", grounded=True,
            label="fact", outcome="answered", first_audio_ms=100),
    ])
    real = visit_stats.collect("2026-11-19", "2026-11-19", "team_rehearsal", folder=Path(tmp))
    mock = visit_stats.collect("2026-11-19", "2026-11-19", "mock", folder=Path(tmp))
    check("실측만 센다", real["visits"]["total"] == 1 and real["totals"]["questions"] == 1,
          str(real["visits"]))
    check("모의만 센다", mock["visits"]["total"] == 1 and mock["totals"]["questions"] == 1,
          str(mock["visits"]))
    check("응답에 어느 자료인지 적는다", real["source_kind"] == "team_rehearsal")

print("\n6. 라벨 10개가 세 덩이로 모이고 앱 조작은 관심 분포에서 빠진다")
with tempfile.TemporaryDirectory() as tmp:
    write(tmp, "20261119", [
        started("v1", "2026-11-19T10:00"),
        row("v1", 5.0, "artwork_identified", artwork_id="A", via="function"),
        question("v1", 10.0, "A", "fact"),
        question("v1", 20.0, "A", "artist"),
        question("v1", 30.0, "A", "navigation"),
        question("v1", 40.0, "A", "request"),
        question("v1", 50.0, "A", "other"),
        question("v1", 60.0, "A", "unknown", outcome="unknown", first_audio_ms=-1),
        row("v1", 70.0, "visit_end", reason="visit_ended", duration_s=70, counts={}),
    ])
    out = visit_stats.collect("2026-11-19", "2026-11-19", "team_rehearsal", folder=Path(tmp))
    only = out["artworks"][0]
    check("관심 덩이는 둘(fact, artist)", only["groups"]["interest"] == 2, str(only["groups"]))
    check("앱 조작 덩이는 둘(navigation, request)", only["groups"]["control"] == 2,
          str(only["groups"]))
    check("분류 실패 덩이는 둘(other, unknown)", only["groups"]["unclassified"] == 2,
          str(only["groups"]))
    check("원라벨 10개를 그대로 남긴다", len(only["labels"]) == 10 and only["labels"]["artist"] == 1,
          str(only["labels"]))
    check("덩이 합이 질문 수와 같다", sum(only["groups"].values()) == only["questions"] == 6,
          str(only["groups"]))
    check("옛 기록의 questions_without_report는 더 없다", "questions_without_report" not in out["totals"])
    check("재지 못한 응답 시간을 평균에서 뺀다",
          out["first_audio_ms"]["n"] == 5 and out["first_audio_ms"]["unmeasured"] == 1,
          str(out["first_audio_ms"]))
    check("응답 시간에 체감보다 작다는 주의를 적는다", "1초" in out["first_audio_ms"]["note"])

print("\n7. 묶이지 않는 기록은 버리고 이유를 남긴다")
with tempfile.TemporaryDirectory() as tmp:
    write(tmp, "20261119", [
        row("orphan", 5.0, "question", artwork_id="A", channel="voice", label="fact",
            outcome="answered", first_audio_ms=900),
        started("v1", "2026-11-19T10:00"),
    ])
    out = visit_stats.collect("2026-11-19", "2026-11-19", "team_rehearsal", folder=Path(tmp))
    check("visit_start 없는 묶음은 세지 않는다", out["visits"]["total"] == 1, str(out["visits"]))
    check("버린 이유를 남긴다", any("visit_start" in w for w in out["warnings"]), str(out["warnings"]))
    check("그 질문은 집계에 들어가지 않는다", out["totals"]["questions"] == 0,
          str(out["totals"]["questions"]))
    check("기록이 없으면 분모가 0이고 비율을 만들지 않는다",
          out["first_audio_ms"]["median"] is None and out["visits"]["duration_s"]["n"] == 0,
          str(out["first_audio_ms"]))

print("\n8. 읽기만 한다 (보관 기간 정리를 부르지 않는다)")
with tempfile.TemporaryDirectory() as tmp:
    old = write(tmp, "20200101", [started("old", "2020-01-01T10:00")])
    new = write(tmp, "20261119", [started("v1", "2026-11-19T10:00")])
    visit_stats.collect("2026-11-19", "2026-11-19", "team_rehearsal", folder=Path(tmp))
    check("아주 오래된 파일도 지우지 않는다", old.exists() and new.exists(),
          str(sorted(p.name for p in Path(tmp).iterdir())))

print("\n8-2. p90은 최근접 순위다 (10의 배수에서 최댓값을 집지 않는다)")
for size, want in ((1, 1), (10, 9), (20, 18), (30, 27), (100, 90)):
    got = visit_stats._p90(list(range(1, size + 1)))
    check(f"표본 {size}의 p90은 {want}번째 값", got == want, f"{got}")
check("빈 표본은 None", visit_stats._p90([]) is None)

print("\n9. 잘못된 입력은 거부한다")
with tempfile.TemporaryDirectory() as tmp:
    for name, args in (("기간이 거꾸로면 거부한다", ("2026-11-19", "2026-11-18", "team_rehearsal")),
                       ("모르는 자료 종류는 거부한다", ("2026-11-19", "2026-11-19", "visitors")),
                       ("날짜 형식이 틀리면 거부한다", ("11/19", "11/19", "team_rehearsal"))):
        try:
            visit_stats.collect(*args, folder=Path(tmp))
        except ValueError as exc:
            check(name, True, str(exc)[:60])
        else:
            check(name, False, "거부하지 않았다")


print("\n11. 사실을 조회한 턴만 질문으로 센다")
with tempfile.TemporaryDirectory() as tmp:
    write(tmp, "20261119", [
        started("v1", "2026-11-19T10:00"),
        row("v1", 5.0, "artwork_identified", artwork_id="A", via="function"),
        question("v1", 10.0, "A", "fact"),
        question("v1", 20.0, "A", "unknown", outcome="unknown", grounded=False, first_audio_ms=700),
        row("v1", 30.0, "question", artwork_id="A", channel="voice", label="fact",
            outcome="answered", first_audio_ms=900),   # grounded 칸이 없는 옛 기록
    ])
    out = visit_stats.collect("2026-11-19", "2026-11-19", "team_rehearsal", folder=Path(tmp))
    check("말한 턴은 셋이다", out["totals"]["speech_turns"] == 3, str(out["totals"]))
    check("질문은 조회한 한 건뿐이다(칸이 없는 옛 기록은 세지 않는다)",
          out["totals"]["questions"] == 1 and out["artworks"][0]["questions"] == 1, str(out["totals"]))
    check("조회하지 않은 턴의 라벨은 집계에 들어가지 않는다", out["totals"]["labels"]["unknown"] == 0)
    check("응답 시간도 조회한 턴만 잰다", out["first_audio_ms"]["n"] == 1, str(out["first_audio_ms"]))


print("\n12. 관람 설명 문구가 지금 동작과 맞는다")
with tempfile.TemporaryDirectory() as tmp:
    out = visit_stats.collect("2026-11-19", "2026-11-19", "team_rehearsal", folder=Path(tmp))
    check("관람을 폰 연결 1회라고 적지 않는다(11/19에 관람 하나로 이어 쓰도록 고쳤다)",
          "폰 연결 1회" not in out["note"] and "둘로 세어" not in out["note"], out["note"])
    check("폰이 다시 붙어도 한 관람이라고 적는다", "다시 붙어도" in out["note"], out["note"])


print("\n13. 지역별·연령별 합계만 낸다(교차표 없음). visitor 자료는 4건 이하 칸을 숨긴다")


def profile_visits(tmp, kind):
    """japan·60+ 6건(각 말한 턴 2, 조회 1), europe·20-29 2건(말한 턴 1, 조회 0), 옛 기록 1건."""
    lines = []
    for n in range(6):
        vid = f"j{n}"
        lines += [row(vid, 0.0, "visit_start", source_kind=kind, start_bucket="2026-11-19T10:00",
                      season_id="", gallery="", ui_lang="ko", mode="handsfree", model="m", voice="Kore",
                      region="japan", age_group="60+"),
                  {**question(vid, 10.0, "A", "fact"), "source_kind": kind},
                  {**question(vid, 20.0, "A", "unknown", outcome="unknown", grounded=False), "source_kind": kind}]
    for n in range(2):
        vid = f"e{n}"
        lines += [row(vid, 0.0, "visit_start", source_kind=kind, start_bucket="2026-11-19T10:00",
                      season_id="", gallery="", ui_lang="ko", mode="handsfree", model="m", voice="Kore",
                      region="europe", age_group="20-29"),
                  {**question(vid, 10.0, "A", "unknown", outcome="unknown", grounded=False), "source_kind": kind}]
    lines += [row("old", 0.0, "visit_start", source_kind=kind, start_bucket="2026-11-19T10:00",
                  season_id="", gallery="", ui_lang="en", mode="handsfree", model="m", voice="Kore")]
    write(tmp, "20261119", lines)
    return visit_stats.collect("2026-11-19", "2026-11-19", kind, folder=Path(tmp))


with tempfile.TemporaryDirectory() as tmp:
    out = profile_visits(tmp, "team_rehearsal")
    pr = out["profiles"]
    check("지역별 관람·말한 턴·조회 질문 수",
          pr["region"]["japan"] == {"visits": 6, "speech_turns": 12, "questions": 6}
          and pr["region"]["europe"] == {"visits": 2, "speech_turns": 2, "questions": 0}, str(pr["region"]))
    check("연령별 관람·말한 턴·조회 질문 수",
          pr["age_group"]["60+"]["visits"] == 6 and pr["age_group"]["20-29"]["visits"] == 2,
          str(pr["age_group"]))
    check("칸이 없는 옛 기록은 unrecorded(unset과 구별)",
          pr["region"]["unrecorded"]["visits"] == 1 and pr["region"]["unset"]["visits"] == 0
          and pr["age_group"]["unrecorded"]["visits"] == 1)
    check("칸 이름은 허용 값과 unrecorded뿐이다",
          list(pr["region"]) == [*visit_log.REGIONS, "unrecorded"]
          and list(pr["age_group"]) == [*visit_log.AGE_GROUPS, "unrecorded"])
    check("지역 합계가 관람·말한 턴·질문 총계와 같다",
          sum(c["visits"] for c in pr["region"].values()) == out["visits"]["total"]
          and sum(c["speech_turns"] for c in pr["region"].values()) == out["totals"]["speech_turns"]
          and sum(c["questions"] for c in pr["age_group"].values()) == out["totals"]["questions"])
    check("교차표(지역×연령)가 없다",
          set(pr) == {"region", "age_group", "small_cell", "note"}
          and all(set(c) <= {"visits", "speech_turns", "questions", "suppressed"}
                  for f in ("region", "age_group") for c in pr[f].values()), str(set(pr)))
    check("팀 자료는 작은 칸도 그대로 보인다",
          pr["region"]["europe"]["visits"] == 2 and pr["small_cell"] is None
          and not any(c.get("suppressed") for c in pr["region"].values()))
    check("관람 순서(sequences)에 지역·연령을 붙이지 않는다",
          all(set(s) == {"visit", "path"} for s in out["sequences"]), str(out["sequences"][:1]))
    check("기본값이 섞여 있다는 설명이 붙는다", "기본값" in pr["note"], pr["note"])

with tempfile.TemporaryDirectory() as tmp:
    pr = profile_visits(tmp, "visitor")["profiles"]
    check("visitor 자료에서 4건 이하 칸은 숫자를 숨긴다(None + suppressed)",
          pr["region"]["europe"] == {"visits": None, "speech_turns": None, "questions": None,
                                     "suppressed": True}
          and pr["region"]["unrecorded"].get("suppressed") is True
          and pr["age_group"]["20-29"].get("suppressed") is True, str(pr["region"]["europe"]))
    check("5건 이상 칸은 그대로 보인다", pr["region"]["japan"]["visits"] == 6, str(pr["region"]["japan"]))
    check("0건 칸은 숨기지 않는다(없다는 사실은 사람을 가리키지 않는다)",
          pr["region"]["china"] == {"visits": 0, "speech_turns": 0, "questions": 0})
    check("숨김 기준이 응답에 적힌다", pr["small_cell"] == 5)


print("\n14. 보완 숨김: 숨긴 칸이 하나뿐이면 0이 아닌 다음으로 작은 칸도 숨긴다")


def visitor_start(vid, region, age):
    return row(vid, 0.0, "visit_start", source_kind="visitor", start_bucket="2026-11-19T10:00",
               season_id="", gallery="", ui_lang="ko", mode="handsfree", model="m", voice="Kore",
               region=region, age_group=age)


with tempfile.TemporaryDirectory() as tmp:
    # 지역: japan 9, china 6, europe 2 → 작은 칸 europe 하나 → china도 숨긴다.
    # 연령: 60+ 17 하나뿐 → 숨길 칸이 없다.
    lines = []
    for n, region in enumerate(["japan"] * 9 + ["china"] * 6 + ["europe"] * 2):
        lines += [visitor_start(f"c{n}", region, "60+"),
                  {**question(f"c{n}", 10.0, "A", "fact"), "source_kind": "visitor"}]
    write(tmp, "20261119", lines)
    out = visit_stats.collect("2026-11-19", "2026-11-19", "visitor", folder=Path(tmp))
    pr = out["profiles"]
    hidden = [k for k, c in pr["region"].items() if c.get("suppressed")]
    check("작은 칸 하나(europe)와 다음으로 작은 칸(china)을 함께 숨긴다",
          hidden == ["europe", "china"] or sorted(hidden) == ["china", "europe"], str(hidden))
    check("보완으로 숨긴 칸도 말한 턴·질문 수를 함께 숨긴다",
          pr["region"]["china"] == {"visits": None, "speech_turns": None, "questions": None,
                                    "suppressed": True}, str(pr["region"]["china"]))
    check("숨기지 않은 칸은 그대로", pr["region"]["japan"]["visits"] == 9)
    check("보이는 칸과 총계로 숨긴 칸 하나의 값을 알아낼 수 없다(숨긴 칸이 둘 이상)",
          len(hidden) >= 2, str(hidden))
    check("작은 칸이 없으면 보완 숨김도 없다",
          not any(c.get("suppressed") for c in pr["age_group"].values()), str(pr["age_group"]["60+"]))

with tempfile.TemporaryDirectory() as tmp:
    # 지역: japan 7, europe 3, china 0 → 0인 칸은 보완 대상이 아니다. japan을 숨긴다.
    lines = []
    for n, region in enumerate(["japan"] * 7 + ["europe"] * 3):
        lines.append(visitor_start(f"d{n}", region, "20-29"))
    write(tmp, "20261119", lines)
    pr = visit_stats.collect("2026-11-19", "2026-11-19", "visitor", folder=Path(tmp))["profiles"]
    check("0건 칸은 보완 숨김으로 고르지 않는다",
          pr["region"]["china"]["visits"] == 0 and pr["region"]["japan"].get("suppressed") is True,
          str(pr["region"]))

with tempfile.TemporaryDirectory() as tmp:
    out = profile_visits(tmp, "team_rehearsal")
    check("팀 자료에는 보완 숨김도 없다",
          not any(c.get("suppressed") for f in ("region", "age_group") for c in out["profiles"][f].values()))


print(f"\n관람 집계 시험: 통과 {PASS}건, 실패 {FAIL}건")
if FAIL:
    sys.exit(1)
