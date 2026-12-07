"""Recognize an uploaded camera frame against the 11-work demo index."""
import io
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

    def recognize(self, jpeg_bytes, client, model, pointing=None, detail=None):
        """작품 ID 또는 "unknown"을 돌려준다. detail(dict)을 주면 진단용 영역·상위 점수를 채운다(사진은 넣지 않는다)."""
        from PIL import Image, ImageOps

        detail = {} if detail is None else detail

        try:
            with Image.open(io.BytesIO(jpeg_bytes), formats=["JPEG"]) as source:
                image = ImageOps.exif_transpose(source).convert("RGB")
        except (OSError, Image.DecompressionBombError) as exc:
            raise InvalidJpeg from exc
        with image:
            box = locate_artwork(
                client, model, image,
                ("only the artwork indicated by this index fingertip; return an empty box if ambiguous. "
                 "Normalized original-image coordinates (0..1), not mirrored: " + str(pointing)
                 if pointing is not None else
                 "the artwork indicated by the visible index fingertip, or the main artwork if no fingertip is visible"),
            )
            detail["box"] = box
            if box is None:
                return "unknown"
            index, mapping = self.candidates
            with crop_artwork(image, box) as crop:
                hits = index.search(crop, k=2, allowed_ids=mapping)
        detail["hits"] = [(mapping[h["artwork_id"]], h["score"]) for h in hits]
        if not hits:
            return "unknown"
        hit = hits[0]
        threshold = 0.85 if hit["artwork_id"] == KANG_REFERENCE_ID else 0.60
        return mapping[hit["artwork_id"]] if hit["score"] >= threshold else "unknown"
