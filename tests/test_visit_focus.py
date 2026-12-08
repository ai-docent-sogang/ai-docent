"""Focus rollup and consented transcript regressions. No network or real visits."""
import asyncio
import csv
import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from server import focus_catalog, focus_stats, unanswered_log, visit_log


class VisitorFocusTests(unittest.TestCase):
    def test_catalog_matches_verified_facts(self):
        with open("data/artworks.csv", encoding="utf-8-sig") as csv_file:
            facts = {row["artwork_id"]: row["key_facts"] for row in csv.DictReader(csv_file)}
        catalog = focus_catalog.load()
        self.assertEqual(set(catalog["artworks"]), set(facts))
        self.assertEqual(len(facts), 11)
        for artwork, item in catalog["artworks"].items():
            for el in item["elements"]:
                self.assertIn(el["evidence"], facts[artwork])
        self.assertEqual(focus_catalog.resolve("JS_INWANG", "crying_student"), ("other", "other", False))

    def test_questions_without_lookup_count_once_and_keep_earlier_failure(self):
        first = dict(event="visit_start", age_band="middle")
        def question(focus, evidence, answer, **kw):
            return dict(event="question", artwork_id="KHD_SEODANG", label="meaning",
                        classified=True, grounded=False, focus=focus, evidence=evidence, answer=answer, **kw)
        unknown = question("crying_student", "unknown", "unknown")
        no_facts = question("crying_student", "insufficient", "unknown")
        answered = question("crying_student", "sufficient", "answered")
        no_label = {**unknown, "classified": False}
        ink = question("other", "sufficient", "answered", topic="inkstone")
        stick = question("other", "sufficient", "answered", topic="stick")
        visits = {key: [first, unknown, no_facts, answered, no_label, ink, ink, stick]
                  for key in range(5)}
        report = focus_stats.collect(visits)
        row, = report["top_by_label"]["meaning"]
        self.assertEqual((row["focus"], row["total"], row["unanswered"], row["indeterminate"]),
                         ("crying_student", 5, 5, 0))
        self.assertEqual(report["unclassified_turns"], 5)
        self.assertEqual(report["other_by_label"][0]["topics"], [
            {"topic": "inkstone", "count": 5}, {"topic": "stick", "count": 5}])

    def test_cross_table_subtraction_cannot_recover_small_focus_or_gap(self):
        start = dict(event="visit_start", age_band="middle", guide_style="quick", ui_lang="ko")
        question = dict(event="question", artwork_id="KHD_SEODANG", label="meaning",
                        classified=True, focus="crying_student", evidence="insufficient", answer="unknown")
        rare = {**question, "label": "context", "evidence": "sufficient", "answer": "answered"}
        visits = {key: [start, question if key < 5 else rare] for key in range(6)}
        report = focus_stats.collect(visits)
        self.assertEqual(report["top_by_label"]["meaning"][0]["total"], 5)
        self.assertEqual(report["top_by_label"]["context"][0]["total"], "<5")
        self.assertIsNone(report["artwork_focus"][0]["questions"])
        self.assertIsNone(next(row for row in report["guide_style_labels"]
                               if row["label"] == "context")["questions"])
        self.assertIsNone(report["language_evidence_gap_rates"][0]["numerator"])
        self.assertIsNone(report["language_evidence_gap_rates"][0]["n"])

        # The overall 6 stays visible when it comes from one focus cell, but neither view
        # may expose the exact 5 gaps alongside the hidden 1 answered.
        visits[5] = [start, {**rare, "label": "meaning"}]
        report = focus_stats.collect(visits)
        row = report["top_by_label"]["meaning"][0]
        self.assertEqual(row["total"], 6)
        self.assertIsNone(row["unanswered"])
        self.assertIsNone(report["artwork_gaps"][0]["questions"])
        self.assertIsNone(report["language_evidence_gap_rates"][0]["numerator"])

    def test_transcript_drops_plausible_identifiers_without_relying_on_model_flag(self):
        self.assertEqual(unanswered_log.clean("홍길동은 이 부분이 왜 검다고 생각했어요?"), "")
        self.assertEqual(unanswered_log.clean("I asked Avery why this was blue."), "")
        self.assertEqual(unanswered_log.clean("저 그림은 왜 3칸으로 나뉘었나요?"),
                         "저 그림은 왜 #칸으로 나뉘었나요?")

    def test_text_default_off_restricted_by_age_and_consent_and_written_once(self):
        now = datetime(2026, 12, 7, 12)
        gap = dict(artwork_id="KHD_SEODANG", label="meaning", focus="crying_student",
                   evidence="insufficient", answer="unknown")
        with tempfile.TemporaryDirectory() as base, patch.dict("os.environ", {
                "LIVE_VISIT_DIR": base, "LIVE_VISIT_LOG": "off", "LIVE_UNANSWERED_TEXT": "off"}):
            folder = Path(base)
            def visit(age="30-39", consent=True):
                return visit_log.start(mode="handsfree", model="test", voice="test", clock=now.timestamp,
                                       profile={"age_group": age, "text_consent": consent})
            log = visit()
            log.unanswered(gap, "왜 가운데 아이가 울어요?")
            log.end()
            self.assertEqual(list(folder.iterdir()), [])
            with patch.dict("os.environ", {"LIVE_VISIT_LOG": "team", "LIVE_UNANSWERED_TEXT": "on"}):
                for log in (visit(consent=False), visit(age="10-19"), visit(age="34")):
                    log.unanswered(gap, "왜 가운데 아이가 울어요?")
                    log.end()
                self.assertEqual(list(folder.glob("unanswered-*.jsonl")), [])
                log = visit()
                log.unanswered(gap, "왜 울어요?")
                log.unanswered(gap, "왜 그림 가운데 아이가 울어요?")
                log.unanswered(gap, "제 이름은 전 모 씨인데 아이는 왜 울었는지 정말 궁금해요")
                log.end()
                log.end()
                row, = map(json.loads, next(folder.glob("unanswered-*")).read_text().splitlines())
                self.assertEqual(row["text"], "왜 그림 가운데 아이가 울어요?")
                self.assertEqual(set(row), {"artwork_id", "label", "focus", "text", "day"})
                raw_visits = "".join(f.read_text() for f in folder.glob("visits-*"))
                self.assertNotIn('"age_group"', raw_visits)
                self.assertNotIn("왜 그림", raw_visits)
            unanswered_log.purge(folder, (now + timedelta(days=13)).timestamp())
            self.assertEqual(len(list(folder.glob("unanswered-*.jsonl"))), 1)
            unanswered_log.purge(folder, (now + timedelta(days=14)).timestamp())
            self.assertEqual(len(list(folder.glob("unanswered-*.jsonl"))), 0)


class IdleRetentionTests(unittest.IsolatedAsyncioTestCase):
    async def test_startup_and_idle_purge_run_while_collection_is_off(self):
        from server.live import live

        day = datetime(2026, 12, 7, 12)
        with tempfile.TemporaryDirectory() as base, patch.dict("os.environ", {
            "LIVE_VISIT_DIR": base, "LIVE_VISIT_LOG": "off", "LIVE_UNANSWERED_TEXT": "off",
        }), patch.object(live, "time", SimpleNamespace(time=lambda: day.timestamp())), \
                patch.object(live, "CLEANUP_INTERVAL_S", 0.01):
            folder = Path(base)
            old = folder / "unanswered-20261123.jsonl"      # Exactly 14 days old.
            current = folder / "unanswered-20261124.jsonl"  # Only 13 days old.
            old.touch()
            current.touch()
            async with live.lifespan(None):
                self.assertFalse(old.exists())
                self.assertTrue(current.exists())
                day += timedelta(days=1)
                async def wait_for_expiry():
                    while current.exists():
                        await asyncio.sleep(0.01)
                await asyncio.wait_for(wait_for_expiry(), timeout=1)
                # No sockets opened and collection flags stayed off throughout.
                self.assertEqual(list(folder.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
