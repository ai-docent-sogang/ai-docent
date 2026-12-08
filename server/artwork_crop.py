"""Gemini artwork localization shared by evaluation and the turn endpoint."""
import io
import json
from math import ceil, floor

from google.genai import types


def parse_box(text):
    box = json.loads(text)
    if isinstance(box, dict):
        box = box["box_2d"]
    if box is None or box == []:
        return None
    if not isinstance(box, list) or len(box) != 4 or any(type(v) is not int for v in box):
        raise ValueError("Expected four integer box coordinates")
    top, left, bottom, right = box
    if not (0 <= left < right <= 1000 and 0 <= top < bottom <= 1000):
        raise ValueError("Invalid normalized box coordinates")
    return tuple(v / 1000 for v in (left, top, right, bottom))


def locate_artwork(client, model, image, target, *, detail=False, recent_artwork=None):
    from .pointing_detail import TARGET_PROMPT, candidate_targets, scoped_prompt
    properties = {"box_2d": {"type": "array", "items": {"type": "integer"}, "maxItems": 4}}
    allowed = candidate_targets(recent_artwork)
    if detail:
        properties["detail_target"] = {"type": "string", "enum": ["none", *allowed]}
    if detail and recent_artwork:
        properties["same_artwork"] = {"type": "boolean"}
    with io.BytesIO() as encoded:
        image.save(encoded, format="JPEG", quality=90)
        part = types.Part.from_bytes(data=encoded.getvalue(), mime_type="image/jpeg")
    response = client.models.generate_content(
        model=model,
        contents=[
            part,
            (f"Pointing input: {target}. " + (scoped_prompt(recent_artwork) if recent_artwork else TARGET_PROMPT)) if detail else
            f"Locate {target}. Bound the actual artwork, excluding the display and surrounding UI. "
            "Return box_2d as [ymin, xmin, ymax, xmax], integers normalized to 0-1000. "
            "Use an empty box_2d array if the target cannot be located.",
        ],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_json_schema={
                "type": "object",
                "properties": properties,
                "required": list(properties),
            },
        ),
    )
    if not detail:
        return parse_box(response.text)
    try:
        payload = json.loads(response.text)
        box = parse_box(response.text)
    except (ValueError, TypeError, KeyError):
        print("[Pointing Detail][Gemini] reason=INVALID_BOX_RESPONSE", flush=True)
        raise
    target_value = payload.get("detail_target") if isinstance(payload, dict) else None
    valid_target = isinstance(target_value, str) and target_value in ("none", *allowed)
    raw_box = None if box is None else [round(box[i] * 1000) for i in (1, 0, 3, 2)]
    print(f"[Pointing Detail][Gemini] box_2d={raw_box} "
          f"raw_target={target_value if valid_target else 'INVALID_OR_MISSING'}", flush=True)
    result = (box, target_value if valid_target else "none")
    if recent_artwork:
        same = payload.get("same_artwork") is True
        print(f"[Pointing Detail][Gemini] context={recent_artwork} same_artwork={same}", flush=True)
        return (*result, same)
    return result


def crop_artwork(image, box):
    left, top, right, bottom = box
    return image.crop((floor(left * image.width), floor(top * image.height),
                       ceil(right * image.width), ceil(bottom * image.height)))
