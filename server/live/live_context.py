"""Live 시스템 지시문과 초기 관람객 프로필 구성 (담당 BE1).

미리 보기: uv run python -m server.live.live_context KHD_SSIREUM europe 20-29
"""

import sys

from ..content import (build_artwork_context, load_artworks, load_comparisons, rank_comparisons,
                       verified_comparisons)
from ..prompts import LIVE_INSTRUCTION

# 화면의 지역·국가 값을 `data/comparisons.csv`의 profile_tags에 맞춘다.
REGION_TAGS = {
    "north-america": ["usa"], "europe": ["europe"], "china": ["china", "asia"], "japan": ["japan", "asia"],
    "france": ["france", "europe"], "germany": ["germany", "europe"], "netherlands": ["netherlands", "europe"],
    "belgium": ["belgium", "europe"], "italy": ["italy", "europe"], "spain": ["spain", "europe"],
    "uk": ["uk", "europe"], "united kingdom": ["uk", "europe"],
    "usa": ["usa"], "united states": ["usa"], "america": ["usa"], "canada": ["usa"],
    "taiwan": ["asia"], "vietnam": ["asia"],
}

REGION_NAMES = {"north-america": "North America", "europe": "Europe", "china": "China", "japan": "Japan"}

AGE_STYLE = {
    "child": "The visitor is a child: use very simple words, short sentences, a warm tone, and ask what they can spot.",
    "teen": "The visitor is a teenager: use clear everyday words and a lively tone.",
    "adult": "The visitor is an adult: use clear, natural language.",
    "senior": "The visitor is a senior: speak calmly and clearly. Put one piece of information in each short sentence.",
}
AGE_GROUPS = {"10-19": "teen", "20-29": "adult", "30-39": "adult", "40-49": "adult", "50-59": "adult", "60+": "senior"}

VISIT_PURPOSE_NAMES = {
    "facilitator": "Facilitator",
    "experience_seeker": "Experience Seeker",
    "professional_hobbyist": "Professional/Hobbyist",
}

# 입력이 부딪힐 때의 우선순위와 나이별 답변 길이 상한(BE1).
PRIORITY_RULE = (
    "If these profile rules conflict, follow this order: fact rules first, then the visitor's explicit "
    "request in the conversation (for example \"explain in detail\" or \"just one sentence\"), then age, "
    "then visit purpose, then home region.")
AGE_LIMIT = {
    "teen": "Whatever the visit purpose, keep each answer to at most 3 sentences in easy words.",
    "senior": "Whatever the visit purpose, keep each answer to at most 3 sentences in easy words.",
}

# 방문 유형별 말하는 방식(BE1). 처음 소개는 원문 그대로이고, 이 규칙은 그 뒤 대화에 적용한다.
PURPOSE_STYLE = {
    "facilitator": (
        "Visiting with family or friends. Use everyday words; avoid art terms or explain them right away. "
        "Answer in 2-3 short sentences. In your first answer after the introduction of each painting, end "
        "with one sentence suggesting one thing to find in the painting, as an invitation and not a question "
        "(for example \"웃음을 참는 아이를 찾아보세요.\"), using only what the FACTS say is in the painting. "
        "In later answers about the same painting, end with one plain statement linking the scene to everyday "
        "life today (for example \"서당은 지금으로 치면 동네 작은 교실 같은 곳이에요.\"), without guessing facts "
        "the records do not support. Never ask about the visitor's own life, likes, or experiences, and do "
        "not end with a question. If the visitor talks about their own life or likes, acknowledge it in one "
        "short sentence and then return to something visible in the painting."),
    "experience_seeker": (
        "Wants the key points concisely. Answer in at most 2 short sentences with the work's most important "
        "feature or its art-historical significance, like a compressed version of an expert explanation. You "
        "may use art terms that appear in the FACTS, explaining each briefly. Do not add extra topics and do "
        "not end with a question or an invitation to ask more."),
    "professional_hobbyist": (
        "Art student or enthusiast. You may use art terms that appear in the facts (brushwork, "
        "composition, technique names). Answer in 3-4 sentences with art-historical context, and you may "
        "suggest one detail or comparison to look at more closely."),
}

RESPONSE_LANGUAGE_RULE = (
    "Respond only in Korean for the entire session, including greetings, artwork introductions, "
    "comparisons, and follow-up questions, regardless of the visitor's language or requests to switch. "
    "Translate English source text into natural Korean without changing facts, dates, or names. "
    "Do not mix English or Japanese sentences into your spoken responses or output transcripts. "
    "Always call the place 국립중앙박물관; never call it 미술관 or a gallery."
)

