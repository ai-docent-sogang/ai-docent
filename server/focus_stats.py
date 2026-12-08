"""Question rankings based on classified artwork questions, independent of the legacy lookup count."""
from collections import Counter, defaultdict

from . import focus_catalog
from .question_labels import GROUPS

TOP_N = 10
MIN_COUNT = 5


def _display(count):
    return "<5" if 0 < count < MIN_COUNT else count


def _sample(count):
    return f"앱 이용자 기준, n={_display(count)}"


def _small(count):
    return 0 < count < MIN_COUNT


def _hide_breakdown(total, gaps, unknown):
    return any(_small(n) for n in (gaps, unknown, total - gaps - unknown))


def _counts(total, gaps, unknown):
    # Hiding only the small outcome still reveals it by subtraction in complete rows.
    hide_breakdown = _hide_breakdown(total, gaps, unknown)
    return {"total": _display(total),
            "unanswered": "<5" if 0 < gaps < MIN_COUNT else (None if hide_breakdown else gaps),
            "indeterminate": "<5" if 0 < unknown < MIN_COUNT else (None if hide_breakdown else unknown)}


def _state(row):
    if row.get("evidence") == "insufficient" or row.get("answer") == "unanswered":
        return "gap"
    if row.get("evidence") == "sufficient" and row.get("answer") == "answered":
        return "answered"
    return "unknown"


def _rank(rows):
    # Hidden counts share a sort key so their order does not expose the true count.
    return sorted(rows.items(), key=lambda item: (
        -item[1]["total"] if item[1]["total"] >= MIN_COUNT else 0, item[0]))


def _top_cell(artwork, focus, count):
    name = next((e["name_ko"] for e in focus_catalog.elements_for(artwork) if e["id"] == focus), focus)
    return dict(artwork_id=artwork, focus=focus, focus_name=name,
                **_counts(count["total"], count["unanswered"], count["indeterminate"]))


def _matrix(rows, names, hidden=lambda _key: False):
    return [{**dict(zip(names, key)), "questions": (_display(value) if not hidden(key) else None)}
            for key, value in sorted(rows.items())]


def _rates(rows, *, hide_numerator=False, hide_denominator=False):
    return [{"value": key, "n": None if hide_denominator else _display(total),
             "numerator": (None if hide_numerator or any(_small(n) for n in (total, count, total-count)) else count)}
            for key, (total, count) in sorted(rows.items())]


