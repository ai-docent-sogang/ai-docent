"""FE2 experiment: reviewed local artwork images, independent of Gemini messages."""
import json
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

ROOT = Path(__file__).resolve().parent.parent / "experiments/fe2-artwork-images"
router = APIRouter()
DOMESTIC = {r["artwork_id"]: r for r in json.loads((ROOT / "domestic_catalog.json").read_text())}
FOREIGN = {r["comparison_id"]: r for r in json.loads((ROOT / "catalog.json").read_text())}


def display_record(row, kind, key, include_candidates=False):
    status = row.get("status", "ready")
    enabled = status == "ready" or (include_candidates and status == "commons_candidate")
    fields = ("title", "artist", "collection", "object_page_url", "image_license", "license_url", "credit", "artwork_id")
    result = {field: row.get(field, "") for field in fields}
    result.update(status=status, image_url=f"/api/artwork-images/files/{kind}/{key}" if enabled and row.get("image_file") else "")
    return result


@router.get("/api/artwork-images")
def image_catalog(include_candidates: bool = False):
    return {"artworks": {k: display_record(r, "domestic", k) for k, r in DOMESTIC.items()},
            "comparisons": {k: display_record(r, "foreign", k, include_candidates) for k, r in FOREIGN.items()}}


@router.get("/api/artwork-images/files/{kind}/{key}")
def image_file(kind: str, key: str):
    row = {"domestic": DOMESTIC, "foreign": FOREIGN}.get(kind, {}).get(key)
    if not row or not row.get("image_file"):
        raise HTTPException(404, "image not available")
    path = (ROOT / row["image_file"]).resolve()
    if not path.is_relative_to(ROOT.resolve()) or not path.is_file():
        raise HTTPException(404, "image not available")
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "public, max-age=3600"})
