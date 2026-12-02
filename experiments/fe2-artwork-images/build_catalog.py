"""Rebuild the isolated image catalogue/review page from saved source evidence.

Run from the repository root: python experiments/fe2-artwork-images/build_catalog.py
No network requests and no writes to application code or service data.
"""
import csv
import hashlib
import html
import io
import json
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[1]
CHECKED = "2026-11-30"
MET_POLICY = "https://www.metmuseum.org/policies/terms-and-conditions"
OVERRIDES = json.loads((ROOT / "supplemental_sources.json").read_text())


def build():
    source = REPO / "data/comparisons.csv"
    pairs = list(csv.DictReader(source.open(encoding="utf-8-sig", newline="")))
    assert len(pairs) == 21 and len({p["comparison_id"] for p in pairs}) == 21
    rows = []
    for pair in pairs:
        cid = pair["comparison_id"]
        row = {"comparison_id": cid, "artwork_id": pair["artwork_id"],
               "title": pair["foreign_title"], "artist": pair["foreign_artist"],
               "collection": pair["foreign_collection"], "object_page_url": pair["foreign_url"],
               "checked_at": CHECKED, "status": "link_only", "image_file": "", "image_url": "",
               "image_source_page": "", "image_license": "", "license_url": "",
               "rights_evidence_url": "", "credit": "", "note": "", "next_action": ""}
        if "metmuseum.org" in pair["foreign_url"]:
            oid = pair["foreign_url"].rstrip("/").split("/")[-1]
            evidence = json.loads((ROOT / "evidence" / f"{oid}.json").read_text())
            assert evidence["objectID"] == int(oid) and evidence["comparison_id"] == cid
            row.update(image_source_page=evidence["objectURL"],
                       rights_evidence_url=evidence["source_url"],
                       credit=f"{evidence['artistDisplayName']}, {evidence['title']}. The Metropolitan Museum of Art. {evidence['creditLine']}")
            if evidence["isPublicDomain"] and evidence["primaryImageSmall"]:
                row.update(status="ready", image_url=evidence["primaryImageSmall"],
                           image_file=f"images/{cid}.jpg", image_license="CC0-1.0 (Met Open Access)",
                           license_url="https://creativecommons.org/publicdomain/zero/1.0/",
                           note="Official API object ID matches service DB; public-domain flag and image supplied.")
            else:
                row.update(image_license="Not supplied as Open Access by the Met API",
                           license_url=MET_POLICY,
                           note="API isPublicDomain=false; primaryImage and primaryImageSmall are empty. The object page disables image download. This does not determine copyright in the original artwork.",
                           next_action="Keep title + official collection link; obtain permission or verify a separately licensed reproduction of this exact work.")
        if cid in OVERRIDES:
            row.update(OVERRIDES[cid])
        if row["status"] == "commons_candidate":
            evidence = json.loads((ROOT / "evidence" / f"{cid}.json").read_text())
            assert evidence["extmetadata"]["LicenseShortName"]["value"] == "Public domain"
            row.update(image_source_page=evidence["descriptionurl"], image_url=evidence.get("thumburl", evidence["url"]),
                       image_file=f"images/{cid}.jpg", image_license="Public Domain Mark / Commons file-page statement (not CC0)",
                       license_url="https://creativecommons.org/publicdomain/mark/1.0/",
                       rights_evidence_url=evidence["descriptionurl"])
        if row["image_file"]:
            image = ROOT / row["image_file"]
            data = image.read_bytes()
            assert data.startswith(b"\xff\xd8"), image
            row["sha256"] = hashlib.sha256(data).hexdigest()
            row["bytes"] = len(data)
            with Image.open(image) as decoded:
                row["width"], row["height"] = decoded.size
                decoded.verify()
        else:
            row.update(sha256="", bytes=0, width="", height="")
        assert row["rights_evidence_url"] and row["image_source_page"], cid
        if row["status"] != "link_only":
            assert all(row[k] for k in ["image_file", "image_url", "image_license", "license_url", "credit"]), cid
        rows.append(row)
    assert len(list((ROOT / "images").glob("*.jpg"))) == sum(bool(r["image_file"]) for r in rows)
    (ROOT / "catalog.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n")
    with (ROOT / "catalog.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    summary = {"baseline_commit": "8705e98d5334c4ba7de48d652df05c18896008d6",
               "checked_at": CHECKED, "comparisons_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
               "total": len(rows), "ready": sum(r["status"] == "ready" for r in rows),
               "commons_candidates": sum(r["status"] == "commons_candidate" for r in rows),
               "link_only": sum(r["status"] == "link_only" for r in rows),
               "downloaded": sum(bool(r["image_file"]) for r in rows)}
    (ROOT / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    make_review(rows)
    print(json.dumps(summary))


def make_review(rows):
    esc = lambda value: html.escape(str(value), quote=True)
    cards = []
    for r in rows:
        status = {"ready": "공식 공개 이미지", "commons_candidate": "Commons 대체 후보 · 검토 필요", "link_only": "이미지 보류 · 소장처 링크"}[r["status"]]
        picture = (f'<img class="photo" loading="lazy" src="{esc(r["image_file"])}" alt="{esc(r["title"])}">' if r["image_file"] else '')
        cards.append(f'''<article data-status="{r['status']}">
          <small>{esc(r['comparison_id'])} · {status}</small><h2>{esc(r['title'])}</h2>
          <p>{esc(r['artist'])}<br>{esc(r['collection'])}</p>
          {picture}<p class="placeholder">작품 사진 없이 제목과 소장처 링크를 표시하는 경우</p>
          <p class="credit">{esc(r['credit'])}</p><p>{esc(r['image_license'])}</p>
          <p>{esc(r['note'])}</p><p>{esc(r['next_action'])}</p>
          <a href="{esc(r['object_page_url'])}" target="_blank" rel="noopener noreferrer">소장처 작품 페이지</a> ·
          <a href="{esc(r['rights_evidence_url'])}" target="_blank" rel="noopener noreferrer">이용 조건 확인 근거</a>
        </article>''')
    page = '''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>해외 비교 작품 이미지 검토</title><style>
    body{font:15px/1.6 system-ui,sans-serif;margin:0;background:#f6f4ee;color:#21372d}header{padding:24px;position:sticky;top:0;background:#f6f4eef5;border-bottom:1px solid #ccc;z-index:1}h1{font-size:22px;margin:0}label{display:inline-block;margin:8px 18px 0 0}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,330px),1fr));gap:20px;padding:24px}article{padding:20px;border:1px solid #c6cfc7;border-radius:14px;background:white}small{overflow-wrap:anywhere}h2{font-size:19px}.photo{width:100%;height:260px;object-fit:contain;background:#f1f1ed}.credit{font-size:12px}.placeholder{padding:30px 12px;background:#eee}p{overflow-wrap:anywhere}a{color:#275a46}body:not(.show-images) .photo{display:none}body.show-images article[data-status="ready"] .placeholder{display:none}body:not(.show-candidates) article[data-status="commons_candidate"] .photo{display:none}body.show-images.show-candidates article[data-status="commons_candidate"] .placeholder{display:none}
    </style><body class="show-images"><header><h1>해외 비교 작품 21건 · 이미지 검토</h1><p>현행 앱과 별개인 자료 검토 화면. 아래 토글은 사진 유무만 비교하며 실제 앱 전체를 재현하지 않는다.</p>
    <label><input type="checkbox" id="photos" checked>사진 표시</label><label><input type="checkbox" id="candidates">Commons 대체 후보 3건도 표시</label></header><main>'''
    page += "\n".join(cards)
    page += '''</main><script>document.getElementById('photos').onchange=e=>document.body.classList.toggle('show-images',e.target.checked);document.getElementById('candidates').onchange=e=>document.body.classList.toggle('show-candidates',e.target.checked);</script></body></html>'''
    (ROOT / "review.html").write_text(page)


if __name__ == "__main__":
    build()
