"""Tandoor nested-zip recipe export import."""

from __future__ import annotations

import io
import json
import zipfile
from typing import Any

from pinchbowl.importers.archive import (
    find_named_member,
    is_image_name,
    normalize_zip_name,
    read_image_member,
    read_zip_member,
    zip_namelist,
)
from pinchbowl.importers.common import (
    as_str,
    description_text,
    duration_text,
    minutes_value,
    named,
    namespaced_uid,
    require_recipe_payload,
    save_image_payload,
    source_fields,
    tag_names,
)
from pinchbowl.mela import MAX_RECIPE_BYTES


def is_tandoor_outer_member(name: str) -> bool:
    return normalize_zip_name(name).lower().endswith(".zip")


def inner_zip_has_recipe(raw: bytes) -> bool:
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as inner:
            return any(
                normalize_zip_name(n).lower().endswith("recipe.json") for n in zip_namelist(inner)
            )
    except (zipfile.BadZipFile, ValueError, OSError):
        return False


def _format_amount(value: Any) -> str:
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
    text = f"{number:.4f}".rstrip("0").rstrip(".")
    return text


def format_tandoor_ingredient(item: Any) -> str:
    if isinstance(item, str):
        return as_str(item)
    if not isinstance(item, dict):
        return as_str(item)
    original = as_str(item.get("original_text"))
    food = named(item.get("food"))
    note = as_str(item.get("note"))
    if item.get("is_header"):
        label = original or food or note
        if not label:
            return ""
        return label if label.endswith(":") else f"{label}:"
    if original:
        return original
    if item.get("no_amount"):
        amount = ""
    else:
        amount = _format_amount(item.get("amount"))
    unit = named(item.get("unit"))
    parts = [part for part in (amount, unit, food, note) if part]
    return " ".join(parts)


def _step_order(step: dict[str, Any], index: int) -> tuple[int, int]:
    try:
        order = int(step.get("order"))
    except (TypeError, ValueError):
        order = index
    return order, index


def _recipe_json_name(names: list[str]) -> str | None:
    exact = find_named_member(names, "recipe.json")
    if exact:
        return exact
    matches = [n for n in names if normalize_zip_name(n).lower().endswith("/recipe.json")]
    return matches[0] if matches else None


def _image_member(names: list[str]) -> str | None:
    preferred = find_named_member(
        names,
        "image.webp",
        "image.jpg",
        "image.jpeg",
        "image.png",
        "image.gif",
    )
    if preferred:
        return preferred
    for name in names:
        base = normalize_zip_name(name).rsplit("/", 1)[-1].lower()
        if base.startswith("image.") and is_image_name(name):
            return name
    for name in names:
        if is_image_name(name):
            return name
    return None


def parse_tandoor_recipe(
    data: dict[str, Any],
    *,
    image_bytes: bytes = b"",
    fallback_id: str = "",
) -> dict[str, Any]:
    raw_id = data.get("id") or data.get("file_uid") or fallback_id
    uid = namespaced_uid("tandoor", raw_id)
    steps_raw = data.get("steps") or []
    if not isinstance(steps_raw, list):
        steps_raw = []
    indexed: list[tuple[tuple[int, int], dict[str, Any]]] = []
    for index, step in enumerate(steps_raw):
        if isinstance(step, dict):
            indexed.append((_step_order(step, index), step))
    indexed.sort(key=lambda item: item[0])
    steps = [step for _order, step in indexed]

    ingredient_steps = [
        step
        for step in steps
        if isinstance(step.get("ingredients"), list) and step.get("ingredients")
    ]
    use_headers = len(ingredient_steps) > 1

    ingredients: list[str] = []
    instructions: list[str] = []
    for step in steps:
        name = as_str(step.get("name"))
        step_ings = step.get("ingredients") or []
        if not isinstance(step_ings, list):
            step_ings = []
        if use_headers and name and step_ings:
            header = name if name.endswith(":") else f"{name}:"
            if not ingredients or ingredients[-1] != header:
                ingredients.append(header)
        for item in step_ings:
            line = format_tandoor_ingredient(item)
            if line:
                ingredients.append(line)
        instruction = as_str(step.get("instruction"))
        if instruction:
            if name and use_headers:
                instructions.append(f"# {name}")
            instructions.append(instruction)

    working = minutes_value(data.get("working_time"))
    waiting = minutes_value(data.get("waiting_time"))
    total = None
    if working is not None and waiting is not None:
        total = working + waiting
    elif working is not None:
        total = working
    elif waiting is not None:
        total = waiting

    yield_text = as_str(data.get("servings_text")) or as_str(data.get("servings"))
    source, source_url = source_fields(as_str(data.get("source_url")))
    stem = (uid or "tandoor").replace("/", "_")
    image_path = save_image_payload(image_bytes, stem=stem) if image_bytes else ""
    mapped = {
        "uid": uid,
        "title": as_str(data.get("name")) or "Untitled recipe",
        "description": description_text(data.get("description")),
        "ingredients": "\n".join(ingredients),
        "instructions": "\n".join(instructions),
        "notes": "",
        "nutrition": as_str(data.get("nutrition"))
        if isinstance(data.get("nutrition"), str)
        else "",
        "yield_text": yield_text,
        "prep_time": duration_text(working if working is not None else data.get("working_time")),
        "cook_time": duration_text(waiting if waiting is not None else data.get("waiting_time")),
        "total_time": duration_text(total) if total is not None else "",
        "source": source,
        "source_url": source_url,
        "image_path": image_path,
        "tags": tag_names(data.get("keywords")),
        "favorite": False,
        "want_to_cook": False,
    }
    return require_recipe_payload(mapped)


def parse_tandoor_inner_zip(raw: bytes, *, fallback_id: str = "") -> dict[str, Any]:
    try:
        inner = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile as exc:
        raise ValueError("Invalid Tandoor recipe archive") from exc
    with inner:
        names = zip_namelist(inner)
        json_name = _recipe_json_name(names)
        if json_name is None:
            raise ValueError("Tandoor archive is missing recipe.json")
        payload = read_zip_member(inner, json_name, max_bytes=MAX_RECIPE_BYTES)
        try:
            data = json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("Invalid Tandoor recipe.json") from exc
        if not isinstance(data, dict):
            raise ValueError("Invalid Tandoor recipe.json")
        image_name = _image_member(names)
        image_bytes = b""
        if image_name:
            try:
                image_bytes = read_image_member(inner, image_name)
            except ValueError:
                image_bytes = b""
        return parse_tandoor_recipe(data, image_bytes=image_bytes, fallback_id=fallback_id)
