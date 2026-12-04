"""관람 기록(server/visit_log.py) 시험 — 기본값 꺼짐과 "글자를 남기지 않는다"를 지킨다.

담당: FE1. 설계: docs/FE1/관람기록_설계.md

pytest로는 수집되지 않는다. 이렇게 돌린다:

    PYTHONPATH=. uv run python tests/test_visit_log.py

API 키가 없어도 돌아간다. Gemini를 부르지 않는다.
"""
import json
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import tests.sandbox  # noqa: F401  실제 기록 폴더에 쓰지 않게 막는다
from server import visit_log  # noqa: E402

PASS = FAIL = 0


def check(label, ok, detail=""):
    global PASS, FAIL
    if ok:
        PASS += 1
        print(f"  통과 · {label}" + (f" — {detail}" if detail else ""))
    else:
        FAIL += 1
        print(f"  실패 · {label}" + (f" — {detail}" if detail else ""))


def env(**values):
    """환경 변수를 이 시험 동안만 바꾼다. 비운 값은 지운다."""
    for key in [k for k in os.environ if k.startswith("LIVE_VISIT")]:
        del os.environ[key]
    os.environ.update({k: v for k, v in values.items() if v})


def lines(folder):
    out = []
    for path in sorted(Path(folder).glob("visits-*.jsonl")):
        out += [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    return out


def fake_clock(start=1_800_000_000.0):
    """부를 때마다 0.5초씩 흐르는 시계."""
    state = {"now": start}

    def clock():
        state["now"] += 0.5
        return state["now"]
    return clock, state


print("\n1. 기본값은 꺼짐이다")
with tempfile.TemporaryDirectory() as tmp:
    env(LIVE_VISIT_DIR=tmp)
    log = visit_log.start(mode="handsfree", model="m", voice="Kore")
    log.event("artwork_identified", artwork_id="KHD_SSIREUM", via="function")
    log.end(reason="phone_closed")
    check("LIVE_VISIT_LOG가 없으면 기록하지 않는다", log.on is False)
    check("파일을 아예 만들지 않는다", list(Path(tmp).iterdir()) == [], str(list(Path(tmp).iterdir())))

with tempfile.TemporaryDirectory() as tmp:
    env(LIVE_VISIT_LOG="off", LIVE_VISIT_DIR=tmp)
    check("off도 꺼짐", visit_log.start(mode="handsfree", model="m", voice="Kore").on is False)

with tempfile.TemporaryDirectory() as tmp:
    env(LIVE_VISIT_LOG="틀린값", LIVE_VISIT_DIR=tmp)
    check("모르는 값이면 켜지 않는다(안전한 쪽)",
          visit_log.start(mode="handsfree", model="m", voice="Kore").on is False)

print("\n2. team으로 켜면 사건이 설계대로 남는다")
with tempfile.TemporaryDirectory() as tmp:
    env(LIVE_VISIT_LOG="team", LIVE_VISIT_SOURCE_KIND="team_rehearsal", LIVE_VISIT_DIR=tmp,
        LIVE_VISIT_SEASON="2026-가을", LIVE_VISIT_GALLERY="서화실")
    clock, _ = fake_clock()
    log = visit_log.start(mode="handsfree", model="gemini-3.8-live", voice="Kore", clock=clock)
    log.event("artwork_identified", artwork_id="KHD_SSIREUM", via="function")
    log.event("question", artwork_id="KHD_SSIREUM", channel="voice", label="fact", outcome="answered",
              first_audio_ms=1659)
    log.event("comparison", artwork_id="KHD_SSIREUM", comparison_id="C_KHD_BRUEGEL", via="function")
    log.event("usage", input_audio=1200, input_image=800, input_text=0, output_audio=950, total=2950)
    log.event("quality", issue="interrupted")
    log.end(reason="phone_closed")
    rows = lines(tmp)
    check("사건 7개가 차례로 남는다", [r["event"] for r in rows] == [
        "visit_start", "artwork_identified", "question", "comparison", "usage", "quality", "visit_end"],
        str([r["event"] for r in rows]))
    check("모든 줄에 visit_id·t·source_kind가 있다",
          all({"visit_id", "t", "source_kind"} <= set(r) for r in rows))
    check("visit_id는 서버 세션 ID가 아니라 관람마다 새로 만든 난수다",
          len({r["visit_id"] for r in rows}) == 1 and len(rows[0]["visit_id"]) == 16)
    check("t는 관람 시작부터의 초다(늘어난다)",
          [r["t"] for r in rows] == sorted(r["t"] for r in rows), str([r["t"] for r in rows]))
    check("시즌·전시실을 넣는다", rows[0]["season_id"] == "2026-가을" and rows[0]["gallery"] == "서화실")
    check("끝에 사건 수 합계가 남는다", rows[-1]["counts"]["question"] == 1, str(rows[-1]["counts"]))
    check("관람 길이는 10초 단위로 버린다", rows[-1]["duration_s"] % 10 == 0, str(rows[-1]["duration_s"]))

print("\n3. 글자·소리·사진은 남기지 않는다 (코드가 거부한다)")
with tempfile.TemporaryDirectory() as tmp:
    env(LIVE_VISIT_LOG="team", LIVE_VISIT_DIR=tmp)
    clock, _ = fake_clock()
    log = visit_log.start(mode="handsfree", model="m", voice="Kore", clock=clock)

    def refused(name, kind, **fields):
        # 첫 인자 이름은 name이다. 거부 대상에 label= 칸이 있어서 이름이 겹치면 안 된다.
        try:
            log.event(kind, **fields)
        except visit_log.FieldNotAllowed as exc:
            check(name, True, str(exc)[:70])
        else:
            check(name, False, "거부하지 않았다")

    refused("들은 말을 넣으려 하면 거부한다", "question", artwork_id="KHD_SSIREUM",
            heard="Who painted this and when?")
    refused("한 말을 넣으려 하면 거부한다", "question", artwork_id="KHD_SSIREUM",
            said="This painting was created by Kim Hong-do.")
    refused("서버 세션 ID를 넣으려 하면 거부한다", "visit_start", session_id="d2cedb99177d4b32")
    # 12/04 결정: 지역·연령 구간은 정해진 값만 남긴다. 국가 이름 칸(country)은 여전히 없고,
    # region·age_group 칸도 목록 밖 값은 거부한다(profile_fields()를 거치지 않은 값은 부르는 쪽 버그).
    refused("국가 이름 칸(country)을 넣으려 하면 거부한다", "visit_start", country="France")
    refused("visit_start.region에 목록 밖 값은 거부한다", "visit_start", region="France",
            age_group="20-29")
    refused("visit_start.age_group에 목록 밖 값은 거부한다", "visit_start", region="europe",
            age_group="adult")
    refused("긴 글자는 칸 이름이 맞아도 거부한다", "question", artwork_id="x" * 65)
    refused("모르는 사건은 거부한다", "visitor_face")
    refused("quality에 모르는 값은 거부한다", "quality", issue="배가 고프다")
    for issue in visit_log.QUALITY_ISSUES:
        try:
            log.event("quality", issue=issue)
        except visit_log.FieldNotAllowed as exc:
            check(f"quality issue {issue!r}를 받는다", False, str(exc)[:80])
        else:
            check(f"quality issue {issue!r}를 받는다", True)
    refused("question에 목록 밖 라벨은 거부한다", "question", artwork_id="KHD_SSIREUM",
            label="price", outcome="answered")
    refused("question에 목록 밖 결과는 거부한다", "question", artwork_id="KHD_SSIREUM",
            label="fact", outcome="error")
    refused("question에 라벨이 빠지면 거부한다", "question", artwork_id="KHD_SSIREUM",
            outcome="answered")
    refused("question에 결과가 빠지면 거부한다", "question", artwork_id="KHD_SSIREUM", label="fact")
    for label in visit_log.LABELS:
        try:
            log.event("question", artwork_id="KHD_SSIREUM", label=label, outcome="answered")
        except visit_log.FieldNotAllowed as exc:
            check(f"라벨 {label!r}를 받는다", False, str(exc)[:80])
        else:
            check(f"라벨 {label!r}를 받는다", True)
    for outcome in visit_log.OUTCOMES:
        try:
            log.event("question", artwork_id="KHD_SSIREUM", label="fact", outcome=outcome)
        except visit_log.FieldNotAllowed as exc:
            check(f"결과 {outcome!r}를 받는다", False, str(exc)[:80])
        else:
            check(f"결과 {outcome!r}를 받는다", True)
    # live.py가 실제로 보내는 값들. 한 글자 오타로 기록이 터진 적이 있다(11/18).
    for issue in ("interrupted", "reconnect", "resumed", "phone_idle_close"):
        try:
            log.event("quality", issue=issue)
        except visit_log.FieldNotAllowed as exc:
            check(f"live.py가 보내는 {issue!r}가 거부되지 않는다", False, str(exc)[:80])
        else:
            check(f"live.py가 보내는 {issue!r}가 거부되지 않는다", True)
    text = "\n".join(p.read_text(encoding="utf-8") for p in Path(tmp).glob("visits-*.jsonl"))
    check("거부된 것은 파일에 한 글자도 들어가지 않았다",
          "Kim Hong-do" not in text and "Who painted" not in text and "France" not in text)
    check("거부해도 관람은 이어진다(그 뒤 사건이 정상으로 남는다)",
          (log.event("artwork_identified", artwork_id="JS_INWANG", via="function") or True)
          and lines(tmp)[-1]["artwork_id"] == "JS_INWANG")

print("\n4. 시각은 10분 단위로 버린다")
check("11:47 → 11:40", visit_log.start_bucket(datetime(2026, 11, 18, 11, 47, 32).timestamp())
      == "2026-11-18T11:40")
check("11:03 → 11:00", visit_log.start_bucket(datetime(2026, 11, 18, 11, 3, 1).timestamp())
      == "2026-11-18T11:00")
check("11:59 → 11:50", visit_log.start_bucket(datetime(2026, 11, 18, 11, 59, 59).timestamp())
      == "2026-11-18T11:50")
with tempfile.TemporaryDirectory() as tmp:
    env(LIVE_VISIT_LOG="team", LIVE_VISIT_DIR=tmp)
    clock, _ = fake_clock()
    log = visit_log.start(mode="handsfree", model="m", voice="Kore", clock=clock)
    log.event("artwork_identified", artwork_id="KHD_SSIREUM", via="function")
    log.end()
    rows = lines(tmp)
    check("벽시계 시각은 visit_start의 버킷 하나뿐이다",
          sum("start_bucket" in r for r in rows) == 1 and
          not any(k.endswith(("_at", "_time", "timestamp")) for r in rows for k in r))

print("\n5. 보관 기간이 지난 파일을 지운다")
with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp)
    for day in ("20260101", "20261017", "20261019", "20261118"):
        (folder / f"visits-{day}.jsonl").write_text("{}\n", encoding="utf-8")
    (folder / "keep-me.txt").write_text("남의 파일", encoding="utf-8")
    now = datetime(2026, 11, 18, 12, 0).timestamp()
    gone = visit_log.purge_old(folder, 30, now)
    left = sorted(p.name for p in folder.iterdir())
    check("30일보다 오래된 것만 지운다", gone == ["visits-20260101.jsonl", "visits-20261017.jsonl"], str(gone))
    check("경계(30일째)는 남긴다", "visits-20261019.jsonl" in left)
    check("기록이 아닌 파일은 건드리지 않는다", "keep-me.txt" in left, str(left))

