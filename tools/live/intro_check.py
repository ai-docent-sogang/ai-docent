"""작품 인식 직후 기본 설명 점검: 길이 버전(short/medium/full)과 언어(영어/한국어)별로 Live에 시켜 보고 기록한다.

담당: BE1 (실행 계획 v2 ① 인식 직후 기본 설명 자동 시작)
같이 보는 파일: server/live/live_config.py (LIVE_INTRO, handsfree_instruction),
               server/live/live_conversation.py (report_current_artwork 결과의 introduced·initial_description)

실행:
    uv run python -m tools.live.intro_check            # 결과: data/eval/intro_check_<태그>.csv
    uv run python -m tools.live.intro_check v1         # 태그를 붙여 따로 저장
    uv run python -m tools.live.intro_check v4 as_written 2   # 고정 설명문 그대로 읽기, 2번씩
    uv run python -m tools.live.intro_check v2 short 3 # short만 3번씩
    소개 음성은 data/eval/intro_audio/<태그>_<언어>_<작품>_<회차>.wav로 저장된다.

한 경우마다 하는 일
    1. 실제 handsfree 지시문과 도구로 Live에 연결한다.
    2. 카메라 대신 글로 "지금 이 작품이 보인다"고 알린다(이 저장소에는 작품 사진이 없다).
    3. 모델이 report_current_artwork를 부르면 서버와 같은 코드(LiveConversation.answer_tool_call)로 답한다.
    4. 모델이 먼저 말하는 소개를 받아쓴다. 함수 결과를 보낸 뒤 첫 소리까지 걸린 시간, 말한 시간(오디오 길이)을 잰다.
    5. 같은 작품을 다시 알려서 소개를 되풀이하지 않는지 본다(repeat 칸).
기록 칸: version, language, artwork_id, called(함수 호출 여부), first_audio_ms, speech_s, words, sentences,
        script(답의 문자), answer, repeat_answer, result, note
자동 칸은 거르는 용도다. 정확도(DB에 없는 말을 했는지)·특징이 들어갔는지·한국어 고유명사는 사람이 answer를 읽고
result(O/△/X)와 note에 적는다.

한계: 실제 시연은 카메라 사진으로 인식하므로 인식에 걸리는 시간은 여기서 재지 않는다.
여기서 재는 first_audio_ms는 "인식이 확정된 뒤 첫 소리까지"다. 모델 답은 매번 조금씩 달라진다.
"""

import asyncio
import csv
import wave
import re
import sys
import time
from datetime import date
from pathlib import Path
from types import SimpleNamespace

from google.genai import types

from server.content import load_artworks, load_comparisons
from server.gemini_client import make_client
from server.live import live_config
from server.live.live_conversation import LiveConversation

ROOT = Path(__file__).resolve().parents[2]
TAG = sys.argv[1] if len(sys.argv) > 1 else date.today().isoformat()
# 두 번째 인자: 돌릴 버전(쉼표로 구분, 기본 전부). 세 번째 인자: 같은 조건을 몇 번 돌릴지(기본 1)
ONLY = sys.argv[2].split(",") if len(sys.argv) > 2 else None
REPEAT = int(sys.argv[3]) if len(sys.argv) > 3 else 1
# 소개 음성을 wav로 저장해 들어 볼 수 있다.
AUDIO_DIR = ROOT / "data" / "eval" / "intro_audio"
OUT_PATH = ROOT / "data" / "eval" / f"intro_check_{TAG}.csv"

ARTWORKS = ["JS_INWANG", "KHD_SSIREUM", "KJH_SEHAN"]   # 풍경화·풍속화·문인화
VERSIONS = ["as_written", "short", "medium", "full"]
PROFILES = {"en": {"region": "europe", "age_group": "20-29", "language": "en"},
            "ko": {"age_group": "20-29", "language": "ko"}}
AUDIO_BYTES_PER_S = 24000 * 2   # Live 출력 오디오: 24kHz 16비트 모노

# 실제 관람에서는 인사를 먼저 하므로, 인사는 이미 했다고 알린다.
CUE = ("[The visitor has already been greeted. Camera: the painting now in view is {title}. "
       "Call report_current_artwork.]")


