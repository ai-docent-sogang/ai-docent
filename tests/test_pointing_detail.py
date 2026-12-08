"""Offline checks: one localization call, existing DB facts, Live cue and fallback."""
import io
import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PIL import Image
from server.artwork_crop import locate_artwork
from server.artwork_recognizer import ArtworkRecognizer
from server.content import load_artworks
from server.pointing_detail import TARGETS, NAMED_LANDMARKS, EXTRA_TARGETS, ARTWORK_NAMES, VISUAL_CUES, scoped_prompt, candidate_targets, detail_context
from server.live.pointing import PointingSelection


class DetailTests(unittest.TestCase):
    def test_existing_db(self):
        artworks = load_artworks()
        for target, (artwork_id, _, _) in TARGETS.items():
            if target in NAMED_LANDMARKS or target in EXTRA_TARGETS:
                continue
            with self.subTest(target=target):
                result = detail_context(artwork_id, target, artworks)
                self.assertIn(result["fact"], artworks[artwork_id]["key_facts"])
                self.assertIsNone(detail_context("unknown", target, artworks))
                self.assertIsNone(detail_context(artwork_id, "none", artworks))
        self.assertIsNone(detail_context("JS_INWANG", "candy_vendor", artworks))

    def test_named_rocks_schema_and_db_fail_closed(self):
        client = Mock()
        for target, (artwork_id, anchor, label) in TARGETS.items():
            with self.subTest(target=target):
                client.models.generate_content.return_value.text = json.dumps(
                    {"box_2d": [0, 0, 1000, 1000], "detail_target": target})
                with Image.new("RGB", (100, 100)) as image:
                    self.assertEqual(locate_artwork(client, "mock", image, "finger", detail=True),
                                     ((0, 0, 1, 1), target))
                schema = client.models.generate_content.call_args.kwargs["config"].response_json_schema
                self.assertIn(target, schema["properties"]["detail_target"]["enum"])
                self.assertIsNone(detail_context(artwork_id, target, {artwork_id: {"key_facts": []}}))
                synthetic = anchor + " (test fixture)"
                self.assertEqual(detail_context(artwork_id, target,
                    {artwork_id: {"key_facts": [synthetic]}}), {"target": label, "fact": synthetic})
                other = "KHD_SSIREUM" if artwork_id != "KHD_SSIREUM" else "JS_INWANG"
                self.assertIsNone(detail_context(other, target, {other: {"key_facts": [synthetic]}}))
                self.assertIsNone(detail_context(artwork_id, target, {artwork_id: {"key_facts": [synthetic, synthetic]}}))

    def test_v8_scoped_candidates(self):
        self.assertEqual(set(TARGETS), set(VISUAL_CUES))
        self.assertEqual(len(TARGETS), 34)
        for owner, count in (("KHD_SSIREUM", 10), ("KHD_SEODANG", 10), ("JS_INWANG", 14)):
            with self.subTest(owner=owner):
                allowed = candidate_targets(owner)
                self.assertEqual(len(allowed), count)
                prompt = scoped_prompt(owner)
                self.assertIn(ARTWORK_NAMES[owner], prompt)
                client = Mock()
                client.models.generate_content.return_value.text = json.dumps(
                    {"box_2d": [0, 0, 1000, 1000], "detail_target": allowed[0], "same_artwork": True})
                with Image.new("RGB", (100, 100)) as image:
                    locate_artwork(client, "mock", image, "finger", detail=True, recent_artwork=owner)
                schema = client.models.generate_content.call_args.kwargs["config"].response_json_schema
                self.assertEqual(set(schema["properties"]["detail_target"]["enum"]), {"none", *allowed})
                for target in TARGETS:
                    self.assertEqual(f"{target} (" in prompt, target in allowed)

    def test_v8_team_db_if_supplied(self):
        from pathlib import Path
        path = os.environ.get("POINTING_TEST_ARTWORKS")
        if not path:
            self.skipTest("Set POINTING_TEST_ARTWORKS to the updated team CSV")
        artworks = load_artworks(Path(path))
        for target, (owner, _, _) in TARGETS.items():
            with self.subTest(target=target):
                self.assertIsNotNone(detail_context(owner, target, artworks))

    def test_one_call_and_invalid_target(self):
        client = Mock()
        client.models.generate_content.return_value.text = json.dumps(
            {"box_2d": [0, 0, 1000, 1000], "detail_target": "candy_vendor"})
        with Image.new("RGB", (100, 100)) as image:
            self.assertEqual(locate_artwork(client, "mock", image, "finger", detail=True),
                             ((0, 0, 1, 1), "candy_vendor"))
            client.models.generate_content.assert_called_once()
            client.models.generate_content.return_value.text = '{"box_2d": [], "detail_target":"fake"}'
            self.assertEqual(locate_artwork(client, "mock", image, "finger", detail=True), (None, "none"))

    def test_unclear_detail_keeps_artwork_box(self):
        client = Mock()
        client.models.generate_content.return_value.text = json.dumps(
            {"box_2d": [100, 200, 900, 800], "detail_target": "none"})
        with Image.new("RGB", (100, 100)) as image:
            self.assertEqual(locate_artwork(client, "mock", image, "finger", detail=True),
                             ((.2, .1, .8, .9), "none"))
        prompt = client.models.generate_content.call_args.kwargs["contents"][1]
        self.assertIn("Failure of TASK 2 must not invalidate TASK 1", prompt)
        self.assertIn("entire indicated artwork", prompt)
        client.models.generate_content.assert_called_once()

    def test_thresholds_preserve_unknown(self):
        buf = io.BytesIO()
        Image.new("RGB", (100, 100)).save(buf, "JPEG")
        rec = ArtworkRecognizer({})
        hit = {"artwork_id": "ref", "score": .59}
        rec.__dict__["candidates"] = (SimpleNamespace(search=lambda *a, **kw: [hit]), {"ref": "KHD_SSIREUM"})
        with patch("server.artwork_recognizer.locate_artwork", return_value=((0, 0, 1, 1), "candy_vendor")) as locate:
            self.assertEqual(rec.recognize_detail(buf.getvalue(), None, "mock", {}), ("unknown", "none"))
            hit["score"] = .60
            self.assertEqual(rec.recognize_detail(buf.getvalue(), None, "mock", {}), ("KHD_SSIREUM", "candy_vendor"))
            self.assertTrue(locate.call_args.kwargs["detail"])
            locate.return_value = ((0, 0, 1, 1), "none")
            self.assertEqual(rec.recognize_detail(buf.getvalue(), None, "mock", {}), ("KHD_SSIREUM", "none"))
            locate.return_value = (None, "spectator_hand")
            self.assertEqual(rec.recognize_detail(buf.getvalue(), None, "mock", {}), ("unknown", "none"))


    def test_relaxed_threshold_only_on_verified_agreement(self):
        buf = io.BytesIO()
        Image.new("RGB", (100, 100)).save(buf, "JPEG")
        rec = ArtworkRecognizer(load_artworks())
        hit = {"artwork_id": "ref", "score": .45}
        rec.__dict__["candidates"] = (SimpleNamespace(search=lambda *a, **kw: [hit]), {"ref": "KHD_SSIREUM"})
        with patch.dict(os.environ, {"LIVE_POINTING_DETAIL_RELAXED": "on"}), patch(
                "server.artwork_recognizer.locate_artwork", return_value=((0, 0, 1, 1), "candy_vendor")) as locate:
            self.assertEqual(rec.recognize_detail(buf.getvalue(), None, "mock", {}), ("KHD_SSIREUM", "candy_vendor"))
            hit["score"] = .449
            self.assertEqual(rec.recognize_detail(buf.getvalue(), None, "mock", {}), ("unknown", "none"))
            hit["score"] = .59
            locate.return_value = ((0, 0, 1, 1), "white_mist")
            self.assertEqual(rec.recognize_detail(buf.getvalue(), None, "mock", {}), ("unknown", "none"))
            locate.return_value = ((0, 0, 1, 1), "none")
            self.assertEqual(rec.recognize_detail(buf.getvalue(), None, "mock", {}), ("unknown", "none"))


    def test_recent_context_requires_current_top1_and_verified_detail(self):
        buf = io.BytesIO()
        Image.new("RGB", (100, 100)).save(buf, "JPEG")
        rec = ArtworkRecognizer(load_artworks())
        hit = {"artwork_id": "inwang", "score": .2595}
        rec.__dict__["candidates"] = (SimpleNamespace(search=lambda *a, **kw: [hit]),
                                     {"inwang": "JS_INWANG", "other": "LIM_GANGSAN"})
        with patch("server.artwork_recognizer.locate_artwork",
                   return_value=((0, 0, 1, 1), "dark_rock")) as locate:
            def recognize(recent):
                return rec.recognize_detail(buf.getvalue(), None, "mock", {}, recent_artwork=recent)
            self.assertEqual(recognize(None), ("unknown", "none"))
            self.assertEqual(recognize("JS_INWANG"), ("JS_INWANG", "dark_rock"))
            self.assertTrue(rec.detail_reused)
            hit["artwork_id"] = "other"
            self.assertEqual(recognize("JS_INWANG"), ("unknown", "none"))
            hit["artwork_id"] = "inwang"
            locate.return_value = ((0, 0, 1, 1), "none")
            self.assertEqual(recognize("JS_INWANG"), ("unknown", "none"))
            locate.return_value = (None, "dark_rock")
            self.assertEqual(recognize("JS_INWANG"), ("unknown", "none"))


    def test_v6_scoped_schema_and_cross_work_rejection(self):
        client = Mock()
        client.models.generate_content.return_value.text = json.dumps(
            {"box_2d": [0, 0, 1000, 1000], "detail_target": "candy_vendor", "same_artwork": True})
        with Image.new("RGB", (100, 100)) as image:
            self.assertEqual(locate_artwork(client, "mock", image, "finger", detail=True,
                recent_artwork="JS_INWANG"), ((0, 0, 1, 1), "none", True))
        config = client.models.generate_content.call_args.kwargs["config"]
        self.assertNotIn("candy_vendor", config.response_json_schema["properties"]["detail_target"]["enum"])
        self.assertIn("cheongpung_valley", config.response_json_schema["properties"]["detail_target"]["enum"])
        self.assertIn("same_artwork", config.response_json_schema["required"])

    def test_v6_reuse_without_db_or_dino_and_recheck(self):
        buf = io.BytesIO()
        Image.new("RGB", (100, 100)).save(buf, "JPEG")
        rec = ArtworkRecognizer({})
        search = Mock(return_value=[{"artwork_id": "other", "score": .8}])
        rec.__dict__["candidates"] = (SimpleNamespace(search=search), {"other": "KHD_SSIREUM"})
        with patch.dict(os.environ, {"LIVE_POINTING_DETAIL_V6": "on", "LIVE_POINTING_DETAIL_RELAXED": "on"}), patch(
                "server.artwork_recognizer.locate_artwork",
                return_value=((0, 0, 1, 1), "skirt_rock", True)) as locate:
            def recognize():
                return rec.recognize_detail(buf.getvalue(), None, "mock", {}, recent_artwork="JS_INWANG")
            self.assertEqual(recognize(), ("JS_INWANG", "skirt_rock"))
            self.assertTrue(rec.detail_reused)
            search.assert_not_called()
            locate.return_value = ((0, 0, 1, 1), "skirt_rock", False)
            self.assertEqual(recognize(), ("KHD_SSIREUM", "none"))
            self.assertFalse(rec.detail_reused)
            search.assert_called_once()
            locate.return_value = (None, "skirt_rock", True)
            self.assertEqual(recognize(), ("unknown", "none"))