print("\n6. 기록이 관람을 멈추게 하지 않는다")
with tempfile.TemporaryDirectory() as tmp:
    blocked = Path(tmp) / "파일인데-폴더로-쓰려-한다"
    blocked.write_text("", encoding="utf-8")
    env(LIVE_VISIT_LOG="team", LIVE_VISIT_DIR=str(blocked))
    log = visit_log.start(mode="handsfree", model="m", voice="Kore")
    check("폴더를 못 만들면 조용히 꺼진다(예외를 올리지 않는다)", log.on is False)
    log.event("artwork_identified", artwork_id="KHD_SSIREUM", via="function")
    log.end(reason="phone_closed")
    check("꺼진 기록기에 사건을 넣어도 터지지 않는다", True)

with tempfile.TemporaryDirectory() as tmp:
    env(LIVE_VISIT_LOG="team", LIVE_VISIT_DIR=tmp)
    log = visit_log.start(mode="handsfree", model="m", voice="Kore")
    log.end(reason="phone_closed")
    before = len(lines(tmp))
    log.end(reason="두 번째")
    log.event("artwork_identified", artwork_id="KHD_SSIREUM", via="function")
    check("끝난 관람에 또 끝내거나 사건을 넣어도 늘지 않는다", len(lines(tmp)) == before, str(before))