def make_conversation(profile, artworks, comparisons):
    """서버의 함수 응답 코드를 그대로 쓰되, 저장·화면 전송은 하지 않는 대화 객체."""
    conv = LiveConversation(mode="handsfree", artwork_id="", profile=profile,
                            visit=SimpleNamespace(used_comparison_ids=[]), artworks=artworks,
                            comparisons=comparisons, resume_store=None,
                            vlog=SimpleNamespace(event=lambda *a, **k: None))
    conv.save_resume = lambda *a, **k: None
    return conv


async def one_turn(session, conv, text, timeout_s=45):
    """글 신호 하나를 보내고, 도구 호출에 답하며, 모델 말이 끝날 때까지 받는다.

    도구를 부른 턴은 함수 결과를 보낸 뒤 모델이 말을 시작하므로, 소리가 나온 뒤의 turn_complete까지 기다린다.
    session.receive()는 턴이 끝날 때마다 멈추므로 바깥에서 다시 부른다.
    """
    await session.send_client_content(
        turns=types.Content(role="user", parts=[types.Part(text=text)]), turn_complete=True)
    got = {"words": [], "audio": 0, "pcm": bytearray(), "called": False, "sent_at": None, "first_audio_at": None}

    async def read():
        while True:
            async for msg in session.receive():
                if msg.tool_call:
                    responses = []
                    for fc in msg.tool_call.function_calls:
                        if fc.name == "report_current_artwork":
                            got["called"] = True
                        responses.append(types.FunctionResponse(id=fc.id, name=fc.name,
                                                                response=conv.answer_tool_call(fc)))
                    await session.send_tool_response(function_responses=responses)
                    got["sent_at"] = time.perf_counter()
                    continue
                content = msg.server_content
                if content is None:
                    continue
                if content.model_turn:
                    for part in content.model_turn.parts or []:
                        if part.inline_data and part.inline_data.data:
                            if got["first_audio_at"] is None:
                                got["first_audio_at"] = time.perf_counter()
                            got["audio"] += len(part.inline_data.data)
                            got["pcm"] += part.inline_data.data
                if content.output_transcription and content.output_transcription.text:
                    got["words"].append(content.output_transcription.text)
                if content.turn_complete:
                    # 함수 결과를 보낸 뒤 아직 말이 없으면 다음 턴(모델의 실제 답)을 계속 받는다.
                    if got["sent_at"] and got["first_audio_at"] is None:
                        continue
                    if got["sent_at"] and got["first_audio_at"] < got["sent_at"]:
                        continue
                    return

    try:
        await asyncio.wait_for(read(), timeout=timeout_s)
    except asyncio.TimeoutError:
        pass   # 말하지 않고 기다린 경우(예: 같은 작품을 다시 비춤)
    first_ms = (round((got["first_audio_at"] - got["sent_at"]) * 1000)
                if got["sent_at"] and got["first_audio_at"] and got["first_audio_at"] > got["sent_at"] else "")
    return {"answer": "".join(got["words"]).strip(), "called": got["called"], "first_audio_ms": first_ms,
            "speech_s": round(got["audio"] / AUDIO_BYTES_PER_S, 1), "pcm": bytes(got["pcm"])}


async def run_case(client, version, profile, art, artworks, comparisons):
    live_config.LIVE_INTRO = version   # 지시문을 만들 때 이 값을 읽는다
    conv = make_conversation(profile, artworks, comparisons)
    config = live_config.handsfree_config(profile, artworks, conv.verified_comparisons)
    cue = CUE.format(title=art["title_en"])
    other = artworks[next(a for a in ARTWORKS if a != art["artwork_id"])]
    rehear = ("방금 소개 한 번만 다시 들려주세요." if profile.get("language") == "ko"
              else "Could you repeat that introduction once more?")
    async with client.aio.live.connect(model=live_config.LIVE_MODEL, config=config) as session:
        first = await one_turn(session, conv, cue)
        again = await one_turn(session, conv, cue, timeout_s=15)          # 같은 작품 다시 비춤: 조용해야 함
        await one_turn(session, conv, CUE.format(title=other["title_en"]))  # 다른 작품 소개
        back = await one_turn(session, conv, cue, timeout_s=25)           # 돌아옴: 한 문장으로 반겨야 함
        repeat = await one_turn(session, conv, rehear)                    # 다시 들려 달라: 소개를 다시
    return first, again, back, repeat


