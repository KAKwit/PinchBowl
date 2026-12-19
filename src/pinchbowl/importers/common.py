"""Shared mapping helpers for third-party recipe importers."""

from __future__ import annotations

import base64
from typing import Any

from pinchbowl.duration import format_duration_text
from pinchbowl.images import MAX_BYTES, save_image_bytes
from pinchbowl.textutil import clean_description, decode_entities
from pinchbowl.urls import clean_url

_MAX_B64_CHARS = (MAX_BYTES * 4) // 3 + 4


def as_str(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return decode_entities(value.strip())
    return decode_entities(str(value).strip())


def named(value: Any) -> str:
    if isinstance(value, dict):
        return as_str(value.get("name") or value.get("text"))
    return as_str(value)


def namespaced_uid(prefix: str, raw: Any) -> str | None:
    text = as_str(raw)
    if not text:
        return None
    if text.startswith(f"{prefix}:"):
        return text
    return f"{prefix}:{text}"


def source_fields(url: str, label: str = "") -> tuple[str, str]:
    raw = (url or "").strip()
    source_url = ""
    if raw.startswith("http://") or raw.startswith("https://"):
        source_url = clean_url(raw)
    elif raw:
        source_url = clean_url(raw)
    if source_url:
        source = source_url.replace("https://", "").replace("http://", "")
        return source, source_url
    fallback = (label or raw).strip()
    return fallback, ""


def duration_text(value: Any) -> str:
    if value is None or value == "":
        return ""
    if isinstance(value, bool):
        return ""
    if isinstance(value, (int, float)):
        minutes = int(value)
        if minutes <= 0:
            return ""
        return format_duration_text(str(minutes))
    return format_duration_text(as_str(value))


def minutes_value(value: Any) -> int | None:
    if value is None or value == "" or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        minutes = int(value)
        return minutes if minutes > 0 else None
    text = as_str(value)
    if not text:
        return None
    try:
        minutes = int(float(text))
    except ValueError:
        return None
    return minutes if minutes > 0 else None


def description_text(value: Any) -> str:
    return clean_description(as_str(value))


def tag_names(values: Any) -> list[str]:
    if values is None:
        return []
    if isinstance(values, str):
        items = [part.strip() for part in values.split(",")]
    elif isinstance(values, list):
        items = values
    else:
        items = [values]
    out: list[str] = []
    seen: set[str] = set()
    for item in items:
        name = named(item)
        if not name:
            continue
        key = name.casefold()
        if key in seen:
            continue
        seen.add(key)
        out.append(name)
    return out


def save_base64_image(raw: Any, *, stem: str) -> str:
    text = as_str(raw)
    if not text or len(text) > _MAX_B64_CHARS:
        return ""
    if "," in text and text.lower().startswith("data:"):
        text = text.split(",", 1)[1]
    try:
        data = base64.b64decode(text, validate=False)
    except Exception:
        return ""
    if not data or len(data) > MAX_BYTES:
        return ""
    return save_image_bytes(data, stem=stem)


def save_image_payload(data: bytes, *, stem: str) -> str:
    if not data or len(data) > MAX_BYTES:
        return ""
    return save_image_bytes(data, stem=stem)


def require_recipe_payload(mapped: dict[str, Any]) -> dict[str, Any]:
    if not as_str(mapped.get("title")):
        raise ValueError("Recipe JSON is missing a title")
    if not as_str(mapped.get("ingredients")) and not as_str(mapped.get("instructions")):
        raise ValueError("Recipe JSON has no ingredients or instructions")
    return mapped
