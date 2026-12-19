"""Paprika ``.paprikarecipe`` / ``.paprikarecipes`` export."""

from __future__ import annotations

import base64
import gzip
import zipfile
from pathlib import Path
from typing import Any

from pinchbowl.exporters.common import (
    ingredient_lines,
    instruction_lines,
    json_bytes,
    recipe_image,
    sanitized_stem,
    source_url_and_label,
    stable_uuid,
    unique_archive_name,
)
from pinchbowl.exporters.session import ArchiveExportSession, export_archive
from pinchbowl.models import Recipe


def recipe_to_paprika(recipe: Recipe) -> dict[str, Any]:
    uid = stable_uuid(recipe)
    source_url, source = source_url_and_label(recipe)
    payload: dict[str, Any] = {
        "uid": uid,
        "name": recipe.title,
        "ingredients": "\n".join(ingredient_lines(recipe)),
        "directions": "\n".join(instruction_lines(recipe)),
        "description": recipe.description,
        "notes": recipe.notes,
        "nutritional_info": recipe.nutrition,
        "prep_time": recipe.prep_time,
        "cook_time": recipe.cook_time,
        "total_time": recipe.total_time,
        "servings": recipe.yield_text,
        "source": source,
        "source_url": source_url,
        "categories": list(recipe.tags),
        "on_favorites": bool(recipe.favorite),
    }
    data, ext = recipe_image(recipe)
    if data:
        payload["photo"] = f"{uid}.{ext}"
        payload["photo_data"] = base64.b64encode(data).decode("ascii")
    return payload


def paprika_json_bytes(recipe: Recipe) -> bytes:
    return json_bytes(recipe_to_paprika(recipe))


def export_paprika_bytes(recipe: Recipe) -> bytes:
    return gzip.compress(paprika_json_bytes(recipe))


def _write_paprika_member(
    zf: zipfile.ZipFile, recipe: Recipe, _index: int, state: dict[str, Any]
) -> None:
    used: set[str] = state["used"]
    extra = (recipe.uid or str(recipe.id)).replace("/", "_")
    name = unique_archive_name(sanitized_stem(recipe.title), ".paprikarecipe", used, extra)
    zf.writestr(name, export_paprika_bytes(recipe))


class PaprikaExportSession(ArchiveExportSession):
    def __init__(self, path: Path, recipes: list[Recipe]) -> None:
        super().__init__(path, recipes, _write_paprika_member)


def export_paprika_archive(path: Path, recipes: list[Recipe]) -> int:
    return export_archive(path, recipes, _write_paprika_member)
