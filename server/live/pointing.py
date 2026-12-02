"""Priority pointing selection. Frames stay in memory; no Gemini title fallback."""
import asyncio
import base64
import binascii
import math
import os
import time
from types import SimpleNamespace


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
        try:
            model = os.environ.get("GEMINI_MODEL", "").strip()
            if not model:
                raise ValueError("GEMINI_MODEL required")
            if self.recognizer is None:
                from ..artwork_recognizer import ArtworkRecognizer
                self.recognizer = ArtworkRecognizer(self.conversation.artworks)
            found = await asyncio.to_thread(self.recognizer.recognize, jpeg, self.client, model, pointing)
            if self.closed:
                return
            valid = found in self.conversation.artworks
            state["pointing_artwork"] = found if valid else ""
            # Clear the previous selection on failure so follow-up questions cannot use stale facts.
            if not valid:
                state["artwork_id"] = ""
            state["comparison_id"] = ""
            context = self.conversation.answer_tool_call(
                SimpleNamespace(name="report_current_artwork", args={"artwork_id": found}), via="pointing")
            self.emit(type="pointing_result", ok=valid, artwork_id=found if valid else "unknown",
                      elapsed_ms=round((time.monotonic() - started) * 1000),
                      message="Pointing artwork selected." if valid else
                      "I could not identify it confidently. Lower your hand, then point again.")
            session = self.session()
            if session is not None:
                from google.genai import types
                import json
                await session.send_client_content(
                    turns=types.Content(role="user", parts=[types.Part(text=
                        "Pointing recognition result (authoritative; do not infer a different artwork). "
                        "Use this result directly without calling report_current_artwork again. "
                        "Apply the introduction rules using its introduced and returned_from_another_painting flags: "
                        + json.dumps(context, ensure_ascii=False))]), turn_complete=True)
        except asyncio.CancelledError:
            raise
        except Exception:
            state["pointing_artwork"] = state["artwork_id"] = ""
            state["comparison_id"] = ""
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
