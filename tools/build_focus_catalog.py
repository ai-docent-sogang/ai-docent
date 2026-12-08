"""Create a reviewable focus draft from verified artwork facts."""
import argparse
import csv
import json
import os
from pathlib import Path

from google.genai import types
from pydantic import BaseModel

from server import focus_catalog
from server.gemini_client import make_client


class Element(BaseModel):
    id: str
    name_ko: str
    l1: str
    evidence: str


class SharedEvidence(BaseModel):
    l1: str
    evidence: str


class Draft(BaseModel):
    elements: list[Element]
    shared: list[SharedEvidence]


def checked(payload, facts):
    elements = []
    used = set(focus_catalog.L1) | {"other"}
    for item in payload.elements:
        identifier = item.id
        if (not identifier or len(identifier) > 40 or not identifier.isascii()
                or not identifier.replace("_", "").isalnum() or not identifier[0].islower()
                or identifier != identifier.lower() or identifier in used
                or item.l1 not in focus_catalog.L1 or not item.name_ko.strip()
                or not item.evidence.strip() or item.evidence not in facts):
            continue
        used.add(identifier)
        elements.append({**item.model_dump(), "db": True})
    shared = {item.l1: item.evidence for item in payload.shared
              if item.l1 in focus_catalog.L1 and item.evidence.strip() and item.evidence in facts}
    return {"elements": elements, "l1_db": {kind: kind in shared for kind in focus_catalog.L1},
            "l1_evidence": shared}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artworks", type=Path, default=Path("data/artworks.csv"))
    parser.add_argument("--output", type=Path, default=Path("data/focus_catalog.draft.json"))
    parser.add_argument("--baseline", type=Path, default=focus_catalog.PATH)
    args = parser.parse_args()
    if args.output.resolve() == focus_catalog.PATH.resolve() or args.output.resolve() == args.baseline.resolve():
        parser.error("The draft must not overwrite a reviewed catalog")
    client = make_client()
    model = os.environ.get("GEMINI_MODEL", "").strip()
    if not model:
        parser.error("GEMINI_MODEL is required")
    baseline = focus_catalog.load(args.baseline)
    draft = {"season_id": baseline["season_id"], "L1": list(focus_catalog.L1), "artworks": {}}
    table = ["| 작품 | 대상 | 분류 | 근거 |", "|---|---|---|---|"]
    with args.artworks.open(encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            artwork, facts = row["artwork_id"], row["key_facts"]
            features = " | ".join(text for text in facts.split(" | ")
                                  if text.startswith(("[features]", "[interpretation]")))
            reply = client.models.generate_content(
                model=model, contents=features or facts,
                config=types.GenerateContentConfig(
                    system_instruction=f"Suggest 5–8 specific visual targets, lower-case ASCII IDs, Korean names, and exact short verbatim evidence. Shared categories: {focus_catalog.L1}. Also look in the supplied facts for explicit seal, text, material/size, and display evidence; omit absent categories.",
                    response_mime_type="application/json", response_schema=Draft,
                ))
            item = checked(Draft.model_validate_json(reply.text), facts)
            draft["artworks"][artwork] = item
            elements = item["elements"]
            previous = baseline["artworks"].get(artwork, {}).get("elements", ())
            previous_ids = {(e["id"], e["name_ko"]) for e in previous}
            matched = sum(any(e["id"] == key or e["name_ko"] == name for key, name in previous_ids)
                          for e in elements)
            print(f"{artwork}: {len(elements)} elements, {matched}/{len(elements)} match by ID or name"
                  + (" (review count)" if not 5 <= len(elements) <= 8 else ""))
            for e in elements:
                table.append("| " + " | ".join(str(v).replace("|", "\\|") for v in
                                               (artwork, e["name_ko"], e["l1"], e["evidence"])) + " |")
            for kind, evidence in item["l1_evidence"].items():
                table.append(f"| {artwork} | 공유 분류 | {kind} | {evidence.replace('|', '&#124;')} |")
    args.output.write_text(json.dumps(draft, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    args.output.with_suffix(".md").write_text("\n".join(table) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
