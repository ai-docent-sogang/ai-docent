"""Priority pointing selection. Frames stay in memory; no Gemini title fallback."""
import asyncio
import base64
import binascii
import math
import os
import time
from types import SimpleNamespace


# Only independently verified pointing results can seed this short-lived cache.
RECENT_ARTWORK_SECONDS = 30


def point_coordinates(value):
    if not isinstance(value, dict):
        raise ValueError("point required")
    result = {}
    for axis in ("x", "y"):
        v = value.get(axis)
        if type(v) not in (int, float) or not math.isfinite(v) or not 0 <= v <= 1:
            raise ValueError("invalid point")
        result[axis] = v
    return result


class PointingSelection:
    def __init__(self, conversation, client, session):
        self.conversation = conversation
        self.client = client
        self.session = session
        self.task = None
        self.closed = False
        self.resume_requested = False
        self.recognizer = None

    def emit(self, **data):
        if not self.closed:
            self.conversation.to_browser.put_nowait(("text", data))

    async def handle(self, data):
        state = self.conversation.state
        kind = data["type"]
        if kind == "auto_resume":
            self.resume_requested = True
            if not state["pointing_pending"]:
                self.resume()
            return
        if kind == "pointing_start":
            self.resume_requested = False
            state["pointing_locked"] = True
            state["pointing_artwork"] = ""
            state["pointing_detail"] = None
            state["latest_frame"] = state["last_jpeg"] = None
            return
        if kind != "pointing_capture" or state["pointing_pending"]:
            return
        try:
            point = point_coordinates(data.get("point"))
            direction = data.get("direction")
            if direction is not None:
                direction = {key: point_coordinates(direction.get(key)) for key in ("from", "to")}
            encoded = data.get("jpeg")
            if not isinstance(encoded, str) or not 0 < len(encoded) <= 4_000_000:
                raise ValueError("invalid image size")
            jpeg = base64.b64decode(encoded, validate=True)
            if not jpeg.startswith(b"\xff\xd8"):
                raise ValueError("invalid JPEG")
        except (ValueError, TypeError, AttributeError, binascii.Error):
            self.emit(type="pointing_result", ok=False, message="Please capture the pointing gesture again.")
            return
        state["pointing_locked"] = state["pointing_pending"] = True
        state["pointing_artwork"] = ""
        state["pointing_detail"] = None
        state["latest_frame"] = state["last_jpeg"] = None
        self.resume_requested = False
        self.task = asyncio.create_task(self.recognize(jpeg, {"point": point, "direction": direction}))

    def resume(self):
        state = self.conversation.state
        state["pointing_locked"] = False
        state["pointing_artwork"] = ""
        state["latest_frame"] = state["last_jpeg"] = None
        self.resume_requested = False
        self.emit(type="auto_resumed")

    async def recognize(self, jpeg, pointing):
        state = self.conversation.state
        started = time.monotonic()
        detail_enabled = os.environ.get("LIVE_POINTING_DETAIL", "").lower() == "on"
        if detail_enabled:
            print("[Pointing Detail] capture received", flush=True)
        try:
            model = os.environ.get("GEMINI_MODEL", "").strip()
            if not model:
                raise ValueError("GEMINI_MODEL required")
            if self.recognizer is None:
                from ..artwork_recognizer import ArtworkRecognizer
                self.recognizer = ArtworkRecognizer(self.conversation.artworks)
            detail = None
            # Opt-in for the local experiment; normal recognition is unchanged.
            if detail_enabled:
                from ..pointing_detail import detail_context
                reuse_enabled = any(os.environ.get(flag, "").lower() == "on"
                                    for flag in ("LIVE_POINTING_DETAIL_REUSE", "LIVE_POINTING_DETAIL_V6"))
                cache = state.get("pointing_verified")
                recent = (cache["artwork_id"] if reuse_enabled and cache
                          and cache["artwork_id"] == state["artwork_id"]
                          and started - cache["at"] <= RECENT_ARTWORK_SECONDS else None)
                if (recent is None and reuse_enabled
                        and os.environ.get("LIVE_POINTING_DETAIL_V6", "").lower() == "on"
                        and os.environ.get("LIVE_POINTING_DETAIL_V7", "").lower() == "on"):
                    hint = state.get("pointing_live_hint")
                    if (hint and hint["artwork_id"] == state["artwork_id"]
                            and started - hint["at"] <= RECENT_ARTWORK_SECONDS):
                        recent = hint["artwork_id"]
                        print(f"[Pointing Detail] artwork_context=LIVE_CANDIDATE artwork={recent}", flush=True)
                found, target = await asyncio.to_thread(
                    self.recognizer.recognize_detail, jpeg, self.client, model, pointing,
                    **({"recent_artwork": recent} if reuse_enabled else {}))
                detail = detail_context(found, target, self.conversation.artworks)
                status = "SUCCESS" if detail is not None else ("SKIPPED" if target == "none" else "NO_MATCH")
                elapsed = round((time.monotonic() - started) * 1000)
                print(f"[Pointing Detail] artwork={found} target={target} "
                      f"db_match={status} elapsed_ms={elapsed}", flush=True)
            else:
                found = await asyncio.to_thread(self.recognizer.recognize, jpeg, self.client, model, pointing)
            if self.closed:
                return
            valid = found in self.conversation.artworks
            state["pointing_artwork"] = found if valid else ""
            # Clear the previous selection on failure so follow-up questions cannot use stale facts.
            if not valid:
                state["artwork_id"] = ""
                state["pointing_verified"] = None
                state["pointing_live_hint"] = None
            state["comparison_id"] = ""
            context = self.conversation.answer_tool_call(
                SimpleNamespace(name="report_current_artwork", args={"artwork_id": found}), via="pointing")
            self.emit(type="pointing_result", ok=valid, artwork_id=found if valid else "unknown",
                      elapsed_ms=round((time.monotonic() - started) * 1000),
                      message="Pointing artwork selected." if valid else
                      "I could not identify it confidently. Lower your hand, then point again.")
            if detail_enabled:
                if valid and not getattr(self.recognizer, "detail_reused", False):
                    state["pointing_verified"] = {"artwork_id": found, "at": time.monotonic()}
                    print(f"[Pointing Detail] artwork_context=VERIFIED artwork={found}", flush=True)
                # Selection is not a visitor utterance. Keep it server-side for the next facts lookup.
                state["pointing_detail"] = {"artwork_id": found, **detail} if detail is not None else None
                print(f"[Pointing Detail] narration=WAIT_FOR_QUESTION target={target}", flush=True)
                return
            session = self.session()
            if session is not None:
                from google.genai import types
                import json
                cue = (
                    "Apply the introduction rules using its introduced and returned_from_another_painting flags: "
                )
                await session.send_client_content(
                    turns=types.Content(role="user", parts=[types.Part(text=
                        "Pointing recognition result (authoritative; do not infer a different artwork). "
                        "Use this result directly without calling report_current_artwork again. "
                        + cue + json.dumps(context, ensure_ascii=False))]), turn_complete=True)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            if detail_enabled:
                print(f"[Pointing Detail] ERROR type={type(exc).__name__}", flush=True)
            state["pointing_artwork"] = state["artwork_id"] = ""
            state["comparison_id"] = ""
            state["pointing_detail"] = None
            state["pointing_verified"] = None
            state["pointing_live_hint"] = None
            self.emit(type="pointing_result", ok=False,
                      message="Recognition unavailable. Please lower your hand and point again.")
        finally:
            state["pointing_pending"] = False
            if self.resume_requested and not self.closed:
                self.resume()

    async def close(self):
        self.closed = True
        if self.task and not self.task.done():
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