def script_of(answer):
    kinds = [k for k, pat in (("en", r"[A-Za-z]{3,}"), ("ko", r"[가-힣]"), ("zh", r"[一-鿿]"))
             if re.search(pat, answer)]
    return ("mixed(" + "+".join(kinds) + ")") if len(kinds) > 1 else (kinds[0] if kinds else "-")


def as_written(answer, original):
    """소개가 DB 설명문을 그대로 담았는지. 띄어쓰기·문장부호·괄호 기호 차이는 무시한다."""
    norm = lambda t: re.sub(r"[\s.,!?'\"〈〉《》()·~]", "", t or "")
    a, o = norm(answer), norm(original)
    if not o:
        return "-"
    return "yes" if o in a else ("partly" if o[:15] in a else "no")


def sentences(answer):
    return len([s for s in re.split(r"(?<=[.!?。])\s*", answer) if s.strip()])


def main():
    client = make_client()
    artworks, comparisons = load_artworks(), load_comparisons()
    missing = [a for a in ARTWORKS if not (artworks[a].get("initial_description") or "").strip()]
    if missing:
        print(f"주의: initial_description이 비어 있는 작품 {missing}. 새 DB(PR #36)가 들어왔는지 확인하세요.\n")

    rows = []
    versions = [v for v in VERSIONS if not ONLY or v in ONLY]
    cases = [(v, lang, profile, art_id, run) for v in versions for lang, profile in PROFILES.items()
             for art_id in ARTWORKS for run in range(1, REPEAT + 1)]
    for version, lang, profile, art_id, run in cases:
        art = artworks[art_id]
        print(f"== {version} · {lang} · {art_id} · {run}회")
        try:
            first, again, back, repeat = asyncio.run(
                run_case(client, version, profile, art, artworks, comparisons))
        except Exception as e:
            print(f"  오류: {str(e)[:200]}")
            rows.append([version, lang, art_id, "", "", "", "", "", "", "", "", "", "", "", "", str(e)[:200]])
            continue
        a = first["answer"]
        if first["pcm"]:
            AUDIO_DIR.mkdir(parents=True, exist_ok=True)
            with wave.open(str(AUDIO_DIR / f"{TAG}_{lang}_{art_id}_{run}.wav"), "wb") as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(24000)
                wav.writeframes(first["pcm"])
        print(f"  소개({first['speech_s']}초, 첫 소리 {first['first_audio_ms']}ms): {a}")
        same = as_written(a, art.get("initial_description", ""))
        print(f"  원문 그대로: {same}")
        print(f"  다시 비춤: {again['answer'] or '(말 없음)'}")
        print(f"  다른 작품 보고 돌아옴: {back['answer'] or '(말 없음)'}")
        print(f"  다시 들려 달라: {repeat['answer'] or '(말 없음)'}")
        rows.append([version, lang, art_id, "yes" if first["called"] else "no", first["first_audio_ms"],
                     first["speech_s"], len(a.split()), sentences(a), script_of(a), same, a,
                     again["answer"], back["answer"], repeat["answer"], "", ""])

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["version", "language", "artwork_id", "called", "first_audio_ms", "speech_s", "words",
                    "sentences", "script", "as_written", "answer", "same_again", "came_back", "asked_repeat",
                    "result", "note"])
        w.writerows(rows)

    print("\n| 버전 | 언어 | 평균 말한 시간(초) | 평균 첫 소리(ms) |\n| --- | --- | --- | --- |")
    for version in VERSIONS:
        for lang in PROFILES:
            got = [r for r in rows if r[0] == version and r[1] == lang and r[5] != ""]
            if got:
                avg_s = sum(r[5] for r in got) / len(got)
                firsts = [r[4] for r in got if r[4] != ""]
                avg_ms = round(sum(firsts) / len(firsts)) if firsts else "-"
                print(f"| {version} | {lang} | {avg_s:.1f} | {avg_ms} |")
    print(f"\n결과 저장: {OUT_PATH}\nanswer를 읽고 result(O/△/X)와 note를 채우세요.")


if __name__ == "__main__":
    main()
