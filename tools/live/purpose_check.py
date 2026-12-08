"""방문 유형(3종) 점검: 같은 작품을 유형만 바꿔 소개·추천 질문·후속 답이 달라지는지 본다. (BE1, 임시 도구)

예원님 DB에 유형별 칸이 들어오기 전이라, 인왕제색도에만 아래 SAMPLE 문구를 메모리에서 넣어 시험한다.
data/artworks.csv는 건드리지 않는다. 실행(저장소 맨 위): uv run python -m tools.live.purpose_check
"""

import asyncio
import re
import sys

from server.content import load_artworks, load_comparisons
from server.gemini_client import make_client
from server.live import live_config

_argv, sys.argv = sys.argv, sys.argv[:1]   # intro_check가 불러올 때 실행 인자를 읽으므로 잠시 비운다.
from tools.live.intro_check import CUE, as_written, make_conversation, one_turn  # noqa: E402
sys.argv = _argv

ART = "JS_INWANG"
SAMPLE = {   # 시험용 문구(검수 전). 실제 문구는 DB 담당이 작성·검수한다.
    "intro_facilitator": "비가 그친 뒤 인왕산을 그린 그림이에요. 커다랗고 까만 바위와 하얀 안개가 어디 있는지 함께 찾아볼까요?",
    "intro_experience_seeker": "정선이 1751년에 실제 인왕산을 보고 그린 〈인왕제색도〉입니다. 비에 젖은 검은 바위 하나만 기억하셔도 충분합니다.",
    "intro_professional_hobbyist": "〈인왕제색도〉는 정선이 1751년에 그린 진경산수화로, 먹을 여러 번 겹쳐 칠해 비에 젖은 바위의 무게감을 표현했습니다. 산허리를 감싼 안개는 종이를 남겨 두어 공간의 깊이를 만듭니다.",
    "questions_facilitator": "하얀 부분은 뭘 그린 거예요?|비 온 뒤라는 걸 어떻게 알 수 있어요?|제일 큰 바위는 뭐예요?",
    "questions_experience_seeker": "누가, 언제 그렸어요?|왜 유명한 그림이에요?|꼭 봐야 할 부분 하나만요",
    "questions_professional_hobbyist": "바위는 어떤 기법으로 그렸나요?|안개는 어떻게 표현했나요?|비교해 볼 만한 그림이 있나요?",
}
TYPES = ["facilitator", "experience_seeker", "professional_hobbyist"]
FOLLOW_UP = "바위가 왜 이렇게 까매요?"


def sentences(text):
    return len([s for s in re.split(r"(?<=[.!?])\s*", text or "") if s.strip()])


async def run(client, purpose, artworks, comparisons):
    live_config.LIVE_INTRO = "as_written"
    profile = {"region": "europe", "age_group": "20-29", "language": "ko", "visit_purpose": purpose}
    conv = make_conversation(profile, artworks, comparisons)
    config = live_config.handsfree_config(profile, artworks, conv.verified_comparisons)
    async with client.aio.live.connect(model=live_config.LIVE_MODEL, config=config) as session:
        intro = await one_turn(session, conv, CUE.format(title=artworks[ART]["title_en"]))
        follow = await one_turn(session, conv, FOLLOW_UP)
    sent = []
    while not conv.to_browser.empty():
        kind, msg = conv.to_browser.get_nowait()
        if isinstance(msg, dict) and msg.get("type") == "suggested_questions":
            sent = msg["questions"]
    return intro, follow, sent


def main():
    artworks, comparisons = load_artworks(), load_comparisons()
    artworks[ART] = {**artworks[ART], **SAMPLE}
    client = make_client()
    for purpose in TYPES:
        print(f"== {purpose}")
        try:
            intro, follow, sent = asyncio.run(run(client, purpose, artworks, comparisons))
        except Exception as e:
            print(f"  오류: {str(e)[:200]}")
            continue
        original = SAMPLE[f"intro_{purpose}"]
        first_q = SAMPLE[f"questions_{purpose}"].split("|")[0]
        print(f"  소개({intro['speech_s']}초) [유형 원문 그대로: {as_written(intro['answer'], original)}]: {intro['answer']}")
        print(f"  화면 추천 질문: {sent or '(없음)'}")
        last = [x for x in re.split(r"(?<=[.!?])\s*", intro["answer"].strip()) if x][-1:]
        print(f"  소개 마지막 문장(추천 질문 제안): {last}")
        print(f"  후속 답({follow['speech_s']}초, {sentences(follow['answer'])}문장): {follow['answer']}")


if __name__ == "__main__":
    main()
