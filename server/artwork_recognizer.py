"""Recognize an uploaded camera frame against the 11-work demo index."""
import io
import os
from functools import cached_property
from pathlib import Path

from .artwork_crop import crop_artwork, locate_artwork
from .catalog import mapping_rows, read_csv
from .recognition import DOCENT_DIR, ReferenceIndex

DEFAULT_REFERENCE = DOCENT_DIR / "data/incoming/exhibit_11/reference"
KANG_REFERENCE_ID = "PS0100100101601056200000"


class InvalidJpeg(ValueError):
    """The uploaded bytes could not be decoded as a JPEG."""


class ArtworkRecognizer:
    def __init__(self, artworks, reference_dir=DEFAULT_REFERENCE):
        self.artworks = artworks
        self.reference_dir = Path(reference_dir)

    @cached_property
    def candidates(self):
        rows = mapping_rows(self.artworks.values(), read_csv(self.reference_dir / "demo_manifest.csv"))
        mapping = {row["reference_artwork_id"]: row["service_artwork_id"]
                   for row in rows if row["mapping_status"] == "exact_relic_id"}
        index = ReferenceIndex(self.reference_dir / "index_demo.npz")
        if len(mapping) != 11 or not mapping.keys() <= set(index.artwork_ids):
            raise ValueError("The demo index must contain 11 approved works mapped to the service catalog")
        return index, mapping

    def recognize(self, jpeg_bytes, client, model, pointing=None):
        return self._recognize(jpeg_bytes, client, model, pointing, False)[0]

    def recognize_detail(self, jpeg_bytes, client, model, pointing, recent_artwork=None):
        self.detail_reused = False
        return self._recognize(jpeg_bytes, client, model, pointing, True, recent_artwork)

    def _recognize(self, jpeg_bytes, client, model, pointing, detail, recent_artwork=None):
        from PIL import Image, ImageOps

        try:
            with Image.open(io.BytesIO(jpeg_bytes), formats=["JPEG"]) as source:
                image = ImageOps.exif_transpose(source).convert("RGB")
        except (OSError, Image.DecompressionBombError) as exc:
            raise InvalidJpeg from exc
        v6 = detail and os.environ.get("LIVE_POINTING_DETAIL_V6", "").lower() == "on"
        from .pointing_detail import candidate_targets
        scoped = recent_artwork if v6 and candidate_targets(recent_artwork) and recent_artwork else None
        with image:
            located = locate_artwork(
                client, model, image,
                ("the artwork indicated by the index fingertip. "
                 "Normalized original-image coordinates (0..1), not mirrored: " + str(pointing)
                 if detail and pointing is not None else
                 "only the artwork indicated by this index fingertip; return an empty box if ambiguous. "
                 "Normalized original-image coordinates (0..1), not mirrored: " + str(pointing)
                 if pointing is not None else
                 "the artwork indicated by the visible index fingertip, or the main artwork if no fingertip is visible"),
                **({"detail": True, **({"recent_artwork": scoped} if scoped else {})} if detail else {}),
            )
            if scoped:
                box, target, same = located
                if box is not None and same:
                    self.detail_reused = True
                    print(f"[Pointing Detail] artwork_context=REUSED artwork={scoped} verification=GEMINI DINOv2=SKIPPED", flush=True)
                    return scoped, target
                # The scoped response cannot identify details of a different work.
                target = "none"
                print("[Pointing Detail] artwork_context=RECHECK", flush=True)
            else:
                box, target = located if detail else (located, "none")
            if box is None:
                if detail:
                    print("[Pointing Detail] reason=EMPTY_ARTWORK_BOX", flush=True)
                return "unknown", "none"
            index, mapping = self.candidates
            with crop_artwork(image, box) as crop:
                hits = index.search(crop, k=1, allowed_ids=mapping)
        if not hits:
            if detail:
                print("[Pointing Detail][DINOv2] reason=NO_HITS", flush=True)
            return "unknown", "none"
        hit = hits[0]
        threshold = 0.85 if hit["artwork_id"] == KANG_REFERENCE_ID else 0.60
        if detail:
            from .pointing_detail import detail_context
            # Experimental, opt-in: relax only when the DB-verified target and DINO top1 agree.
            if (not v6 and threshold == 0.60 and os.environ.get("LIVE_POINTING_DETAIL_RELAXED", "").lower() == "on"
                    and detail_context(mapping[hit["artwork_id"]], target, self.artworks) is not None):
                threshold = 0.45
            accepted = hit["score"] >= threshold
            print(f"[Pointing Detail][DINOv2] top1={mapping[hit['artwork_id']]} "
                  f"score={hit['score']:.4f} threshold={threshold:.2f} "
                  f"result={'ACCEPTED' if accepted else 'REJECTED'}", flush=True)
            # Keep DINO top1 as a conflict check, even when the crop score is low.
            # A cached selection never becomes a new independent confirmation.
            if (not v6 and not accepted and recent_artwork == mapping[hit["artwork_id"]]
                    and detail_context(recent_artwork, target, self.artworks) is not None):
                self.detail_reused = True
                print(f"[Pointing Detail] artwork_context=REUSED artwork={recent_artwork} "
                      f"score={hit['score']:.4f}", flush=True)
                return recent_artwork, target
            if accepted and target == "none":
                print("[Pointing Detail] reason=DETAIL_UNRESOLVED", flush=True)
        if detail:
            from .pointing_detail import candidate_targets
            if target not in candidate_targets(mapping[hit["artwork_id"]]):
                target = "none"
        return (mapping[hit["artwork_id"]], target) if hit["score"] >= threshold else ("unknown", "none")
