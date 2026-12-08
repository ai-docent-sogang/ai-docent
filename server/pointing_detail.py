"""Experimental pointing targets. Historical facts always come from artworks.csv."""
# Only labels and lookup anchors, not a second factual database.
TARGETS = {
    "candy_vendor": ("KHD_SSIREUM", "어린 엿장수", "엿장수"),
    "spectator_hand": ("KHD_SSIREUM", "엄지손가락 위치", "오른쪽 아래 관중의 손"),
    "dark_rock": ("JS_INWANG", "적묵법을 사용했다", "검은 암벽"),
    "white_mist": ("JS_INWANG", "옅은 먹과 종이의 여백", "밝은 안개"),
}

# Named rock landmarks: visual cues from the National Museum of Korea's annotated
# illustration (checked 2026-12-08; source attribution + no derivatives).
# https://www.museum.go.kr/files/zin/curator_288_6.jpg
# No image copied; the DB remains the only narration source.
NAMED_ROCKS = {
    "tiger_rock": ("JS_INWANG", "범바위", "범바위"),
    "elephant_rock": ("JS_INWANG", "코끼리바위", "코끼리바위"),
    "skirt_rock": ("JS_INWANG", "치마바위", "치마바위"),
    "train_rock": ("JS_INWANG", "기차바위", "기차바위"),
    "buchim_rock": ("JS_INWANG", "부침바위", "부침바위"),
}
NAMED_LANDMARKS = {
    **NAMED_ROCKS,
    "suseong_valley": ("JS_INWANG", "수성동 계곡", "수성동 계곡"),
    "seoul_wall": ("JS_INWANG", "한양 성곽", "한양 성곽"),
    "cheongpung_valley": ("JS_INWANG", "청풍계", "청풍계"),
}
TARGETS.update(NAMED_LANDMARKS)

# Visual labels and unique lookup anchors from the supplied team artworks.csv.
# No historical explanation is duplicated here; narration is retrieved from key_facts.
EXTRA_TARGETS = {
    "wrestlers": ("KHD_SSIREUM", "한 사람의 다리가 공중에", "씨름꾼"),
    "wrestling_belt": ("KHD_SSIREUM", "국가기록원은 그림 속 씨름을 바씨름", "씨름 끈"),
    "shoes": ("KHD_SSIREUM", "신발 두 켤레", "신발"),
    "gat": ("KHD_SSIREUM", "검은 모자는 갓", "갓"),
    "topknot": ("KHD_SSIREUM", "묶은 상투", "상투"),
    "braided_boy": ("KHD_SSIREUM", "댕기머리 소년", "댕기머리 소년"),
    "fan": ("KHD_SSIREUM", "부채를 든 인물들", "부채"),
    "spectators": ("KHD_SSIREUM", "관중은 몸을 앞으로", "관중"),
    "teacher": ("KHD_SEODANG", "교사는 훈장", "훈장"),
    "crying_student": ("KHD_SEODANG", "국사편찬위원회는 우는 아이", "우는 학동"),
    "switch": ("KHD_SEODANG", "가느다란 막대 모양의 회초리", "회초리"),
    "banggeon": ("KHD_SEODANG", "검은 네모난 모자는 방건", "방건"),
    "desk": ("KHD_SEODANG", "전통 책상인 서안", "서안"),
    "daenim": ("KHD_SEODANG", "복식 소품인 대님", "대님"),
    "student_braid": ("KHD_SEODANG", "전통적인 머리 모양인 댕기머리", "댕기머리"),
    "open_book": ("KHD_SEODANG", "전통적인 책 장정 방식", "펼쳐진 책"),
    "laughing_student": ("KHD_SEODANG", "다른 학동들은 웃거나", "웃는 학동"),
    "mouth_covering_student": ("KHD_SEODANG", "손으로 입을 가린 아이", "입을 가린 학동"),
    "trees": ("JS_INWANG", "나무는 붓의 옆면", "나무와 소나무"),
    "house": ("JS_INWANG", "제작 목적과 앞쪽 집의 정체", "그림 아래쪽 집"),
    "inscription": ("JS_INWANG", "신미윤월하완", "글씨"),
    "seals": ("JS_INWANG", "두 개의 사각 인장", "인장"),
}
TARGETS.update(EXTRA_TARGETS)