print("\n7. 촬영 자료 이름의 다른 철자도 받는다 (12/1 촬영은 한 번뿐이다)")
for spelling, expected in (("team_filming", "team_shoot"), ("team_shoot", "team_shoot"),
                           ("rehearsal", "team_rehearsal"), ("틀린값", "team_rehearsal")):
    with tempfile.TemporaryDirectory() as tmp:
        env(LIVE_VISIT_LOG="team", LIVE_VISIT_SOURCE_KIND=spelling, LIVE_VISIT_DIR=tmp)
        visit_log.start(mode="handsfree", model="m", voice="Kore").end()
        got = lines(tmp)[0]["source_kind"]
        check(f"{spelling!r} → {expected!r}", got == expected, got)

print("\n7. visitor는 source_kind를 visitor로 못 박는다")
with tempfile.TemporaryDirectory() as tmp:
    env(LIVE_VISIT_LOG="visitor", LIVE_VISIT_SOURCE_KIND="mock", LIVE_VISIT_DIR=tmp)
    visit_log.start(mode="handsfree", model="m", voice="Kore").end()
    check("visitor로 켜면 mock이라고 적어도 visitor로 남는다",
          all(r["source_kind"] == "visitor" for r in lines(tmp)))

print("\n8. Gemini 사용량을 usage 사건의 칸으로 바꾼다")


