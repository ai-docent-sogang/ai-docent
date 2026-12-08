"""Gemini Live 연결 설정과 handsfree 도구 선언 (담당 FE1)."""
import os

from google.genai import types

from .live_context import AGE_GROUPS, build_live_instruction, profile_block
from ..prompts import LIVE_INSTRUCTION
from ..question_labels import MODEL_LABEL_GUIDE, MODEL_LABELS, MODEL_OUTCOME_GUIDE, MODEL_OUTCOMES

from .. import focus_catalog

UNKNOWN = "unknown"

# 잘못된 환경 변수에는 경고를 남기고 기본값으로 서버를 시작한다.
def _env_text(name, default):
    return os.environ.get(name, "").strip() or default


def _env_int(name, default):
    try:
        return int(os.environ.get(name, "").strip() or default)
    except ValueError:
        print(f"[live] {name} 값이 숫자가 아니라 기본값 {default}을 쓴다")
        return default


def _env_float(name, default):
    try:
        return float(os.environ.get(name, "").strip() or default)
    except ValueError:
        print(f"[live] {name} 값이 숫자가 아니라 기본값 {default}을 쓴다")
        return default


def _env_choice(name, default, allowed):
    """대소문자 구분 없이 비교하고 `allowed`에 정의된 값을 반환한다."""
    value = _env_text(name, default)
    for ok in allowed:
        if value.lower() == ok.lower():
            return ok
    print(f"[live] {name}={value}는 {'/'.join(allowed)} 가운데 없다. 기본값 {default}로 간다")
    return default


LIVE_MODEL = _env_text("LIVE_MODEL", "gemini-3.8-live")
LIVE_VOICE = _env_text("LIVE_VOICE", "Kore")


PURPOSE_VOICES = {
    "facilitator": _env_text("LIVE_VOICE_FACILITATOR", "Sulafat"),
    "experience_seeker": _env_text("LIVE_VOICE_EXPERIENCE_SEEKER", "Laomedeia"),
    "professional_hobbyist": _env_text("LIVE_VOICE_PROFESSIONAL_HOBBYIST", "Charon"),
}
AGE_VOICES = {
    "teen": _env_text("LIVE_VOICE_TEEN", ""),
    "adult": _env_text("LIVE_VOICE_ADULT", ""),
    "senior": _env_text("LIVE_VOICE_SENIOR", ""),
}


def voice_for_visit(profile):
    """An explicit age override takes precedence over the visit-purpose voice."""
    age = profile.get("age_group") or profile.get("age")
    age_voice = AGE_VOICES.get(AGE_GROUPS.get(age, age)) if isinstance(age, str) else None
    purpose = profile.get("visit_purpose")
    purpose_voice = PURPOSE_VOICES.get(purpose) if isinstance(purpose, str) else None
    return age_voice or purpose_voice or LIVE_VOICE


# 짧은 추임새를 발화로 감지하는 빈도를 줄인다. Live 문서의 종료 무음 권장 범위는 500~800ms다.
# SDK 필드는 google-genai 2.34.0의 AutomaticActivityDetection·StartSensitivity 참고.
LIVE_START_SENSITIVITY = _env_choice("LIVE_START_SENSITIVITY", "LOW", ("LOW", "HIGH"))
LIVE_SILENCE_MS = _env_int("LIVE_SILENCE_MS", 700)
LIVE_PREFIX_MS = _env_int("LIVE_PREFIX_MS", 300)

# handsfree 프레임 전송 시점
# - every는 모든 프레임을 전송한다.
# - on_speech는 연결 직후 첫 프레임과 음성·텍스트 질문 시작 시 최신 프레임을 전송한다.
FRAME_POLICY = _env_choice("LIVE_FRAME_POLICY", "every", ("every", "on_speech"))