VISUAL_CUES = {
    "candy_vendor": "standing child at far left carrying a tray suspended from the neck",
    "spectator_hand": "painted hand of seated lower-right spectator; not face or torso",
    "wrestlers": "two intertwined wrestlers at center, one raised leg",
    "wrestling_belt": "visible narrow wrestling cord around central wrestlers' arm and thigh",
    "shoes": "two pairs of shoes lying on ground at right",
    "gat": "black wide-brimmed hat worn or placed on ground",
    "topknot": "hair tied in a knot on top of a bare-headed spectator",
    "braided_boy": "lower central boy seen from behind, head slightly turned left",
    "fan": "handheld fan among left spectators",
    "spectators": "other seated or leaning spectators, excluding specific detailed targets",
    "teacher": "adult seated at upper center behind low desk",
    "crying_student": "crouching child lower center wiping tears",
    "switch": "thin rod near teacher's desk",
    "banggeon": "black square headwear of teacher",
    "desk": "low desk in front of teacher",
    "daenim": "visible ankle tie at crying child's trouser hem; not entire leg",
    "student_braid": "visible long braided hair of student",
    "open_book": "open book on floor among students; do not infer title or binding",
    "laughing_student": "student visibly smiling or laughing, not covering mouth",
    "mouth_covering_student": "student visibly covering mouth with hand",
    "dark_rock": "dark ink rocky mountain face, exact named landmark uncertain",
    "white_mist": "pale ink or white negative-space mist inside painting",
    "tiger_rock": "rounded flat rock atop the isolated far-left peak",
    "elephant_rock": "small outcrop on ridge immediately left of main dark cliff",
    "skirt_rock": "largest dark cliff slightly left of center, summit face",
    "train_rock": "dark connected ridge upper right behind brighter foreground ridge",
    "buchim_rock": "small rounded rock near left part of top of dark upper-right ridge",
    "suseong_valley": "bright watercourse lower left of main cliff",
    "seoul_wall": "dotted line along descending ridge right of main cliff",
    "cheongpung_valley": "narrow bright watercourse mid-right between rocks",
    "trees": "painted trees or pine foliage, not mountain surface",
    "house": "small building partly hidden by vegetation at bottom",
    "inscription": "written characters at upper right",
    "seals": "two small square seals below the inscription",
}
ARTWORK_NAMES = {
    "KHD_SSIREUM": "Kim Hong-do's Ssireum (wrestling)",
    "KHD_SEODANG": "Kim Hong-do's Seodang (village school)",
    "JS_INWANG": "Jeong Seon's Inwang Jesaekdo",
}
TASK = (
    "TASK 1 - Localize the entire indicated artwork, not the small pointed detail. "
    "Exclude display, frame and surrounding UI. Return box_2d as "
    "[ymin, xmin, ymax, xmax], integers normalized to 0-1000. "
    "Return an empty box only if the intended artwork cannot be localized. "
    "TASK 2 - Independently identify the visual detail indicated by the index fingertip "
    "and its projected direction. Use the supplied original-image coordinates and "
    "relative location within the artwork; do not classify the real finger. "
)
RULES = (
    "Choose a specific object over its enclosing person or landscape only if visibly "
    "supported by the pointing direction. If small details cannot be resolved, use a "
    "broader eligible target only when clear, otherwise none. Prefer a named rock "
    "to dark_rock only when position and shape agree. Keep valleys distinct from mist. "
    "If direction is unclear, outside the artwork, between competing details, or "
    "points elsewhere, return detail_target=none. Do not guess from artwork title "
    "or most prominent feature. Failure of TASK 2 must not invalidate TASK 1."
)


def _cues(artwork_id):
    return ARTWORK_NAMES[artwork_id] + ": " + "; ".join(
        f"{target} ({VISUAL_CUES[target]})" for target, (owner, _, _) in TARGETS.items()
        if owner == artwork_id) + ". "


TARGET_PROMPT = TASK + "".join(_cues(owner) for owner in ARTWORK_NAMES) + RULES


def detail_context(artwork_id, target, artworks):
    """Fail closed for unknown target, wrong artwork or missing/ambiguous DB fact."""
    if target not in TARGETS or artwork_id not in artworks:
        return None
    expected, anchor, label = TARGETS[target]
    if expected != artwork_id:
        return None
    facts = [fact for fact in artworks[artwork_id]["key_facts"] if anchor in fact]
    if len(facts) != 1:
        return None
    return {"target": label, "fact": facts[0]}


def candidate_targets(artwork_id=None):
    return [target for target, (owner, _, _) in TARGETS.items()
            if artwork_id is None or owner == artwork_id]


def scoped_prompt(artwork_id):
    return (TASK + _cues(artwork_id) + RULES
            + " The previously reported artwork candidate is " + ARTWORK_NAMES[artwork_id]
            + ". Set same_artwork=true only if visible visual evidence confirms that the "
              "indicated artwork is still this painting. Do not assume it from context; "
              "the candidate can be wrong. If different or uncertain, set same_artwork=false "
              "and detail_target=none. Still return the full artwork box if visible.")
