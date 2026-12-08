"""방문 유형(3종) 점검: 같은 작품을 유형만 바꿔 소개·추천 질문·후속 답이 달라지는지 본다. (BE1)

기본은 data/artworks.csv의 실제 유형별 문구(intro_<유형>, questions_<유형>)로 점검한다.
--sample을 붙이면 인왕제색도에 아래 예시 문구를 메모리에서만 덮어써 시험한다(DB 칸이 없을 때용).

실행(저장소 맨 위):
    uv run python -m tools.live.purpose_check                      # 시연 3작품 × 3유형 (9회)
    uv run python -m tools.live.purpose_check KHD_SEODANG          # 작품 하나만 (3회)
    uv run python -m tools.live.purpose_check JS_INWANG --sample   # 예시 문구로
결과 표시만 하고 저장하지 않는다. 답의 '알 수 없/기록에 없/확정되지' 같은 유보 표현 수도 센다.
"""

import asyncio
import re
import sys

from server.content import load_artworks, load_comparisons
from server.gemini_client import make_client
from server.live import live_config
from server.live.live_context import persona_intro, persona_questions

_argv, sys.argv = sys.argv, sys.argv[:1]   # intro_check가 불러올 때 실행 인자를 읽으므로 잠시 비운다.
from tools.live.intro_check import CUE, as_written, make_conversation, one_turn  # noqa: E402
sys.argv = _argv

DEMO = ["JS_INWANG", "KHD_SSIREUM", "KHD_SEODANG"]
TYPES = ["facilitator", "experience_seeker", "professional_hobbyist"]
FOLLOW_UP = {   # 작품마다 같은 후속 질문을 유형만 바꿔 묻는다.
    "JS_INWANG": "바위가 왜 이렇게 까매요?",
    "KHD_SSIREUM": "왼쪽에 혼자 서 있는 사람은 누구예요?",
    "KHD_SEODANG": "그림 속 아이는 왜 울고 있나요?",
}
DEFAULT_FOLLOW_UP = "이 그림에서 가장 눈여겨볼 부분은 뭐예요?"
SAMPLE = {   # --sample 전용 시험 문구(검수 전)
    "intro_facilitator": "비가 그친 뒤 인왕산을 그린 그림이에요. 커다랗고 까만 바위와 하얀 안개가 어디 있는지 함께 찾아볼까요?",
    "intro_experience_seeker": "정선이 1751년에 실제 인왕산을 보고 그린 〈인왕제색도〉입니다. 비에 젖은 검은 바위 하나만 기억하셔도 충분합니다.",
    "intro_professional_hobbyist": "〈인왕제색도〉는 정선이 1751년에 그린 진경산수화로, 먹을 여러 번 겹쳐 칠해 비에 젖은 바위의 무게감을 표현했습니다. 산허리를 감싼 안개는 종이를 남겨 두어 공간의 깊이를 만듭니다.",
    "questions_facilitator": "하얀 부분은 뭘 그린 거예요?|비 온 뒤라는 걸 어떻게 알 수 있어요?|제일 큰 바위는 뭐예요?",
    "questions_experience_seeker": "누가, 언제 그렸어요?|왜 유명한 그림이에요?|꼭 봐야 할 부분 하나만요",
    "questions_professional_hobbyist": "바위는 어떤 기법으로 그렸나요?|안개는 어떻게 표현했나요?|비교해 볼 만한 그림이 있나요?",
}
HEDGES = r"알 수 없|알려지지 않|기록에 없|기록되어 있지 않|확정되지|확인되지|단정할 수|정확한 이유는"


def sentences(text):
    return len([s for s in re.split(r"(?<=[.!?])\s*", text or "") if s.strip()])


async def run(client, art_id, purpose, artworks, comparisons):
    live_config.LIVE_INTRO = "as_written"
    profile = {"region": "europe", "age_group": "20-29", "language": "ko", "visit_purpose": purpose}
    conv = make_conversation(profile, artworks, comparisons)
    config = live_config.handsfree_config(profile, artworks, conv.verified_comparisons)
    async with client.aio.live.connect(model=live_config.LIVE_MODEL, config=config) as session:
        intro = await one_turn(session, conv, CUE.format(title=artworks[art_id]["title_en"]))
        follow = await one_turn(session, conv, FOLLOW_UP.get(art_id, DEFAULT_FOLLOW_UP))
    sent = []
    while not conv.to_browser.empty():
        _, msg = conv.to_browser.get_nowait()
        if isinstance(msg, dict) and msg.get("type") == "suggested_questions":
            sent = msg["questions"]
    return intro, follow, sent


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    artworks, comparisons = load_artworks(), load_comparisons()
    if "--sample" in sys.argv:
        artworks["JS_INWANG"] = {**artworks["JS_INWANG"], **SAMPLE}
    targets = args or DEMO
    client = make_client()
    for art_id in targets:
        print(f"\n######## {art_id} · 후속 질문: {FOLLOW_UP.get(art_id, DEFAULT_FOLLOW_UP)}")
        for purpose in TYPES:
            profile = {"visit_purpose": purpose}
            original = persona_intro(artworks[art_id], profile)
            questions = persona_questions(artworks[art_id], profile)
            print(f"== {purpose}  (유형별 문구: {'있음' if artworks[art_id].get(f'intro_{purpose}') else '없음 → 기본 소개'})")
            try:
                intro, follow, sent = asyncio.run(run(client, art_id, purpose, artworks, comparisons))
            except Exception as e:
                print(f"  오류: {str(e)[:200]}")
                continue
            last = [x for x in re.split(r"(?<=[.!?])\s*", intro["answer"].strip()) if x][-1:]
            hedges = len(re.findall(HEDGES, follow["answer"]))
            print(f"  소개({intro['speech_s']}초) [원문 그대로: {as_written(intro['answer'], original)}]: {intro['answer']}")
            print(f"  소개 마지막 문장: {last}")
            print(f"  화면 추천 질문: {sent or '(없음)'}  [DB: {len(questions)}개]")
            print(f"  후속 답({follow['speech_s']}초, {sentences(follow['answer'])}문장, 유보 표현 {hedges}개): {follow['answer']}")


if __name__ == "__main__":
    main()
