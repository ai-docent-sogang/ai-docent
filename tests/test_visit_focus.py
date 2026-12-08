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

    def test_artwork_top_orders_by_count_then_unanswered_and_masks_like_other_tables(self):
        start = dict(event="visit_start", age_band="middle")
        def question(artwork, label, focus, gap=False):
            return dict(event="question", artwork_id=artwork, label=label, classified=True, focus=focus,
                        evidence="insufficient" if gap else "sufficient",
                        answer="unknown" if gap else "answered")
        plan = ([question("KHD_SEODANG", "meaning", "crying_student")] * 6
                + [question("KHD_SEODANG", "fact", "teacher")] * 5
                + [question("KHD_SEODANG", "context", "teacher", gap=True)] * 5)
        # 같은 관람·작품·라벨·대상을 두 번 물어도 1건이다.
        visits = {key: [start, row, row] for key, row in enumerate(plan)}
        report = focus_stats.collect(visits)
        card, = report["artwork_top"]
        self.assertEqual(card["artwork_id"], "KHD_SEODANG")
        # 5건 동률이면 라벨 순서(fact가 앞)보다 미답이 많은 context가 먼저다.
        self.assertEqual([(r["label"], r["focus"], r["total"], r["unanswered"]) for r in card["top"]],
                         [("meaning", "crying_student", 6, 0), ("context", "teacher", 5, 5),
                          ("fact", "teacher", 5, 0)])
        self.assertEqual(card["top"][0]["focus_name"], "우는 아이")
        self.assertEqual((card["questions"], card["unanswered"]), (16, 5))
        gap_row, = report["artwork_gaps"]
        self.assertEqual(card["unanswered"], gap_row["questions"], "작품별 미답 표와 같은 값")

        # 작은 칸 하나가 더해지면 Top 3에는 안 들어가도 합계에서 뺄셈으로 드러나므로 합계를 숨긴다.
        extra = {len(plan) + i: [start, question("KHD_SEODANG", "artist", "schoolmates")] for i in range(2)}
        card, = focus_stats.collect({**visits, **extra})["artwork_top"]
        self.assertEqual(len(card["top"]), 3)
        self.assertIsNone(card["questions"])
        self.assertEqual(card["questions_min"], 16, "정확히 보이는 칸의 합만 하한으로 준다")
        self.assertIsNone(card["unanswered"], "작품별 미답 표가 숨기면 여기서도 숨긴다")

        # 조합이 3개보다 적으면 있는 것만, 5건 미만 칸은 <5로 보인다.
        few = {key: [start, question("JS_INWANG", "meaning", "chima_rock")] for key in range(2)}
        card, = focus_stats.collect(few)["artwork_top"]
        self.assertEqual([(r["label"], r["focus_name"], r["total"]) for r in card["top"]],
                         [("meaning", "치마바위", "<5")])
        self.assertEqual(card["questions"], "<5", "칸이 하나면 합계가 그 칸과 같아 <5를 그대로 쓴다")

        # 5건 미만 칸끼리는 실제 건수가 순서로 새지 않게 라벨 순서로만 늘어선다.
        small = {key: [start, question("JS_INWANG", label, "chima_rock")]
                 for key, label in enumerate(["meaning"] * 4 + ["fact"])}
        card, = focus_stats.collect(small)["artwork_top"]
        self.assertEqual([r["label"] for r in card["top"]], ["fact", "meaning"])

    def test_artwork_top_totals_cannot_reveal_hidden_cells_with_other_tables(self):
        start = dict(event="visit_start", age_band="middle")
        def visits_of(*plan):
            rows = [dict(event="question", artwork_id=art, label=label, classified=True, focus=focus,
                         evidence="sufficient", answer="answered", **({"topic": topic} if topic else {}))
                    for art, label, focus, topic, n in plan for _ in range(n)]
            return {key: [start, row] for key, row in enumerate(rows)}

        def leaks(report):
            """작품 합계에서 label_focus·other_by_label의 정확한 수를 빼 숨긴 칸 하나가 나오는지 본다."""
            exact = lambda v: v if isinstance(v, int) else 0
            other = sum(exact(t["count"]) for r in report["other_by_label"] for t in r["topics"]) + sum(
                exact(r["remaining"]) for r in report["other_by_label"])
            totals = [c["questions"] for c in report["artwork_top"]]
            residues = [c["questions"] - sum(exact(r["questions"]) for r in report["label_focus"]
                                             if r["artwork_id"] == c["artwork_id"])
                        for c in report["artwork_top"] if isinstance(c["questions"], int)]
            residues += [r - other for r in residues]
            if all(isinstance(t, int) for t in totals):
                grand = sum(totals) - sum(exact(r["questions"]) for r in report["label_focus"])
                residues += [grand, grand - other]
            return any(0 < r < focus_stats.MIN_COUNT for r in residues)

        # 검토에서 나온 재현: 기타 대상 6건은 other_by_label에 정확히 나오므로 19−10−6=3이 드러났다.
        report = focus_stats.collect(visits_of(("KJH_SEHAN", "fact", "house", None, 10),
                                               ("KJH_SEHAN", "meaning", "dedication", None, 3),
                                               ("KJH_SEHAN", "fact", "other", "ink", 6)))
        card, = report["artwork_top"]
        self.assertEqual((card["questions"], card["questions_min"]), (None, 10))
        self.assertFalse(leaks(report))

        # 작품을 건너 합쳐도: 작은 칸이 없는 작품의 합계는 기타 대상을 넣지 않아 label_focus 합과 같다.
        report = focus_stats.collect(visits_of(("KJH_SEHAN", "fact", "house", None, 10),
                                               ("KJH_SEHAN", "fact", "other", "ink", 5),
                                               ("JS_INWANG", "meaning", "chima_rock", None, 7),
                                               ("JS_INWANG", "meaning", "other", "ink", 3)))
        cards = {c["artwork_id"]: c["questions"] for c in report["artwork_top"]}
        self.assertEqual(cards, {"JS_INWANG": 7, "KJH_SEHAN": 10})
        self.assertFalse(leaks(report))
        report = focus_stats.collect(visits_of(("KJH_SEHAN", "fact", "house", None, 10),
                                               ("JS_INWANG", "meaning", "chima_rock", None, 7),
                                               ("JS_INWANG", "fact", "seals", None, 2)))
        self.assertEqual({c["artwork_id"]: c["questions"] for c in report["artwork_top"]},
                         {"JS_INWANG": None, "KJH_SEHAN": 10})
        self.assertFalse(leaks(report))

    def test_artwork_top_total_does_not_narrow_several_small_cells(self):
        # 검토 재현(leak2): <5 칸 넷에 합계 <5까지 보이면 칸마다 정확히 1건임이 드러난다.
        start = dict(event="visit_start", age_band="middle")
        plan = [("fact", "house"), ("meaning", "dedication"), ("context", "house"), ("technique", "dedication")]
        visits = {k: [start, dict(event="question", artwork_id="KJH_SEHAN", label=label, classified=True,
                                  focus=focus, evidence="sufficient", answer="answered")]
                  for k, (label, focus) in enumerate(plan)}
        report = focus_stats.collect(visits)
        self.assertEqual([r["questions"] for r in report["label_focus"]], ["<5"] * 4)
        card, = report["artwork_top"]
        self.assertEqual((card["questions"], card["questions_min"]), (None, 0))

    def test_artwork_top_hidden_unanswered_sorts_like_zero(self):
        start = dict(event="visit_start", age_band="middle")
        def question(focus, gap):
            return dict(event="question", artwork_id="JS_INWANG", label="meaning", classified=True, focus=focus,
                        evidence="insufficient" if gap else "sufficient", answer="unknown" if gap else "answered")
        # chima_rock: 5건 중 미답 2(<5) / trees: 5건 미답 0. 미답 <5는 0과 같은 키라 대상 ID 순이다.
        plan = [question("chima_rock", i < 2) for i in range(5)] + [question("trees", False) for _ in range(5)]
        card, = focus_stats.collect({k: [start, row] for k, row in enumerate(plan)})["artwork_top"]
        self.assertEqual([(r["focus"], r["unanswered"]) for r in card["top"]], [("chima_rock", "<5"), ("trees", 0)])
        plan = [question("trees", i < 2) for i in range(5)] + [question("chima_rock", False) for _ in range(5)]
        card, = focus_stats.collect({k: [start, row] for k, row in enumerate(plan)})["artwork_top"]
        self.assertEqual([r["focus"] for r in card["top"]], ["chima_rock", "trees"], "숨긴 미답이 0보다 앞서지 않는다")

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