class FakeModality:
    def __init__(self, name):
        self.name = name


class FakeCount:
    def __init__(self, modality, token_count):
        self.modality, self.token_count = modality, token_count


class FakeUsage:
    def __init__(self, total=None, prompt=(), response=()):
        self.total_token_count = total
        self.prompt_tokens_details = list(prompt)
        self.response_tokens_details = list(response)


got = visit_log.usage_fields(FakeUsage(
    total=2950,
    prompt=[FakeCount(FakeModality("AUDIO"), 1200), FakeCount(FakeModality("IMAGE"), 800),
            FakeCount(FakeModality("TEXT"), 40)],
    response=[FakeCount(FakeModality("AUDIO"), 950)]))
check("종류별 숫자를 칸에 나눠 담는다",
      got == {"input_audio": 1200, "input_image": 800, "input_text": 40,
              "output_audio": 950, "total": 2950}, str(got))
check("사용량이 안 오면 전부 0", visit_log.usage_fields(None)
      == {"input_audio": 0, "input_image": 0, "input_text": 0, "output_audio": 0, "total": 0})
check("빈 사용량도 터지지 않는다", visit_log.usage_fields(FakeUsage())["total"] == 0)
got = visit_log.usage_fields(FakeUsage(
    total=10, prompt=[FakeCount(FakeModality("VIDEO"), 7), FakeCount(None, 3)]))
check("모르는 종류는 버리고 전체만 남긴다", got["total"] == 10 and sum(
    v for k, v in got.items() if k != "total") == 0, str(got))