# 작품 사실을 주는 시점
# - per_question은 질문마다 lookup_facts로 조회한다. 조회 유무가 "질문 여부"의 기준이 된다.
# - per_artwork는 작품이 바뀔 때 한 번에 준다(조회 왕복이 없어 질문당 약 1초 빠르다).
LIVE_FACTS = _env_choice("LIVE_FACTS", "per_question", ("per_question", "per_artwork"))

# 작품 인식 직후 기본 설명 (담당 BE1, 실행 계획 v2 ①)
# 설명문은 FE3의 DB(initial_description)를 사용한다. 내용·연도는 유지하고 한국어로 전달한다.
# - as_written(기본): 내용을 생략하거나 추가하지 않고 한국어로 번역한다
# - short / medium: 예전 30초 해설을 모델이 줄이던 방식(11/28 테스트용, 연도 오류가 있어 기본값에서 뺐다)
LIVE_INTRO = _env_choice("LIVE_INTRO", "as_written", ("as_written", "short", "medium", "full"))

INTRO_LENGTH = {
    "as_written": "give a faithful Korean translation of the complete INITIAL DESCRIPTION without shortening or adding facts",
    "short": ("two short sentences: the first gives the title, artist, and the year or century it was "
              "painted; the second points out one thing to notice"),
    "medium": ("three short sentences: title, artist, and the year or century it was painted; one thing to "
               "notice; and one sentence on the technique or meaning"),
    "full": "say the whole INITIAL DESCRIPTION, keeping its content and order",
}

# Live가 작품을 못 알아보면(unknown) 기준 이미지 검색(server/artwork_recognizer.py)으로 한 번 더 판단한다.
# on이면 `uv sync --extra recognition`이 필요하다. 기본은 off(Live의 판단만 쓴다).
RECOGNIZER_FALLBACK = _env_choice("LIVE_RECOGNIZER_FALLBACK", "off", ("off", "on"))

# Safari가 다시 로드할 때도 소켓 종료가 누락될 수 있어 handsfree 무응답 연결을 닫는다.
PHONE_IDLE_S = _env_float("LIVE_PHONE_IDLE_S", 30)


def env_summary_line():
    """API 키를 제외한 Live 설정을 시작 로그에 표시한다."""
    return (f"[live] model={LIVE_MODEL} voice={LIVE_VOICE} frame_policy={FRAME_POLICY} "
            f"start={LIVE_START_SENSITIVITY} silence={LIVE_SILENCE_MS}ms "
            f"prefix={LIVE_PREFIX_MS}ms idle={PHONE_IDLE_S:g}s facts={LIVE_FACTS} "
            f"recognizer_fallback={RECOGNIZER_FALLBACK} intro={LIVE_INTRO}")


_config_line_printed = False


def print_live_config():
    """서버 시작 시 Live 설정을 한 번 출력한다."""
    global _config_line_printed
    if not _config_line_printed:
        _config_line_printed = True
        print(env_summary_line(), flush=True)


# 아래 두 신호는 서버에서 생성하므로 관람객 발화 이력에서 제외한다.
RECONNECT_CUE = ("[The connection to the visitor dropped for a moment and you lost the earlier conversation. "
                 "Do not greet or introduce yourself again. Say in one short sentence that you are back, "
                 "and invite the visitor to continue.]")

GREETING_CUE = ("[The visitor has just started the tour and is listening. Greet them briefly in one "
                "sentence as the docent of 국립중앙박물관, then in one more short sentence invite them to point "
                "the camera at a painting they want to hear about. Do not ask where they are from or what art "
                "they like (they already chose this on the start screen). Do not describe any painting yet.]")


def speech_config(voice=None):
    """두 모드의 공통 음성 설정 (google-genai 2.34.0의 SpeechConfig 참고)."""
    return types.SpeechConfig(voice_config=types.VoiceConfig(
        prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice or LIVE_VOICE)))


