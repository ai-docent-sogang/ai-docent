"""Controlled artwork targets. Evidence here concerns the target, not a specific question."""
import json
from functools import lru_cache
from pathlib import Path

PATH = Path(__file__).resolve().parents[1] / "data" / "focus_catalog.json"
L1 = ("whole", "figure", "animal_plant", "nature", "object", "text", "seal",
      "composition", "material_format", "condition_display", "off_artwork")
# A deliberately finite vocabulary prevents names and transcript fragments entering visit logs.
TOPICS = ("abacus", "architecture", "background", "bell", "brush", "clothing", "collar",
          "color", "court dress", "display case", "equipment", "facial expression", "frame",
          "gesture", "ink", "inkstone", "inscription", "lighting", "mounting",
          "paper", "perspective", "plant", "restoration", "ruler", "shadow", "shoe", "silk",
          "signature", "stick", "texture", "tool", "vessel", "water jar", "window")


def load(path=PATH):
    with open(path, encoding="utf-8") as source:
        catalog = json.load(source)
    if tuple(catalog["L1"]) != L1:
        raise ValueError("Invalid focus categories")
    for art in catalog["artworks"].values():
        ids = set(L1) | {"other"}
        for element in art["elements"]:
            if element["l1"] not in L1 or element["id"] in ids:
                raise ValueError("Invalid artwork focus")
            ids.add(element["id"])
        if not set(art["l1_db"]) <= set(L1):
            raise ValueError("Invalid shared focus")
    return catalog


@lru_cache(maxsize=1)
def current():
    return load()


def elements_for(artwork_id):
    return current()["artworks"].get(artwork_id, {}).get("elements", ())


def all_focus_ids():
    return tuple(dict.fromkeys((*L1, *(e["id"] for art in current()["artworks"].values()
                                    for e in art["elements"]), "other")))


def resolve(artwork_id, focus):
    art = current()["artworks"].get(artwork_id, {})
    if focus in L1:
        return focus, "L1", art.get("l1_db", {}).get(focus, False)
    for element in art.get("elements", ()):
        if element["id"] == focus:
            return focus, "L2", element["db"]
    return "other", "other", False


def normalize_topic(value):
    canonical = " ".join(value.split()) if isinstance(value, str) else ""
    if canonical == "ink stone":
        canonical = "inkstone"
    return canonical if canonical in TOPICS else ""