got = visit_log.usage_fields(FakeUsage(
    prompt=[FakeCount("AUDIO", 5), FakeCount("audio", 5)]))
check("같은 종류가 여러 번 와도 더한다(글자로 와도 읽는다)", got["input_audio"] == 10, str(got))

with tempfile.TemporaryDirectory() as tmp:
    env(LIVE_VISIT_LOG="team", LIVE_VISIT_DIR=tmp)
    clock, _ = fake_clock()
    log = visit_log.start(mode="handsfree", model="m", voice="Kore", clock=clock)
    log.event("usage", **visit_log.usage_fields(FakeUsage(
        total=100, prompt=[FakeCount(FakeModality("AUDIO"), 60)],
        response=[FakeCount(FakeModality("AUDIO"), 40)])))
    log.end()
    check("usage_fields의 결과가 그대로 usage 사건에 들어간다",
          lines(tmp)[1]["input_audio"] == 60 and lines(tmp)[1]["total"] == 100)


print("\n8-1. 지역·연령 구간: 정해진 값만 남기고 목록 밖 글자는 한 자도 남기지 않는다")
from server.live import live_context  # noqa: E402

pf = visit_log.profile_fields
for region in ("north-america", "europe", "china", "japan"):
    check(f"화면 지역 값 {region!r}는 그대로", pf({"country": region})["region"] == region)
for age in ("10-19", "20-29", "30-39", "40-49", "50-59", "60+"):
    check(f"화면 연령 값 {age!r}는 그대로", pf({"age_group": age})["age_group"] == age)
check("국가 이름은 지역으로 접힌다(France→europe, canada→north-america, 대소문자·공백 무시)",
      pf({"country": " France "})["region"] == "europe" and pf({"region": "canada"})["region"] == "north-america")
check("region이 country보다 먼저다", pf({"region": "japan", "country": "france"})["region"] == "japan")
check("접을 곳이 없는 국가 이름·아무 글자는 other",
      pf({"country": "taiwan"})["region"] == "other"
      and pf({"country": "Seoul, Mapo-gu 123"})["region"] == "other")
check("빈 profile·없음은 unset·unset",
      pf({}) == {"region": "unset", "age_group": "unset"} and pf(None) == pf({"region": "  "}))
check("연령 별칭 teen→10-19, senior→60+",
      pf({"age": "teen"})["age_group"] == "10-19" and pf({"age_group": "Senior"})["age_group"] == "60+")
check("child·adult·목록 밖 연령은 unset",
      [pf({"age_group": a})["age_group"] for a in ("child", "adult", "35", "seventy")] == ["unset"] * 4)
check("글자가 아닌 값도 목록 값으로만 바뀐다",
      pf({"region": 3, "age_group": ["60+"]}) == {"region": "other", "age_group": "unset"})
check("화면 지역 값 목록이 live_context.REGION_NAMES와 같다",
      set(visit_log.REGIONS) - {"other", "unset"} == set(live_context.REGION_NAMES))
check("화면 연령 값 목록이 live_context.AGE_GROUPS와 같다",
      set(visit_log.AGE_GROUPS) - {"unset"} == set(live_context.AGE_GROUPS))
check("국가 이름 별칭은 모두 live_context.REGION_TAGS에 있는 이름이다",
      set(visit_log.REGION_ALIASES) <= set(live_context.REGION_TAGS))

