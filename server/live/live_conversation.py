"""관람 한 번의 턴 기억·작품/비교 함수 응답·관람 기록. 담당: FE1.

소켓과 재연결은 live.py가 관리한다. 이 객체는 연결마다 하나씩 만들고,
화면에 보낼 결과는 to_browser 큐에 넣는다. 음성·프레임은 저장하지 않는다.
"""
import asyncio
import os
import time
from types import SimpleNamespace

from .. import focus_catalog, session as sessions
from ..content import build_artwork_context, rank_comparisons, verified_comparisons
from . import live_config
from .live_config import UNKNOWN
from .live_context import (MAX_COMPARISON_OPTIONS, REGION_TAGS, comparison_block, home_of, persona_intro,
                           persona_questions)
from .live_transcript import comparison_in_transcript
from ..question_labels import GROUPS, normalize_label, normalize_outcome


def comparison_display(comparison_id, verified_comparisons):
    """화면에 필요한 비교 작품 제목·작가·소장처·출처 URL을 반환한다."""
    pair = verified_comparisons.get(comparison_id)
    if pair is None:
        return {}
    return {"foreign_title": pair["foreign_title"], "foreign_artist": pair["foreign_artist"],
            "foreign_collection": pair["foreign_collection"], "foreign_url": pair["foreign_url"]}


def ranked_comparison_ids(artwork_id, profile, used_ids, verified_comparisons):
    """comparison_block과 같은 순서의 비교 ID를 반환한다. 정렬 변경 시 두 함수를 함께 수정한다."""
    # comparison_block과 같은 지역 해석·정렬을 사용해 후보 설명과 ID 순서를 맞춘다.
    country = home_of(profile).lower()
    ranking_profile = {"country": country, "familiar_art": REGION_TAGS.get(country, [])}
    ranked = rank_comparisons(list(verified_comparisons.values()), artwork_id, ranking_profile,
                              set(used_ids))[:MAX_COMPARISON_OPTIONS]
    return [c["comparison_id"] for c in ranked]


def artwork_card(art, *, collect_focus=False):
    """작품 사실 없이 누구인지만 알려 주는 카드. per_question에서 사실은 lookup_facts로만 나간다."""
    return (f"ARTWORK: {art['title_en']}\nArtist: {art['artist']}\nDate: {art['date']}\n"
            "Facts are not included. Call lookup_facts when the visitor asks about it."
            + (f"\nCurrent focus options: {live_config.focus_options(art['artwork_id'])}" if collect_focus else ""))


