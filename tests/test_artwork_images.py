"""Real HTTP routing, image integrity and opt-in boundaries; no Gemini calls."""
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from fastapi.testclient import TestClient
from server.app import app
from server.artwork_images import ROOT

client = TestClient(app)
catalog = client.get("/api/artwork-images").json()
assert len(catalog["artworks"]) == 11 and len(catalog["comparisons"]) == 21
assert sum(bool(r["image_url"]) for r in catalog["comparisons"].values()) == 12
opted = client.get("/api/artwork-images?include_candidates=true").json()
assert sum(bool(r["image_url"]) for r in opted["comparisons"].values()) == 15
sources = [("artworks", json.loads((ROOT / "domestic_catalog.json").read_text()), "artwork_id"),
           ("comparisons", json.loads((ROOT / "catalog.json").read_text()), "comparison_id")]
for group, rows, key in sources:
    for row in rows:
        entry = opted[group][row[key]]
        assert entry["object_page_url"].startswith("https://")
        if row["image_file"]:
            response = client.get(entry["image_url"])
            assert response.status_code == 200 and response.headers["content-type"] == "image/jpeg"
            assert hashlib.sha256(response.content).hexdigest() == row["sha256"], row[key]
            assert entry["credit"] and entry["license_url"]
        else:
            assert not entry["image_url"]
for path in ["/api/artwork-images/files/foreign/C_CHOCHUNG_QI", "/api/artwork-images/files/foreign/unknown",
             "/api/artwork-images/files/other/JS_INWANG", "/api/artwork-images/files/domestic/..%2F..%2F.env"]:
    assert client.get(path).status_code == 404, path
for path in ["/", "/static/artwork_images.js", "/static/app.js"]:
    assert client.get(path).status_code == 200
print("PASS: 11 domestic + 21 comparisons; 26 JPEG hashes; opt-in; missing images and path traversal")