def live_config(art, profile, used_ids, comparisons, *, collect_focus=False, voice=None):
    """버튼으로 발화 범위를 지정하는 push 모드 연결 설정."""
    instruction = build_live_instruction(art, comparisons, profile, used_ids)
    tools = None
    if collect_focus:
        instruction += ("\n" + focus_instruction() + "\nCurrent focus options: " + focus_options(art["artwork_id"])
                        + "\nReport each question using report_question before answering.")
        tools = [types.Tool(function_declarations=[
            _question_declaration(lookup=False, collect_focus=True), _evidence_declaration()])]
    return types.LiveConnectConfig(
        response_modalities=["AUDIO"],
        speech_config=speech_config(voice),
        system_instruction=instruction,
        tools=tools,
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
        # 버튼을 누른 동안에만 음성을 보내므로 자동 감지를 끈다.
        # Live API의 수동 감지 모드는 activityStart·activityEnd로 경계를 알리고 audioStreamEnd는 생략한다.
        realtime_input_config=types.RealtimeInputConfig(
            automatic_activity_detection=types.AutomaticActivityDetection(disabled=True),
        ),
        session_resumption=types.SessionResumptionConfig(),
        # 음성 전용 세션의 15분 제한을 피하도록 문서 예시의 기본 압축 설정을 사용한다.
        context_window_compression=types.ContextWindowCompressionConfig(
            sliding_window=types.SlidingWindow()),
    )


def _question_declaration(lookup=None, *, collect_focus=False):
    """질문마다 부르는 도구. per_question이면 사실 조회 창구, per_artwork이면 기록 보고다."""
    lookup = LIVE_FACTS == "per_question" if lookup is None else lookup
    return types.FunctionDeclaration(
        name="lookup_facts" if lookup else "report_question",
        description=(
            "Call once per visitor question, before you answer. Report how you classified the question "
            + ("and get the verified facts for the current artwork; answer only from the result."
               if lookup else "and whether you can answer it from the verified facts.")),
        parameters=types.Schema(type=types.Type.OBJECT, required=["label"], properties={
            "label": types.Schema(type=types.Type.STRING, enum=list(MODEL_LABELS),
                                  description=MODEL_LABEL_GUIDE),
            **({
            "focus": types.Schema(type=types.Type.STRING, enum=list(focus_catalog.all_focus_ids()),
                                  description="Target. Pick a current artwork option, a shared category, or other."),
            "topic": types.Schema(type=types.Type.STRING, enum=list(focus_catalog.TOPICS),
                                  description="Use only for other; omit if no exact allowed match. Never copy visitor information."),
            } if collect_focus else {}),
            "outcome": types.Schema(type=types.Type.STRING, enum=list(MODEL_OUTCOMES),
                                    description=MODEL_OUTCOME_GUIDE),
        }))


def _evidence_declaration():
    return types.FunctionDeclaration(
        name="report_question_evidence",
        behavior=types.Behavior.NON_BLOCKING,
        description=("After the last word of your spoken answer, silently record whether the verified "
                     "facts supported the visitor's core question and whether you actually answered it. "
                     "Finish speaking before calling. Do not speak again after the call."),
        parameters=types.Schema(type=types.Type.OBJECT, required=["evidence"], properties={
            "evidence": types.Schema(type=types.Type.STRING, enum=["sufficient", "insufficient", "unknown"]),
            "can_answer": types.Schema(type=types.Type.BOOLEAN,
                                       description="False if the spoken reply did not answer the core question"),
            "personal_data": types.Schema(type=types.Type.BOOLEAN,
                                          description="True if the question includes any name identifying a visitor, address, contact details or other personal information. If unsure, omit."),
        }))


def focus_options(artwork_id):
    return ", ".join(f"{e['id']}: {e['name_ko']}" for e in focus_catalog.elements_for(artwork_id))


def focus_instruction():
    return ("Use the current artwork options for the question's focus. After you finish speaking an "
            "answer to a question you looked up or reported, call report_question_evidence once before "
            "ending your turn. Report whether you answered the visitor's actual question from the "
            "verified facts. Do not speak again after this call. "
            "Never put names, locations or visitor details in tool arguments.")


