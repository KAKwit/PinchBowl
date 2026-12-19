"""Paprika ``.paprikarecipe`` / ``.paprikarecipes`` import."""

from __future__ import annotations

import json
from typing import Any

from pinchbowl.importers.archive import maybe_gunzip, normalize_zip_name
from pinchbowl.importers.common import (
    as_str,
    description_text,
    duration_text,
    namespaced_uid,
    require_recipe_payload,
    save_base64_image,
    source_fields,
    tag_names,
)


def is_paprika_member(name: str) -> bool:
    lower = normalize_zip_name(name).lower()
    return lower.endswith(".paprikarecipe")


def load_paprika_object(raw: bytes) -> dict[str, Any]:
    payload = maybe_gunzip(raw)
    try:
        data = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("Invalid Paprika recipe file") from exc
    if not isinstance(data, dict):
        raise ValueError("Invalid Paprika recipe file")
    return data


def _paprika_image(data: dict[str, Any], stem: str) -> str:
    photo = data.get("photo_data")
    path = save_base64_image(photo, stem=stem)
    if path:
        return path
    photos = data.get("photos") or []
    if not isinstance(photos, list):
        return ""
    for item in photos:
        if isinstance(item, dict):
            path = save_base64_image(item.get("data"), stem=stem)
        else:
            path = save_base64_image(item, stem=stem)
        if path:
            return path
    return ""


def parse_paprika(data: dict[str, Any]) -> dict[str, Any]:
    """Map a Paprika JSON object to Pinch Bowl upsert kwargs."""
    uid = namespaced_uid("paprika", data.get("uid"))
    source, source_url = source_fields(as_str(data.get("source_url")), as_str(data.get("source")))
    stem = (uid or "paprika").replace("/", "_")
    mapped = {
        "uid": uid,
        "title": as_str(data.get("name")) or "Untitled recipe",
        "description": description_text(data.get("description")),
        "ingredients": as_str(data.get("ingredients")),
        "instructions": as_str(data.get("directions")),
        "notes": as_str(data.get("notes")),
        "nutrition": as_str(data.get("nutritional_info")),
        "yield_text": as_str(data.get("servings")),
        "prep_time": duration_text(data.get("prep_time")),
        "cook_time": duration_text(data.get("cook_time")),
        "total_time": duration_text(data.get("total_time")),
        "source": source,
        "source_url": source_url,
        "image_path": _paprika_image(data, stem),
        "tags": tag_names(data.get("categories")),
        "favorite": bool(data.get("on_favorites") or data.get("favorite")),
        "want_to_cook": False,
    }
    return require_recipe_payload(mapped)