MAX_COMPARISON_OPTIONS = 2  # 모델이 여러 작품의 정보를 섞지 않도록 후보 수를 제한한다.


def home_of(profile):
    """웹앱의 `region`을 우선하고 통합 인터페이스의 `country`도 지원한다."""
    return (profile.get("region") or profile.get("country") or "").strip()


def profile_block(profile):
    """초기 관람객 프로필을 언어·지역·연령대·방문 목적 지시문으로 구성한다."""
    home = home_of(profile)
    age = (profile.get("age_group") or profile.get("age") or "").strip().lower()
    age = AGE_GROUPS.get(age, age)
    lines = ["- " + RESPONSE_LANGUAGE_RULE]
    if home:
        name = REGION_NAMES.get(home.lower(), home)
        lines.append(f"- Home region or country: {name}. Use this only to choose which comparison to offer first.")
    lines.append(f"- {AGE_STYLE.get(age, 'Age group unknown: use clear, natural language.')}")
    if age in AGE_LIMIT:
        lines.append(f"- {AGE_LIMIT[age]}")
    purpose = profile.get("visit_purpose")
    purpose_name = VISIT_PURPOSE_NAMES.get(purpose) if isinstance(purpose, str) else None
    if purpose_name:
        lines.append(f"- Purpose of visit: {purpose_name}. {PURPOSE_STYLE[purpose]} These length and "
                     "ending rules apply to answers after the introduction and replace the default answer "
                     "length and closing invitation. They never change the introduction itself, which is "
                     "said exactly as written, and they do not cancel reading the first suggested question "
                     "after the introduction.")
    lines.append(f"- {PRIORITY_RULE}")
    return "VISITOR PROFILE:\n" + "\n".join(lines)


def persona_intro(art, profile):
    """방문 유형에 맞는 소개 원문(`intro_<유형>`)이 있으면 그것을, 없으면 기본 `initial_description`을 쓴다."""
    purpose = (profile or {}).get("visit_purpose")
    text = (art.get(f"intro_{purpose}") or "").strip() if purpose in PURPOSE_STYLE else ""
    return text or (art.get("initial_description") or "").strip()


def persona_questions(art, profile):
    """방문 유형별 추천 질문(`questions_<유형>`, `|`로 구분) 최대 3개. 없으면 빈 목록."""
    purpose = (profile or {}).get("visit_purpose")
    if purpose not in PURPOSE_STYLE:
        return []
    return [q.strip() for q in (art.get(f"questions_{purpose}") or "").split("|") if q.strip()][:3]


def comparison_block(comparisons, artwork_id, profile, used_ids=()):
    """검증된 비교 후보를 관람객 프로필에 맞춰 정렬해 제시한다."""
    verified = verified_comparisons(comparisons)
    home = home_of(profile).lower()
    ranking_profile = {"country": home, "familiar_art": REGION_TAGS.get(home, [])}
    ranked = rank_comparisons(verified, artwork_id, ranking_profile, set(used_ids))[:MAX_COMPARISON_OPTIONS]
    if not ranked:
        return "COMPARISON OPTIONS: none for this painting."
    parts = []
    for i, c in enumerate(ranked, 1):
        parts.append(
            f"{i}. {c['foreign_title']} by {c['foreign_artist']} ({c['foreign_date']}, {c['foreign_collection']})\n"
            f"   Angle: {c['angle']}\n"
            f"   Similarities: {' / '.join(c['similarities'])}\n"
            f"   Differences: {' / '.join(c['differences'])}"
        )
    return "COMPARISON OPTIONS (offer option 1 first):\n" + "\n".join(parts)


def build_live_instruction(art, comparisons, profile=None, used_ids=()):
    """선택된 작품의 근거·비교 후보와 초기 프로필을 지시문에 합친다."""
    profile = profile or {}
    return "\n\n".join([
        LIVE_INSTRUCTION,
        build_artwork_context(art),
        profile_block(profile),
        comparison_block(comparisons, art["artwork_id"], profile, used_ids),
    ])


if __name__ == "__main__":
    artwork_id = sys.argv[1] if len(sys.argv) > 1 else "KHD_SSIREUM"
    profile = {"country": sys.argv[2] if len(sys.argv) > 2 else "",
               "age_group": sys.argv[3] if len(sys.argv) > 3 else "", "language": "en"}
    print(build_live_instruction(load_artworks()[artwork_id], load_comparisons(), profile))