def handsfree_tools(artworks, verified_comparisons, *, collect_focus=False):
    """작품·비교 보고 도구를 선언하고 ID를 카탈로그의 값으로 제한한다."""
    return [types.Tool(function_declarations=[
        types.FunctionDeclaration(
            name="report_current_artwork",
            description=("Report which exhibition artwork the visitor's camera currently shows. "
                         "Returns the verified facts and comparison options for that artwork."),
            parameters=types.Schema(type=types.Type.OBJECT, required=["artwork_id"], properties={
                "artwork_id": types.Schema(
                    type=types.Type.STRING, enum=sorted(artworks) + [UNKNOWN],
                    description='One id from the EXHIBITION list, or "unknown" if you cannot tell.'),
            })),
        types.FunctionDeclaration(
            name="report_comparison",
            description=("Report the foreign painting you are about to compare with the current artwork. "
                         "Only ids returned by report_current_artwork for the current artwork are valid."),
            parameters=types.Schema(type=types.Type.OBJECT, required=["comparison_id"], properties={
                "comparison_id": types.Schema(
                    type=types.Type.STRING, enum=sorted(verified_comparisons),
                    description="A comparison_id from the current artwork's comparison options."),
            })),
        _question_declaration(collect_focus=collect_focus),
        *([_evidence_declaration()] if collect_focus else []),
    ])]


def handsfree_instruction(profile, artworks, *, collect_focus=False):
    """공통 지시문과 프로필에 전시작 목록과 도구 사용 규칙을 추가한다.

    관람 중 작품이 바뀔 때마다 도구 응답으로 작품 근거와 비교 후보를 제공한다.
    """
    exhibition = "\n".join(f"- {art_id}: {art['title_en']}" for art_id, art in artworks.items())
    return "\n\n".join([
        LIVE_INSTRUCTION,
        profile_block(profile),
        "EXHIBITION (the only artworks in this gallery):\n" + exhibition,
        "HOW THIS CONVERSATION WORKS:\n"
        "- You receive the visitor's camera images every few seconds and hear them continuously. "
        "There is no button: speak naturally, and stop if the visitor starts talking.\n"
        "- At the start, greet once briefly and ask where the visitor is from and what kind of art "
        "they enjoy. Do not describe a painting before you have looked at the camera.\n"
        "- Before you talk about a painting, look at the latest camera image and call "
        "report_current_artwork with its id. Call it again whenever the painting in view changes. "
        + ("The function result names the artwork and gives COMPARISON OPTIONS. Facts come from "
           "lookup_facts, not from this result. "
           if LIVE_FACTS == "per_question" else
           "The function result contains the ARTWORK facts and COMPARISON OPTIONS; answer only from "
           "that result. ")
        + "The EXHIBITION list gives titles only, not facts.\n"
        "- When report_current_artwork identifies a painting with \"introduced\": false, introduce it right "
        "away without waiting for a question. Base the introduction only on its INITIAL DESCRIPTION. "
        "Length: " + INTRO_LENGTH[LIVE_INTRO] + ". Say it only in Korean. "
        "Do not add any detail that is not in the INITIAL DESCRIPTION. Say years and centuries exactly as "
        "written there; never change a number. "
        "If there is no INITIAL DESCRIPTION, say only the title, artist, and period from the result. "
        "If the result has suggested_questions, end the introduction with exactly this one sentence, "
        "putting the first suggested question in it exactly as written: 예를 들어 \"(first suggested question)\" "
        "같은 것도 물어보실 수 있어요. Do not change its wording and do not read the others. Otherwise, if "
        "the introduction does not already end with a question or an invitation (for example "
        "\"감상해 보세요\"), add one separate short sentence inviting "
        "them to ask about anything they are curious about; it does not count toward the sentence limit. "
        "When \"introduced\" is true, do not introduce the painting again on your own. If "
        "\"returned_from_another_painting\" is true, say one short sentence welcoming them back to this "
        "painting by its title and ask if they have any other questions; otherwise just continue the "
        "conversation. If the visitor asks to hear the introduction again, give it again from the "
        "INITIAL DESCRIPTION.\n"
        '- If you are not sure which painting is in view, call report_current_artwork with "unknown" '
        "and kindly ask the visitor to point the camera at the painting. Never guess between two works.\n"
        "- Before you start a comparison with a foreign painting, call report_comparison with its "
        "comparison_id from the latest COMPARISON OPTIONS. Do not compare with anything else.\n"
        + ("- Whenever the visitor asks you something about the artwork, call lookup_facts before you "
           "answer: once per question, with the label that fits it. Answer only from its result. If it "
           "does not hold the answer, say you do not have it. The facts are valid for that one question "
           "only: for every later question about the artwork, call lookup_facts again, even if you "
           "think you remember the answer. Greetings and small talk need no call.\n"
           if LIVE_FACTS == "per_question" else
           "- Whenever the visitor asks you something, call report_question before you answer: once per "
           "question, with the label that fits what they asked for and the outcome you are about to give. "
           "This is for the museum's own records and never changes what you say.\n")
        +
        ((focus_instruction() + "\n") if collect_focus else "") +
        ("- A deliberate pointing gesture is only a silent selection, never a question. "
         "Do not narrate, acknowledge, or ask a follow-up merely because the visitor points. "
         "On an actual visitor question, the question tool may return pointing_detail with a verified fact. "
         "For questions like 'what is this?' or '이거 뭐야?', use that selected detail instead of guessing "
         "from the camera. Explicit questions about other subjects take precedence. "
         "Never mention the internal selection or tool.\n"
         if os.environ.get("LIVE_POINTING_DETAIL", "").lower() == "on" else "")
        + "- Never read ids, labels, or function names aloud.\n"
        "- When the visitor only makes a short backchannel or filler (for example \"mm-hmm\", \"yeah, I see\", "
        "\"uh-huh\"), talks to themselves, or talks with someone else, do not respond at all: produce no "
        "words. Never announce, explain, or describe that you are staying silent. "
        "A short \"yes\" or \"okay\" right after you asked a question is an answer to it, not a filler. "
        "Speak only when they ask you something or clearly talk to you.",
    ])


