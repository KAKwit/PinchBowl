"""Tandoor nested-zip recipe export."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path
from typing import Any

from pinchbowl.exporters.common import (
    ingredient_lines,
    instruction_lines,
    json_bytes,
    minutes_or_zero,
    parse_servings_number,
    recipe_image,
    sanitized_stem,
    source_url_and_label,
    stable_uuid,
    unique_archive_name,
)
from pinchbowl.exporters.session import ArchiveExportSession, export_archive
from pinchbowl.models import Recipe


def _tandoor_ingredient(line: str) -> dict[str, Any]:
    item: dict[str, Any] = {
        "original_text": line,
        "food": {"name": line},
        "amount": 0,
        "unit": None,
        "note": "",
    }
    if line.endswith(":"):
        item["is_header"] = True
    return item


def _tandoor_description(recipe: Recipe) -> str:
    description = (recipe.description or "").strip()
    notes = (recipe.notes or "").strip()
    if description and notes:
        return f"{description}\n\n{notes}"
    return description or notes


def recipe_to_tandoor(recipe: Recipe) -> dict[str, Any]:
    source_url, _source = source_url_and_label(recipe)
    ingredients = [_tandoor_ingredient(line) for line in ingredient_lines(recipe)]
    steps: list[dict[str, Any]] = [
        {
            "name": "",
            "order": 0,
            "instruction": "",
            "ingredients": ingredients,
        }
    ]
    for index, text in enumerate(instruction_lines(recipe), start=1):
        steps.append(
            {
                "name": "",
                "order": index,
                "instruction": text,
                "ingredients": [],
            }
        )
    return {
        "id": stable_uuid(recipe),
        "name": recipe.title,
        "description": _tandoor_description(recipe),
        "servings": parse_servings_number(recipe.yield_text),
        "servings_text": recipe.yield_text,
        "working_time": minutes_or_zero(recipe.prep_time),
        "waiting_time": minutes_or_zero(recipe.cook_time),
        "source_url": source_url,
        "keywords": [{"name": tag} for tag in recipe.tags],
        "steps": steps,
    }


def tandoor_inner_zip_bytes(recipe: Recipe) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as inner:
        inner.writestr("recipe.json", json_bytes(recipe_to_tandoor(recipe)))
        data, ext = recipe_image(recipe)
        if data:
            inner.writestr(f"image.{ext}", data)
    return buf.getvalue()


def _write_tandoor_member(
    zf: zipfile.ZipFile, recipe: Recipe, index: int, state: dict[str, Any]
) -> None:
    used: set[str] = state["used"]
    stem = f"{index}_{sanitized_stem(recipe.title)}"
    extra = (recipe.uid or str(recipe.id)).replace("/", "_")
    name = unique_archive_name(stem, ".zip", used, extra)
    zf.writestr(name, tandoor_inner_zip_bytes(recipe))


class TandoorExportSession(ArchiveExportSession):
    def __init__(self, path: Path, recipes: list[Recipe]) -> None:
        super().__init__(path, recipes, _write_tandoor_member)


def export_tandoor_archive(path: Path, recipes: list[Recipe]) -> int:
    return export_archive(path, recipes, _write_tandoor_member)


def export_tandoor_bytes(recipe: Recipe) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as outer:
        name = f"1_{sanitized_stem(recipe.title)}.zip"
        outer.writestr(name, tandoor_inner_zip_bytes(recipe))
    return buf.getvalue()