class LiveDetailTests(unittest.IsolatedAsyncioTestCase):
    async def test_cache_expiry_and_no_refresh(self):
        from asyncio import Queue
        import time
        state = {"pointing_locked": True, "pointing_pending": True, "pointing_artwork": "",
                 "artwork_id": "JS_INWANG", "comparison_id": ""}
        c = SimpleNamespace(state=state, artworks=load_artworks(), to_browser=Queue(),
                            answer_tool_call=Mock(return_value={}))
        p = PointingSelection(c, None, lambda: None)
        p.recognizer = SimpleNamespace(detail_reused=True, recognize_detail=Mock(
            return_value=("JS_INWANG", "dark_rock")))
        anchor = {"artwork_id": "JS_INWANG", "at": time.monotonic()}
        state["pointing_verified"] = anchor
        with patch.dict(os.environ, {"LIVE_POINTING_DETAIL": "on", "GEMINI_MODEL": "mock",
                                     "LIVE_POINTING_DETAIL_REUSE": "on"}):
            await p.recognize(b"mock", {})
            self.assertEqual(p.recognizer.recognize_detail.call_args.kwargs["recent_artwork"], "JS_INWANG")
            self.assertIs(state["pointing_verified"], anchor)
            anchor["at"] -= 31
            await p.recognize(b"mock", {})
            self.assertIsNone(p.recognizer.recognize_detail.call_args.kwargs["recent_artwork"])
            anchor["at"] = time.monotonic()
            state["artwork_id"] = "KHD_SSIREUM"
            await p.recognize(b"mock", {})
            self.assertIsNone(p.recognizer.recognize_detail.call_args.kwargs["recent_artwork"])
        await p.close()

    async def test_v7_live_hint_first_point_and_invalidation(self):
        import time
        from asyncio import Queue
        from server.live.live_conversation import LiveConversation
        c = object.__new__(LiveConversation)
        c.state = {"pointing_locked": False, "pointing_pending": False, "pointing_artwork": "",
                   "artwork_id": "", "comparison_id": "", "pointing_detail": None}
        c.artworks = load_artworks()
        c.to_browser = Queue()
        c.introduced = set()
        c.vlog = Mock()
        c.save_resume = Mock()
        c.visit = SimpleNamespace(used_comparison_ids=[])
        c.profile = {}
        c.comparisons = []
        c.verified_comparisons = {}
        p = PointingSelection(c, None, lambda: None)
        p.recognizer = SimpleNamespace(detail_reused=True, recognize_detail=Mock(
            return_value=("JS_INWANG", "dark_rock")))
        def report(artwork):
            return c.answer_tool_call(SimpleNamespace(name="report_current_artwork", args={"artwork_id": artwork}))
        with patch.dict(os.environ, {"LIVE_POINTING_DETAIL": "on", "GEMINI_MODEL": "mock",
                                     "LIVE_POINTING_DETAIL_V6": "on", "LIVE_POINTING_DETAIL_V7": "on"}):
            report("JS_INWANG")
            hint = c.state["pointing_live_hint"]
            self.assertIsNone(c.state.get("pointing_verified"))
            await p.handle({"type": "pointing_start"})
            await p.recognize(b"mock", {})
            self.assertEqual(p.recognizer.recognize_detail.call_args.kwargs["recent_artwork"], "JS_INWANG")
            self.assertIs(c.state["pointing_live_hint"], hint)
            self.assertIsNone(c.state.get("pointing_verified"))
            report("JS_INWANG")
            self.assertIs(c.state["pointing_live_hint"], hint)
            p.resume()
            hint["at"] = time.monotonic() - 31
            await p.recognize(b"mock", {})
            self.assertIsNone(p.recognizer.recognize_detail.call_args.kwargs["recent_artwork"])
            report("unknown")
            self.assertIsNone(c.state["pointing_live_hint"])
            report("KHD_SSIREUM")
            self.assertEqual(c.state["pointing_live_hint"]["artwork_id"], "KHD_SSIREUM")
        await p.close()

    async def test_silent_selection_and_question_lookup(self):
        from server.live.live_conversation import LiveConversation
        from server.live import live_config
        from asyncio import Queue
        artworks = load_artworks()
        c = object.__new__(LiveConversation)
        c.state = {"pointing_locked": True, "pointing_pending": True, "pointing_artwork": "",
                   "artwork_id": "", "comparison_id": "", "pointing_detail": None}
        c.artworks = artworks
        c.to_browser = Queue()
        c.introduced = set()
        c.vlog = Mock()
        c.save_resume = Mock()
        c.visit = SimpleNamespace(used_comparison_ids=[])
        c.profile = {}
        c.comparisons = []
        c.verified_comparisons = {}
        session = Mock()
        p = PointingSelection(c, None, lambda: session)
        with patch.dict(os.environ, {"LIVE_POINTING_DETAIL": "on", "GEMINI_MODEL": "mock"}):
            p.recognizer = SimpleNamespace(recognize_detail=lambda *a: ("KHD_SSIREUM", "candy_vendor"))
            await p.recognize(b"mock", {"point": {"x": .4, "y": .3}})
            session.send_client_content.assert_not_called()
            p.resume()
            question = SimpleNamespace(name="lookup_facts", args={"label": "detail"})
            result = c.answer_tool_call(question)
            self.assertIn("어린 엿장수", result["pointing_detail"]["fact"])
            self.assertIn("silent selection", live_config.handsfree_instruction({}, artworks))
            await p.handle({"type": "pointing_start"})
            self.assertIsNone(c.state["pointing_detail"])
            p.recognizer = SimpleNamespace(recognize_detail=lambda *a: ("KHD_SSIREUM", "none"))
            await p.recognize(b"mock", {})
            session.send_client_content.assert_not_called()
            self.assertNotIn("pointing_detail", c.answer_tool_call(question))
            p.recognizer = SimpleNamespace(recognize_detail=lambda *a: ("KHD_SSIREUM", "spectator_hand"))
            await p.recognize(b"mock", {})
            p.resume()
            self.assertIn("엄지손가락 위치", c.answer_tool_call(question)["pointing_detail"]["fact"])
            c.answer_tool_call(SimpleNamespace(name="report_current_artwork", args={"artwork_id": "JS_INWANG"}))
            self.assertNotIn("pointing_detail", c.answer_tool_call(question))
        await p.close()
