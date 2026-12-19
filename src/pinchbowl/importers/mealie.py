"""Mealie JSON, recipe-export zip, and backup-zip import."""

from __future__ import annotations

import json
import zipfile
from collections import defaultdict
from pathlib import PurePosixPath
from typing import Any

from pinchbowl.importers.archive import (
    find_named_member,
    normalize_zip_name,
    read_image_member,
    read_zip_member,
    zip_namelist,
)
from pinchbowl.importers.common import (
    as_str,
    description_text,
    duration_text,
    named,
    namespaced_uid,
    require_recipe_payload,
    save_image_payload,
    source_fields,
    tag_names,
)
from pinchbowl.mela import MAX_RECIPE_BYTES
from pinchbowl.schema_recipe import normalize_yield_text

_MEALIE_KEYS = (
    "slug",
    "orgURL",
    "org_url",
    "groupId",
    "group_id",
    "orgId",
    "org_id",
    "householdId",
    "household_id",
    "performTime",
    "perform_time",
)


def _ingredient_list(data: dict[str, Any]) -> Any:
    if "recipeIngredient" in data:
        return data.get("recipeIngredient")
    return data.get("recipe_ingredient")


def _instruction_list(data: dict[str, Any]) -> Any:
    if "recipeInstructions" in data:
        return data.get("recipeInstructions")
    return data.get("recipe_instructions")


def is_mealie_recipe(data: dict[str, Any]) -> bool:
    ingredients = _ingredient_list(data)
    if ingredients is None and _instruction_list(data) is None:
        return False
    return any(data.get(key) not in (None, "") for key in _MEALIE_KEYS)


def _format_quantity(value: Any) -> str:
    if value is None or value == "" or isinstance(value, bool):
        return ""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return as_str(value)
    if number == 0:
        return ""
    if number == int(number):
        return str(int(number))
    return f"{number:.4f}".rstrip("0").rstrip(".")


def format_mealie_ingredient(item: Any) -> list[str]:
    if isinstance(item, str):
        text = as_str(item)
        return [text] if text else []
    if not isinstance(item, dict):
        text = as_str(item)
        return [text] if text else []
    lines: list[str] = []
    title = as_str(item.get("title"))
    if title:
        lines.append(title if title.endswith(":") else f"{title}:")
    display = as_str(item.get("display"))
    original = as_str(item.get("originalText") or item.get("original_text"))
    line = display or original
    if not line:
        quantity = _format_quantity(item.get("quantity"))
        unit = named(item.get("unit"))
        food = named(item.get("food"))
        note = as_str(item.get("note"))
        line = " ".join(part for part in (quantity, unit, food, note) if part)
    if line:
        lines.append(line)
    return lines


def format_mealie_ingredients(values: Any) -> str:
    if isinstance(values, str):
        return as_str(values)
    if not isinstance(values, list):
        return as_str(values)
    lines: list[str] = []
    for item in values:
        lines.extend(format_mealie_ingredient(item))
    return "\n".join(lines)


def format_mealie_instructions(values: Any) -> str:
    if isinstance(values, str):
        return as_str(values)
    if not isinstance(values, list):
        return as_str(values)
    lines: list[str] = []
    for step in values:
        if isinstance(step, str):
            text = as_str(step)
            if text:
                lines.append(text)
            continue
        if not isinstance(step, dict):
            text = as_str(step)
            if text:
                lines.append(text)
            continue
        title = as_str(step.get("title") or step.get("name"))
        text = as_str(step.get("text") or step.get("instruction"))
        if title and text:
            lines.append(f"{title}: {text}" if not text.startswith(title) else text)
        elif text:
            lines.append(text)
        elif title:
            lines.append(title)
    return "\n".join(lines)


def _mealie_tags(data: dict[str, Any]) -> list[str]:
    tags = tag_names(data.get("tags"))
    categories = tag_names(data.get("recipeCategory") or data.get("recipe_category"))
    return tag_names(tags + categories)