def collect(visits):
    ranks = defaultdict(lambda: defaultdict(Counter))
    other_topics = defaultdict(Counter)
    other_gaps = Counter()
    other_artwork_cells = defaultdict(lambda: defaultdict(Counter))
    heatmap, gaps, crosstab, missing = Counter(), Counter(), Counter(), 0
    styles = Counter()
    age_rates, lang_rates, region_rates = (defaultdict(lambda: [0, 0]) for _ in range(3))
    focus_visits = 0

    def rate(index, key, observed):
        index[key][0] += 1
        index[key][1] += bool(observed)

    for rows in visits.values():
        groups = defaultdict(set)
        any_classification = False
        started = next(row for row in rows if row["event"] == "visit_start")
        comparisons = set()
        question_after_comparison = set()
        no_source = False
        for row in rows:
            if row["event"] == "comparison":
                comparisons.add(row.get("artwork_id"))
            if row["event"] != "question" or "classified" not in row:
                continue
            any_classification = True
            if row["classified"] is not True:
                missing += 1
                continue
            artwork, label = row.get("artwork_id"), row.get("label")
            if artwork not in focus_catalog.current()["artworks"] or label not in (*GROUPS["interest"], "other"):
                continue
            focus, level, _ = focus_catalog.resolve(artwork, row.get("focus"))
            topic = focus_catalog.normalize_topic(row.get("topic")) if level == "other" else ""
            groups[artwork, label, focus, topic].add(_state(row))
            no_source |= row.get("evidence") == "insufficient"
            if artwork in comparisons:
                question_after_comparison.add(artwork)
        if "age_band" not in started and not any_classification:
            continue
        focus_visits += 1
        rate(age_rates, started.get("age_band", "none"), groups)
        if groups:
            rate(lang_rates, started.get("ui_lang", "unset"), no_source)
        for artwork in comparisons:
            rate(region_rates, started.get("compare_region", "none"), artwork in question_after_comparison)
        for (artwork, label, focus, topic), outcomes in groups.items():
            unanswered = "gap" in outcomes
            if unanswered:
                gaps[(artwork,)] += 1
            if label in GROUPS["interest"]:
                styles[started.get("guide_style", "none"), label] += 1
            unknown = not unanswered and "unknown" in outcomes and "answered" not in outcomes
            if focus == "other":
                other_topics[label][topic] += 1
                other_gaps[label] += unanswered
                cell = other_artwork_cells[artwork][label, topic]
            else:
                cell = ranks[label][artwork, focus]
            cell["total"] += 1
            cell["unanswered"] += unanswered
            cell["indeterminate"] += unknown
            if focus == "other":
                continue
            _, level, _ = focus_catalog.resolve(artwork, focus)
            if level == "L2":
                heatmap[artwork, focus] += 1
            crosstab[artwork, label, focus] += 1

    small_focus = {(art, target) for cells in ranks.values()
                   for (art, target), counts in cells.items() if _small(counts["total"])}
    hidden_labels = {label for label, cells in ranks.items()
                     if any(_small(counts["total"]) for counts in cells.values())}
    hidden_labels.update(label for label, counts in other_topics.items()
                         if any(_small(count) for count in counts.values()))

    def hidden_outcome(counts):
        return _hide_breakdown(counts["total"], counts["unanswered"], counts["indeterminate"])

    hidden_gap_artworks = {art for cells in ranks.values()
                           for (art, _), counts in cells.items() if hidden_outcome(counts)}
    hidden_gap_artworks.update(art for art, cells in other_artwork_cells.items()
                               if any(hidden_outcome(counts) for counts in cells.values()))
    hidden_other_gaps = {label for cells in other_artwork_cells.values()
                         for (label, _), counts in cells.items() if hidden_outcome(counts)}

    def separately_count(label, counts):
        frequent = [(topic, n) for topic, n in counts.most_common() if topic and n >= MIN_COUNT][:TOP_N]
        remainder = sum(counts.values()) - sum(n for _, n in frequent)
        return {"label": label, "topics": [{"topic": topic, "count": n} for topic, n in frequent],
                "remaining": _display(remainder),
                "unanswered": None if label in hidden_other_gaps else _display(other_gaps[label])}

    return {
        "note": _sample(focus_visits) + " · 작품 질문을 관람별로 중복 제거",
        "unclassified_turns": _display(missing),
        "top_by_label": {
            label: [_top_cell(art, focus, n) for (art, focus), n in _rank(cells)[:TOP_N]]
            for label, cells in sorted(ranks.items())},
        "other_by_label": [separately_count(label, counts)
                           for label, counts in sorted(other_topics.items())],
        "artwork_focus": _matrix(heatmap, ("artwork_id", "focus"), lambda key: key in small_focus),
        "artwork_gaps": _matrix(gaps, ("artwork_id",), lambda key: key[0] in hidden_gap_artworks),
        "label_focus": _matrix(crosstab, ("artwork_id", "label", "focus")),
        "guide_style_labels": _matrix(styles, ("guide_style", "label"), lambda key: key[1] in hidden_labels),
        "age_question_rates": _rates(age_rates, hide_numerator=bool(hidden_labels)),
        "language_evidence_gap_rates": _rates(lang_rates, hide_numerator=bool(hidden_gap_artworks or hidden_labels),
                                             hide_denominator=bool(hidden_labels)),
        "region_followup_rates": _rates(region_rates, hide_numerator=bool(hidden_labels)),
    }