class LiveConversation:
    def __init__(self, *, mode, artwork_id, profile, visit, artworks, comparisons,
                 resume_store, vlog, saved=None):
        self.mode = mode
        self.introduced = set()   # 기본 설명을 이미 한 작품
        self.profile = profile
        self.visit = visit
        self.artworks = artworks
        self.comparisons = comparisons
        # app.py가 주입한 목록에서 한 번만 거른다. 도구 선언·함수 결과·화면이 함께 쓴다.
        # artworks는 켜진 작품만 담겨 오므로(server/on_view.py) 끈 작품의 비교쌍도 함께 빠진다.
        self.verified_comparisons = {
            c["comparison_id"]: c for c in verified_comparisons(comparisons)
            if c.get("artwork_id") in self.artworks}
        self.resume_store = resume_store
        self.vlog = vlog
        # 느린 폰 전송이 Gemini 읽기를 막지 않게 소켓 중계가 이 큐를 따로 비운다.
        self.to_browser = asyncio.Queue()
        # 연결별 상태. 재연결 시 Gemini 세션만 바꾸고 현재 작품과 턴 정보를 유지한다.
        self.state = {"pointing_locked": False, "pointing_pending": False, "pointing_artwork": "", "pointing_detail": None, "session": None, "handle": saved["handle"] if saved else None, "turn_open": False,
                 "heard": "", "said": "",
                 "artwork_id": artwork_id, "comparison_id": "",
                 # 폰이 마지막으로 무언가 보낸 시각(죽은 연결 판단, handsfree)
                 "last_input": time.monotonic(),
                 # on_speech 정책: 들고 있는 최신 사진, 이 Gemini 연결에서 첫 사진을 넘겼는지
                 "latest_frame": None, "first_frame_sent": False, "turn_frame_sent": False,
                 # 가장 최근 사진(메모리에만). Live가 unknown이라고 할 때 인식 보조가 쓴다.
                 "last_jpeg": None,
                 # 이번 턴에 report_comparison이 불렸는지(받아쓰기로 비교를 찾을지 정할 때 쓴다)
                 "comparison_called": False,
                 # 받아쓰기 거르기: 아직 들고 있는 꼬리, 걸러 낸 모델 속 글(턴이 끝나면 로그에 적는다)
                 "said_hold": "", "said_leak": "",
                 # 인사 턴이 아직 끝나지 않았다(handsfree). 그동안 사진은 들고만 있는다.
                 "opening_turn": False,
                 # 이번 턴에 report_question이 보고한 질문 유형과 답변 결과
                 "label": "", "outcome": "", "question": None, "interrupted": False,
                 # 이번 턴에 작품 사실을 실제로 조회했는가. 질문 여부의 기준이다(lookup_facts).
                 "grounded": False,
                 # 질문/첫 음성 시각과 채널, 현재 연결의 누적 사용량을 추적한다.
                 "heard_at": None, "first_audio_at": None, "channel": "", "usage": None,
                 "usage_seen": {}, "speech_end_at": None}

    def push_said(self, text):
        """걸러 낸 뒤 남은 답변 받아쓰기를 폰에 보내고 관람 기억에 쌓는다."""
        if text:
            self.state["said"] += text
            self.to_browser.put_nowait(("text", {"type": "said", "text": text}))

    def save_resume(self):
        """재개 핸들·지금 작품을 저장소에 남긴다. 폰 WS가 끊겨도 다음 연결이 이어 쓴다."""
        if sessions.get_session(self.visit.session_id) is not self.visit:
            return  # END VISIT 이후 늦게 도착한 Gemini 메시지가 기억을 되살리지 않게 한다.
        if self.state["handle"] or self.state["artwork_id"]:
            self.resume_store[self.visit.session_id] = {
                "handle": self.state["handle"], "artwork_id": self.state["artwork_id"],
                "updated": time.time()}

    def first_audio_ms(self):
        """질문 종료 추정 시각부터 첫 음성까지의 간격(ms). 측정 불가 시 -1.

발화 종료 신호(END)가 없으면 마지막 받아쓰기 시각을 사용한다. 이 값은 실제 대기 시간보다 짧다.
답이 시작된 뒤에 온 END는 live.py가 기준으로 쓰지 않는다(11/24 기록의 0~9ms·음수 원인).
기준이 무엇이든 간격이 300ms 미만이거나 음수면 측정값을 버린다.
"""
        audio_at = self.state["first_audio_at"]
        base = self.state["speech_end_at"] or self.state["heard_at"]
        if not base or not audio_at:
            return -1
        gap_ms = int((audio_at - base) * 1000)
        # 간격이 비현실적으로 짧으면(받아쓰기나 END가 답 직전·직후에 처리된 것) 잴 수 없는 것으로 둔다.
        # 실측에서 함수를 거치지 않는 턴도 1.2초 아래로 내려가지 않았다. 11/24 기록의 300ms 미만
        # 12개는 모두 END 기준 값이었다(docs/FE1/관람기록_설계.md).
        if gap_ms < 300:
            return -1
        return gap_ms

    def record_question(self, *, completed=False):
        question = self.state["question"]
        heard = self.state["heard"].strip()
        if question is None and not heard:
            return
        if question is None:
            fields = dict(artwork_id=self.state["artwork_id"], label=self.state["label"] or "unknown", classified=False)
        else:
            fields = {k: v for k, v in question.items() if k not in ("can_answer", "personal_data")}
        finished_speech = (completed and not self.state["interrupted"]
                           and bool(self.state["said"].strip() or self.state["first_audio_at"]))
        if question:
            if finished_speech and question["can_answer"] is False:
                fields["answer"] = "unanswered"
            elif finished_speech and question["can_answer"] is True:
                fields["answer"] = "answered"
            else:
                fields["answer"] = "unknown"
        fields.update(channel=self.state["channel"] or "voice",
                      outcome=self.state["outcome"] or "unknown",
                      grounded=self.state["grounded"] and bool(self.state["said"].strip()) and bool(heard),
                      legacy_turn=bool(self.state["said"].strip()) and bool(heard),
                      first_audio_ms=self.first_audio_ms())
        self.vlog.event("question", **fields)
        if (question and question["personal_data"] is False and question["artwork_id"] in self.artworks
                and question["label"] in (*GROUPS["interest"], "other")):
            self.vlog.unanswered(fields, heard)

    def finish_pending(self, *, completed=False):
        """남은 질문을 기록하고 이번 턴의 질문 상태를 비운다. 연결이 끊기거나 관람이 끝날 때도 부른다."""
        self.record_question(completed=completed)
        self.state["question"] = None
        self.state["label"] = self.state["outcome"] = self.state["heard"] = ""
        self.state["grounded"] = self.state["interrupted"] = False
        self.state["heard_at"] = self.state["first_audio_at"] = self.state["speech_end_at"] = None
        self.state["channel"] = ""

    def remember_turn(self, *, completed=True):
        """완료된 답변과 작품·비교 정보를 관람 기억에 반영하고 질문 횟수를 기록한다."""
        said = self.state["said"].strip()
        if not said:
            # 라벨을 여기서 비우지 않는다. 실제 Gemini는 함수를 부른 직후 말 없는 turn_complete를 먼저
            # 보내고 답변은 그 뒤에 온다(11/20 실측: 호출 33.31초, 답변 음성 33~34초, 답변 끝 39.3초).
            # 이 자리에서 비우면 방금 적은 라벨과 grounded가 답변 턴에 닿기 전에 사라진다.
            # 한계: 추임새에 함수를 부르고 침묵하면 그 라벨이 다음 질문에 붙을 수 있다.
            # A completed audio response can have no output transcript. A silent tool turn cannot.
            if self.state["first_audio_at"] or self.state["interrupted"]:
                self.finish_pending(completed=completed)
            return
        if (self.mode == "handsfree" and not self.state["comparison_called"]
                and self.state["artwork_id"] in self.artworks):
            # Live가 함수를 부르지 않고 비교를 말한 턴. 답에 지금 작품의 비교쌍 제목이 나오면 같은 처리를 한다.
            cid = comparison_in_transcript(said, self.state["artwork_id"], self.verified_comparisons)
            if cid and cid not in self.visit.used_comparison_ids:
                print(f"[live] 함수 없이 말한 비교를 받아쓰기에서 찾음: {cid}")
                self.state["comparison_id"] = cid
                self.to_browser.put_nowait(("text", {
                    "type": "comparison", "comparison_id": cid, "artwork_id": self.state["artwork_id"],
                    "source": "transcript", **comparison_display(cid, self.verified_comparisons)}))
                self.vlog.event("comparison", artwork_id=self.state["artwork_id"], comparison_id=cid,
                                via="transcript")
        self.visit.record_turn(self.state["heard"].strip(), SimpleNamespace(
            artwork_id=self.state["artwork_id"], comparison_id=self.state["comparison_id"], reply=said))
        # 말을 한 턴은 모두 기록하되, 사실을 조회한 턴만 grounded=True다. 질문 수는 그 턴만 센다.
        # 라벨·결과는 Live가 보고한 값만 쓰고 답변 글에서 추론하지 않는다(docs/FE1/관람기록_설계.md).
        self.finish_pending(completed=completed)
        self.state["said"] = self.state["comparison_id"] = ""
        self.state["comparison_called"] = False

    def answer_tool_call(self, call, via="function"):
        """Live의 함수 호출 하나에 돌려줄 결과를 만들고, 폰에 알릴 것이 있으면 줄에 넣는다."""
        args = call.args or {}
        if call.name == "report_current_artwork":
            if self.state["pointing_locked"] and via != "pointing":
                chosen = self.state["pointing_artwork"]
                if not chosen:
                    return {"artwork_id": UNKNOWN, "instruction": "Pointing selection is pending or uncertain. Ask the visitor to point again. Do not identify a painting yourself."}
                args = {"artwork_id": chosen}
            artwork_id = str(args.get("artwork_id") or "")
            found = self.artworks.get(artwork_id)
            if found is None:
                # unknown이거나 목록 밖의 값. 지금 작품을 지우지 않는다(잠깐 다른 곳을 비춘 경우).
                self.state["pointing_verified"] = None
                self.state["pointing_live_hint"] = None
                self.vlog.event("artwork_unknown", via=via)
                return {"artwork_id": UNKNOWN,
                        "instruction": "You cannot tell which painting is in view. Do not describe any "
                                       "painting. Kindly ask the visitor to point the camera at the painting."}
            # 인식 직후 기본 설명은 작품마다 한 번만 한다(같은 작품을 다시 비춰도 반복하지 않는다).
            # 다른 작품을 보다가 돌아온 경우에만 한 문장으로 반긴다(잠깐 시선을 돌린 경우는 조용히 기다린다).
            previous = self.state["artwork_id"]
            if previous != artwork_id:
                self.state["pointing_detail"] = None
                self.state["pointing_verified"] = None
                self.state["pointing_live_hint"] = None
            introduced = artwork_id in self.introduced
            returned = introduced and bool(previous) and previous != artwork_id
            self.introduced.add(artwork_id)
            self.state["artwork_id"] = artwork_id
            if (via == "function" and not self.state["pointing_locked"]
                    and os.environ.get("LIVE_POINTING_DETAIL_V7", "").lower() == "on"):
                self.state["pointing_live_hint"] = {"artwork_id": artwork_id, "at": time.monotonic()}
                print(f"[Pointing Detail] artwork_context=LIVE_HINT artwork={artwork_id}", flush=True)
            if via == "recognizer":
                self.state["pointing_verified"] = {"artwork_id": artwork_id, "at": time.monotonic()}
            self.vlog.event("artwork_identified", artwork_id=artwork_id, via=via)
            self.save_resume()
            used = list(self.visit.used_comparison_ids)
            if self.state["comparison_id"]:
                used.append(self.state["comparison_id"])
            # 화면 표시 정보도 콘텐츠 목록에서 제공한다.
            self.to_browser.put_nowait(("text", {
                "type": "artwork", "artwork_id": artwork_id, "artwork_title": found["title_en"],
                "artist": found.get("artist", ""), "source": via}))
            questions = persona_questions(found, self.profile)
            if questions:
                # 방문 유형별 추천 질문을 화면 버튼으로 보낸다(BE1). 누르면 텍스트 질문으로 돌아온다.
                self.to_browser.put_nowait(("text", {
                    "type": "suggested_questions", "artwork_id": artwork_id, "questions": questions}))
            return {
                "artwork_id": artwork_id,
                "artwork": (artwork_card(found, collect_focus=self.vlog.on) if live_config.LIVE_FACTS == "per_question"
                            else build_artwork_context(found)),
                **({"focus_options": live_config.focus_options(artwork_id)} if self.vlog.on else {}),
                "introduced": introduced,
                "returned_from_another_painting": returned,
                # 다시 듣고 싶다고 할 때도 같은 소개를 할 수 있게 원문은 매번 넘긴다.
                # 방문 유형별 소개 원문이 있으면 그것을 쓴다(없으면 기본 원문).
                "initial_description": "INITIAL DESCRIPTION: " + persona_intro(found, self.profile),
                "suggested_questions": questions,
                "comparison_options": comparison_block(self.comparisons, artwork_id, self.profile, used),
                # comparison_options와 같은 순서. report_comparison에 넣을 값이다.
                "comparison_ids": ranked_comparison_ids(
                    artwork_id, self.profile, used, self.verified_comparisons),
            }
        if call.name == "report_comparison" and self.state["pointing_locked"] and not self.state["pointing_artwork"]:
            return {"ok": False, "error": "Pointing selection is uncertain. Ask the visitor to point again."}
        if call.name == "report_comparison":
            self.state["comparison_called"] = True   # 이 턴은 받아쓰기로 비교를 찾지 않는다
            comparison_id = str(args.get("comparison_id") or "")
            pair = self.verified_comparisons.get(comparison_id)
            if pair is None or pair["artwork_id"] != self.state["artwork_id"]:
                valid = [cid for cid, c in self.verified_comparisons.items()
                         if c["artwork_id"] == self.state["artwork_id"]]
                return {"ok": False,
                        "error": f"{comparison_id} is not a verified comparison for the current artwork "
                                 f"({self.state['artwork_id'] or 'none reported yet'}). Valid ids: {valid}. "
                                 "Do not make this comparison."}
            self.state["comparison_id"] = comparison_id
            # 비교 데이터도 콘텐츠 DB에서 받은 사실이므로 이 턴은 질문으로 센다(11/23 결정).
            # 같은 턴에 lookup_facts가 이미 라벨을 적었으면 그 값을 지키고, 없을 때만 comparison을 쓴다.
            self.state["grounded"] = True
            self.state["label"] = self.state["label"] or "comparison"
            self.to_browser.put_nowait(("text", {
                "type": "comparison", "comparison_id": comparison_id, "artwork_id": pair["artwork_id"],
                "source": "function",
                **comparison_display(comparison_id, self.verified_comparisons)}))
            self.vlog.event("comparison", artwork_id=pair["artwork_id"], comparison_id=comparison_id,
                            via="function")
            return {"ok": True, "comparison_id": comparison_id,
                    "foreign_painting": f"{pair['foreign_title']} by {pair['foreign_artist']} "
                                        f"({pair['foreign_date']}, {pair['foreign_collection']})",
                    "angle": pair["angle"], "similarities": pair["similarities"],
                    "differences": pair["differences"]}
        if call.name == "report_question_evidence":
            question = self.state["question"]
            if question is None:
                return {"ok": False}
            value = args.get("evidence")
            question["evidence"] = value if value in ("sufficient", "insufficient") else "unknown"
            can_answer = args.get("can_answer")
            question["can_answer"] = can_answer if type(can_answer) is bool else None
            personal_data = args.get("personal_data")
            question["personal_data"] = personal_data if type(personal_data) is bool else None
            return {"ok": True}
        if call.name in ("classify_question", "lookup_facts", "report_question"):
            label = normalize_label(args.get("label"))
            old = self.state.get("question")
            artwork_id = self.state["artwork_id"]
            if old is None or old["artwork_id"] != artwork_id or call.name == "classify_question":
                old = self.state["question"] = {
                    "artwork_id": artwork_id, "label": label, "classified": label != "unknown",
                    "focus": "other", "focus_level": "other", "focus_db": False,
                    "evidence": "unknown", "can_answer": None, "personal_data": None,
                }
            if label != "unknown":
                old.update(label=label, classified=True)
            if "focus" in args:
                focus, level, db = focus_catalog.resolve(artwork_id, args["focus"])
                old.update(focus=focus, focus_level=level, focus_db=db)
                if level != "other":
                    old.pop("topic", None)
            if old["focus_level"] == "other" and "topic" in args:
                if topic := focus_catalog.normalize_topic(args.get("topic")):
                    old["topic"] = topic
                else:
                    old.pop("topic", None)
            self.state["label"] = old["label"]
            if call.name != "classify_question":
                self.state["outcome"] = normalize_outcome(args.get("outcome"))
            # 가리킨 세부 오브제(#52)는 실제 질문 도구에만 붙인다. 분류만 하는 호출에는 주지 않는다.
            selected = self.state.get("pointing_detail")
            detail = ({"pointing_detail": selected,
                       "pointing_note": "Use this target for a visitor's deictic question (this / that / 여기 / 이거). "
                       "An explicit question about something else takes precedence. Answer only after a question."}
                      if call.name != "classify_question" and selected
                      and selected["artwork_id"] == self.state["artwork_id"]
                      and not self.state.get("pointing_pending") else {})
            if detail:
                print(f"[Pointing Detail] question_lookup target={selected['target']}", flush=True)
            if call.name != "lookup_facts":
                if call.name == "report_question" and self.mode == "handsfree":
                    self.state["grounded"] = True
                return {"ok": True, **detail}
            found = (None if self.state["pointing_locked"] and not self.state["pointing_artwork"]
                     else self.artworks.get(self.state["artwork_id"]))
            if found is None:
                # 작품이 아직 인식되지 않았다. 사실을 줄 수 없으므로 조회로 세지 않는다.
                return {"ok": False, "error": "No artwork is identified yet. Do not answer about any "
                                              "painting. Look at the camera and call report_current_artwork."}
            self.state["grounded"] = True
            return {"ok": True, "facts": build_artwork_context(found), **detail,
                    "note": "These facts are for this question only. Call lookup_facts again for the next one."}
        return {"ok": False, "error": f"unknown function {call.name}"}