def parse_mealie_recipe(data: dict[str, Any], *, image_bytes: bytes = b"") -> dict[str, Any]:
    raw_id = data.get("id") or data.get("slug")
    uid = namespaced_uid("mealie", raw_id)
    source, source_url = source_fields(as_str(data.get("orgURL") or data.get("org_url")))
    cook = data.get("performTime")
    if cook in (None, ""):
        cook = data.get("perform_time")
    if cook in (None, ""):
        cook = data.get("cookTime") or data.get("cook_time")
    stem = (uid or "mealie").replace("/", "_")
    mapped = {
        "uid": uid,
        "title": as_str(data.get("name") or data.get("title")) or "Untitled recipe",
        "description": description_text(data.get("description")),
        "ingredients": format_mealie_ingredients(_ingredient_list(data)),
        "instructions": format_mealie_instructions(_instruction_list(data)),
        "notes": as_str(data.get("notes")),
        "nutrition": as_str(data.get("nutrition"))
        if isinstance(data.get("nutrition"), str)
        else "",
        "yield_text": normalize_yield_text(
            data.get("recipeYield") if "recipeYield" in data else data.get("recipe_yield")
        ),
        "prep_time": duration_text(data.get("prepTime") or data.get("prep_time")),
        "cook_time": duration_text(cook),
        "total_time": duration_text(data.get("totalTime") or data.get("total_time")),
        "source": source,
        "source_url": source_url,
        "image_path": save_image_payload(image_bytes, stem=stem) if image_bytes else "",
        "tags": _mealie_tags(data),
        "favorite": bool(data.get("favorite") or data.get("isFavorite")),
        "want_to_cook": False,
    }
    return require_recipe_payload(mapped)


def _posix_parent(name: str) -> str:
    parent = str(PurePosixPath(normalize_zip_name(name)).parent)
    return "" if parent == "." else parent


def _mealie_image_candidates(json_name: str) -> list[str]:
    parent = _posix_parent(json_name)
    prefix = f"{parent}/" if parent else ""
    stem = PurePosixPath(normalize_zip_name(json_name)).stem
    folders = [f"{prefix}images", f"{prefix}{stem}/images"]
    names: list[str] = []
    for folder in folders:
        for ext in ("webp", "jpg", "jpeg", "png", "gif"):
            names.append(f"{folder}/original.{ext}")
    return names


def find_mealie_image(zf: zipfile.ZipFile, json_name: str) -> bytes:
    names = zip_namelist(zf)
    hit = find_named_member(names, *_mealie_image_candidates(json_name))
    if hit is None:
        return b""
    try:
        return read_image_member(zf, hit)
    except ValueError:
        return b""


def mealie_export_json_members(names: list[str]) -> list[str]:
    found: list[str] = []
    for name in names:
        norm = normalize_zip_name(name)
        lower = norm.lower()
        parts = [p for p in lower.split("/") if p]
        if not parts or not parts[-1].endswith(".json"):
            continue
        if parts[0] not in {"recipes"}:
            continue
        if parts[-1] in {"database.json"}:
            continue
        found.append(name)
    return found


def is_mealie_zip(names: list[str]) -> bool:
    lowered = [normalize_zip_name(n).lower() for n in names]
    if "database.json" in lowered:
        return True
    return bool(mealie_export_json_members(names))


def load_json_member(zf: zipfile.ZipFile, name: str) -> Any:
    raw = read_zip_member(zf, name, max_bytes=MAX_RECIPE_BYTES)
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("Invalid Mealie recipe JSON") from exc


def _index_by_id(rows: Any) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    if not isinstance(rows, list):
        return out
    for row in rows:
        if isinstance(row, dict) and row.get("id") is not None:
            out[str(row["id"])] = row
    return out


