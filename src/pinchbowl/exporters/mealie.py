"""Mealie JSON and recipe-export zip serializers."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path
from typing import Any

from pinchbowl.duration import to_iso8601_duration
from pinchbowl.exporters.common import (
    ingredient_lines,
    instruction_lines,
    json_bytes,
    recipe_image,
    slugify,
    source_url_and_label,
    stable_uuid,
    unique_slug,
)
from pinchbowl.exporters.session import ArchiveExportSession, export_archive
from pinchbowl.models import Recipe


def _iso_or_raw(text: str) -> str | None:
    raw = (text or "").strip()
    if not raw:
        return None
    iso = to_iso8601_duration(raw)
    if iso:
        return iso
    return raw


def _mealie_ingredients(recipe: Recipe) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    pending_title = ""

    def emit(title: str, line: str) -> None:
        items.append(
            {
                "title": title or None,
                "note": "",
                "unit": None,
                "food": None,
                "quantity": 0,
                "display": line,
                "originalText": line,
            }
        )

    for line in ingredient_lines(recipe):
        if line.endswith(":"):
            if pending_title:
                emit(pending_title, "")
            pending_title = line[:-1].strip() or line
            continue
        emit(pending_title, line)
        pending_title = ""
    if pending_title:
        emit(pending_title, "")
    return items


def recipe_to_mealie(recipe: Recipe, *, slug: str | None = None) -> dict[str, Any]:
    source_url, _source = source_url_and_label(recipe)
    recipe_slug = slug or slugify(recipe.title)
    return {
        "id": stable_uuid(recipe),
        "slug": recipe_slug,
        "name": recipe.title,
        "description": recipe.description,
        "notes": recipe.notes,
        "recipeYield": recipe.yield_text,
        "prepTime": _iso_or_raw(recipe.prep_time),
        "performTime": _iso_or_raw(recipe.cook_time),
        "totalTime": _iso_or_raw(recipe.total_time),
        "orgURL": source_url or None,
        "tags": [{"name": tag, "slug": slugify(tag)} for tag in recipe.tags],
        "recipeCategory": [],
        "recipeIngredient": _mealie_ingredients(recipe),
        "recipeInstructions": [
            {"title": "", "text": step} for step in instruction_lines(recipe)
        ],
    }


def export_mealie_json_bytes(recipe: Recipe) -> bytes:
    return json_bytes(recipe_to_mealie(recipe))


def _write_mealie_member(
    zf: zipfile.ZipFile, recipe: Recipe, _index: int, state: dict[str, Any]
) -> None:
    used: set[str] = state["used"]
    slug = unique_slug(recipe.title, used)
    zf.writestr(f"recipes/{slug}/{slug}.json", json_bytes(recipe_to_mealie(recipe, slug=slug)))
    data, ext = recipe_image(recipe)
    if data:
        zf.writestr(f"recipes/{slug}/images/original.{ext}", data)


class MealieExportSession(ArchiveExportSession):
    def __init__(self, path: Path, recipes: list[Recipe]) -> None:
        super().__init__(path, recipes, _write_mealie_member)


def export_mealie_archive(path: Path, recipes: list[Recipe]) -> int:
    return export_archive(path, recipes, _write_mealie_member)


def export_mealie_zip_bytes(recipe: Recipe) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        _write_mealie_member(zf, recipe, 1, {"used": set()})
    return buf.getvalue()