with tempfile.TemporaryDirectory() as tmp:
    env(LIVE_VISIT_LOG="team", LIVE_VISIT_DIR=tmp)
    clock, _ = fake_clock()
    visit_log.start(mode="handsfree", model="m", voice="Kore", clock=clock,
                    profile={"country": "japan", "age_group": "60+", "language": "ko"}).end()
    visit_log.start(mode="handsfree", model="m", voice="Kore", clock=clock,
                    profile={"country": "Seoul, Mapo-gu 123", "age_group": "Gangnam 42",
                             "name": "Hong Gildong"}).end()
    visit_log.start(mode="handsfree", model="m", voice="Kore", clock=clock).end()
    starts = [r for r in lines(tmp) if r["event"] == "visit_start"]
    raw = "".join(p.read_text(encoding="utf-8") for p in Path(tmp).glob("visits-*.jsonl"))
    check("허용 값은 visit_start에 그대로 남는다",
          (starts[0]["region"], starts[0]["age_group"]) == ("japan", "60+"), str(starts[0]))
    check("목록 밖 값은 other·unset으로 남는다",
          (starts[1]["region"], starts[1]["age_group"]) == ("other", "unset"), str(starts[1]))
    check("profile 없이 시작하면 unset·unset",
          (starts[2]["region"], starts[2]["age_group"]) == ("unset", "unset"), str(starts[2]))
    for text in ("Seoul", "Mapo", "Gangnam", "Hong", "name"):
        check(f"기록 파일에 {text!r}가 없다", text not in raw)


print("\n8-2. ui_lang: 응답 언어 설정값도 정해진 값만 남긴다")
check("ko·en은 그대로(대소문자·공백 무시)",
      [visit_log.ui_lang_field(v) for v in ("ko", " EN ")] == ["ko", "en"])
check("목록 밖 글자·빈 값·글자가 아닌 값은 unset",
      [visit_log.ui_lang_field(v) for v in ("Seoul Mapo 12", "fr", "", None, ["ko"], 3)] == ["unset"] * 6)
with tempfile.TemporaryDirectory() as tmp:
    env(LIVE_VISIT_LOG="team", LIVE_VISIT_DIR=tmp)
    clock, _ = fake_clock()
    # live.py는 profile.language를 16자로 잘라 넘긴다. 폰이 아무 글자나 보내도 기록에 남지 않아야 한다.
    visit_log.start(mode="handsfree", model="m", voice="Kore", clock=clock,
                    ui_lang="Seoul Mapo 12"[:16], profile={"language": "Seoul Mapo 12"}).end()
    visit_log.start(mode="handsfree", model="m", voice="Kore", clock=clock, ui_lang="ko").end()
    starts = [r for r in lines(tmp) if r["event"] == "visit_start"]
    raw = "".join(p.read_text(encoding="utf-8") for p in Path(tmp).glob("visits-*.jsonl"))
    check("목록 밖 ui_lang은 unset으로 남는다", starts[0]["ui_lang"] == "unset", str(starts[0]))
    check("ko는 그대로 남는다", starts[1]["ui_lang"] == "ko", str(starts[1]))
    check("기록 파일에 'Seoul'·'Mapo'가 없다", "Seoul" not in raw and "Mapo" not in raw)
    log = visit_log.VisitLog(Path(tmp), "team_rehearsal", clock=clock)
    try:
        log.event("visit_start", ui_lang="Seoul")
    except visit_log.FieldNotAllowed:
        check("visit_start에 목록 밖 ui_lang을 직접 넣으면 거부한다", True)
    else:
        check("visit_start에 목록 밖 ui_lang을 직접 넣으면 거부한다", False)
check("profile이 dict가 아니어도(리스트·문자열·None·숫자) 예외 없이 unset·unset",
      all(visit_log.profile_fields(v) == {"region": "unset", "age_group": "unset"}
          for v in (["japan"], "japan", None, 3)))


print("\n9. 설계 문서와 코드가 같은 사건을 말한다")
design = (Path(__file__).resolve().parent.parent / "docs/FE1/관람기록_설계.md").read_text(encoding="utf-8")
for kind in visit_log.ALLOWED:
    check(f"설계 문서에 `{kind}`가 적혀 있다", f"`{kind}`" in design)
for field in ("region", "age_group"):
    check(f"설계 문서에 visit_start의 `{field}`가 적혀 있다", f"`{field}`" in design)

env()
print(f"\n관람 기록 시험: 통과 {PASS}건, 실패 {FAIL}건")
sys.exit(1 if FAIL else 0)