def _group_by_recipe(rows: Any) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    if not isinstance(rows, list):
        return grouped
    for row in rows:
        if not isinstance(row, dict):
            continue
        recipe_id = row.get("recipe_id")
        if recipe_id is None:
            continue
        grouped[str(recipe_id)].append(row)
    return grouped


def _position(row: dict[str, Any]) -> tuple[int, str]:
    try:
        pos = int(row.get("position") if row.get("position") is not None else row.get("order") or 0)
    except (TypeError, ValueError):
        pos = 0
    return pos, str(row.get("id") or "")


def _assoc_names(
    recipe_id: str,
    links: Any,
    table: dict[str, dict[str, Any]],
    *,
    id_keys: tuple[str, ...],
) -> list[str]:
    names: list[str] = []
    if not isinstance(links, list):
        return names
    for link in links:
        if not isinstance(link, dict):
            continue
        if str(link.get("recipe_id") or "") != recipe_id:
            continue
        for key in id_keys:
            target = link.get(key)
            if target is None:
                continue
            row = table.get(str(target))
            if row:
                names.append(as_str(row.get("name")))
            break
    return names


def _hydrate_ingredient(
    row: dict[str, Any],
    foods: dict[str, dict[str, Any]],
    units: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    item = dict(row)
    food = item.get("food")
    if not isinstance(food, dict) and item.get("food_id") is not None:
        item["food"] = foods.get(str(item["food_id"])) or food
    unit = item.get("unit")
    if not isinstance(unit, dict) and item.get("unit_id") is not None:
        item["unit"] = units.get(str(item["unit_id"])) or unit
    return item


def backup_image_bytes(zf: zipfile.ZipFile, recipe_id: str) -> bytes:
    names = zip_namelist(zf)
    candidates = []
    for ext in ("webp", "jpg", "jpeg", "png", "gif"):
        candidates.append(f"data/recipes/{recipe_id}/images/original.{ext}")
        candidates.append(f"recipes/{recipe_id}/images/original.{ext}")
    hit = find_named_member(names, *candidates)
    if hit is None:
        return b""
    try:
        return read_image_member(zf, hit)
    except ValueError:
        return b""


def backup_recipe_payloads(database: dict[str, Any]) -> list[dict[str, Any]]:
    recipes = database.get("recipes") or []
    if not isinstance(recipes, list):
        raise ValueError("Mealie backup has no recipes")
    ingredients = _group_by_recipe(database.get("recipes_ingredients"))
    instructions = _group_by_recipe(database.get("recipe_instructions"))
    foods = _index_by_id(database.get("ingredients_foods") or database.get("foods"))
    units = _index_by_id(database.get("ingredients_units") or database.get("units"))
    tags = _index_by_id(database.get("tags"))
    categories = _index_by_id(
        database.get("categories") or database.get("recipe_categories")
    )
    tag_links = database.get("recipes_to_tags") or database.get("recipe_tags") or []
    cat_links = (
        database.get("recipes_to_categories")
        or database.get("recipes_categories")
        or []
    )

    payloads: list[dict[str, Any]] = []
    for recipe in recipes:
        if not isinstance(recipe, dict):
            continue
        recipe_id = str(recipe.get("id") or "")
        data = dict(recipe)
        if _ingredient_list(data) is None and recipe_id:
            rows = sorted(ingredients.get(recipe_id, []), key=_position)
            data["recipeIngredient"] = [
                _hydrate_ingredient(row, foods, units) for row in rows
            ]
        if _instruction_list(data) is None and recipe_id:
            rows = sorted(instructions.get(recipe_id, []), key=_position)
            data["recipeInstructions"] = rows
        if not data.get("tags") and recipe_id:
            data["tags"] = _assoc_names(recipe_id, tag_links, tags, id_keys=("tag_id", "id"))
        if not data.get("recipeCategory") and not data.get("recipe_category") and recipe_id:
            data["recipeCategory"] = _assoc_names(
                recipe_id, cat_links, categories, id_keys=("category_id", "id")
            )
        payloads.append(data)
    return payloads