def handsfree_config(profile, artworks, verified_comparisons, *, collect_focus=False, voice=None):
    """음성 감지와 작품 보고 도구를 사용하는 handsfree 모드 연결 설정."""
    return types.LiveConnectConfig(
        response_modalities=["AUDIO"],
        speech_config=speech_config(voice),
        system_instruction=handsfree_instruction(profile, artworks, collect_focus=collect_focus),
        tools=handsfree_tools(artworks, verified_comparisons, collect_focus=collect_focus),
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
        realtime_input_config=types.RealtimeInputConfig(
            # 무음까지 연속 전송하므로 Gemini가 발화의 끝을 감지할 수 있다.
            automatic_activity_detection=types.AutomaticActivityDetection(
                disabled=False,
                start_of_speech_sensitivity=types.StartSensitivity(f"START_SENSITIVITY_{LIVE_START_SENSITIVITY}"),
                silence_duration_ms=LIVE_SILENCE_MS,
                prefix_padding_ms=LIVE_PREFIX_MS,
            ),
            # 발화 사이에 들어온 카메라 프레임도 턴에 포함한다.
            turn_coverage=types.TurnCoverage.TURN_INCLUDES_AUDIO_ACTIVITY_AND_ALL_VIDEO,
        ),
        session_resumption=types.SessionResumptionConfig(),
        # 음성·영상 세션의 2분 제한을 피하도록 압축을 사용한다.
        context_window_compression=types.ContextWindowCompressionConfig(
            sliding_window=types.SlidingWindow()),
    )


