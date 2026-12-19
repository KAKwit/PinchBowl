"""Shared helpers for recipe format exporters."""

from __future__ import annotations

import json
import re
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from pinchbowl.duration import parse_minutes
from pinchbowl.images import sniff_image
from pinchbowl.models import Recipe

_SAFE_FILENAME = re.compile(r"[^\w\s.-]+", re.UNICODE)
_SLUG_STRIP = re.compile(r"[^\w\s-]+", re.UNICODE)
_UID_PREFIXES = ("paprika:", "tandoor:", "mealie:")
_SERVINGS = re.compile(r"(\d+(?:\.\d+)?)")


def sanitized_stem(title: str) -> str:
    stem = _SAFE_FILENAME.sub("", (title or "").strip())
    stem = re.sub(r"\s+", " ", stem).strip(" .") or "recipe"
    return stem[:80]


def unique_archive_name(stem: str, suffix: str, used: set[str], extra: str = "") -> str:
    if not suffix.startswith("."):
        suffix = f".{suffix}"
    name = f"{stem}{suffix}"
    if name not in used:
        used.add(name)
        return name
    token = (extra or "dup").replace("/", "_")[:24] or "dup"
    name = f"{stem}-{token}{suffix}"
    if name not in used:
        used.add(name)
        return name
    n = 2
    while True:
        name = f"{stem}-{token}-{n}{suffix}"
        if name not in used:
            used.add(name)
            return name
        n += 1


def slugify(text: str) -> str:
    raw = (text or "").strip().lower()
    raw = _SLUG_STRIP.sub("", raw)
    raw = re.sub(r"[-\s]+", "-", raw).strip("-")
    return raw or "recipe"


def unique_slug(base: str, used: set[str]) -> str:
    slug = slugify(base)
    if slug not in used:
        used.add(slug)
        return slug
    n = 2
    while True:
        candidate = f"{slug}-{n}"
        if candidate not in used:
            used.add(candidate)
            return candidate
        n += 1


def _strip_uid_prefix(uid: str) -> str:
    raw = (uid or "").strip()
    for prefix in _UID_PREFIXES:
        if raw.startswith(prefix):
            return raw[len(prefix) :]
    return raw


def stable_uuid(recipe: Recipe) -> str:
    raw = _strip_uid_prefix(recipe.uid)
    if raw:
        try:
            return str(uuid.UUID(raw))
        except ValueError:
            pass
        return str(uuid.uuid5(uuid.NAMESPACE_URL, f"pinchbowl:{raw}"))
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"pinchbowl:id:{recipe.id}"))


def recipe_image(recipe: Recipe) -> tuple[bytes, str]:
    path = (recipe.image_path or "").strip()
    if not path:
        return b"", ""
    try:
        data = Path(path).read_bytes()
    except OSError:
        return b"", ""
    if not data:
        return b"", ""
    ext = sniff_image(data) or Path(path).suffix.lstrip(".").lower()
    if ext == "jpeg":
        ext = "jpg"
    return data, ext or "jpg"


def source_url_and_label(recipe: Recipe) -> tuple[str, str]:
    url = (recipe.source_url or "").strip()
    label = (recipe.source or "").strip()
    if url.startswith("http://") or url.startswith("https://"):
        host = (urlsplit(url).hostname or "").removeprefix("www.")
        return url, label or host
    return "", label


def ingredient_lines(recipe: Recipe) -> list[str]:
    return [line.strip() for line in (recipe.ingredients or "").splitlines() if line.strip()]


def instruction_lines(recipe: Recipe) -> list[str]:
    return [line.strip() for line in (recipe.instructions or "").splitlines() if line.strip()]


def parse_servings_number(yield_text: str) -> int | float:
    match = _SERVINGS.search(yield_text or "")
    if not match:
        return 1
    number = float(match.group(1))
    if number == int(number):
        return int(number)
    return number


def minutes_or_zero(text: str) -> int:
    minutes = parse_minutes(text or "")
    if minutes is None:
        return 0
    return max(0, int(minutes))


def json_bytes(data: dict[str, Any]) -> bytes:
    return (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def ensure_suffix(path: Path, suffix: str) -> Path:
    if not suffix.startswith("."):
        suffix = f".{suffix}"
    if path.suffix.lower() != suffix.lower():
        return path.with_suffix(suffix)
    return path
