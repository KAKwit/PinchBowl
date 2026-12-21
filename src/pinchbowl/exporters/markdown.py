"""Markdown recipe zip serializer."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path
from typing import Any

from pinchbowl.directions import parse_instructions
from pinchbowl.duration import format_duration_text
from pinchbowl.exporters.common import (
    ingredient_lines,
    recipe_image,
    source_url_and_label,
    unique_slug,
)
from pinchbowl.exporters.session import ArchiveExportSession, export_archive
from pinchbowl.models import Recipe
from pinchbowl.textutil import decode_entities


def _yaml_quote(value: str) -> str:
    escaped = (value or "").replace("\\", "\\\\").replace('"', '\\"')
    escaped = escaped.replace("\n", "\\n")
    return f'"{escaped}"'


def _markdown_source(recipe: Recipe) -> str:
    url, label = source_url_and_label(recipe)
    return url or label


def _ingredient_heading(line: str) -> str | None:
    if line.startswith("#"):
        heading = line.lstrip("#").strip()
        return heading or None
    if line.endswith(":"):
        heading = line[:-1].strip()
        return heading or None
    return None


def _ingredients_markdown(recipe: Recipe) -> list[str]:
    lines: list[str] = []
    for raw in ingredient_lines(recipe):
        line = decode_entities(raw).strip()
        if not line:
            continue
        heading = _ingredient_heading(line)
        if heading:
            if lines:
                lines.append("")
            lines.append(f"### {heading}")
            continue
        lines.append(f"- {line}")
    return lines


def _directions_markdown(recipe: Recipe) -> list[str]:
    parsed, _max_digits = parse_instructions(recipe.instructions)
    lines: list[str] = []
    next_step = 1
    for item in parsed:
        kind = item[0]
        if kind == "heading":
            heading = str(item[1]).strip()
            if not heading:
                continue
            if lines:
                lines.append("")
            lines.append(f"### {heading}")
            continue
        if kind == "step":
            marker = str(item[1])
            body = str(item[2]).strip()
            digits = marker.rstrip(".)")
            try:
                number = int(digits)
                next_step = number + 1
            except ValueError:
                number = next_step
                next_step += 1
            lines.append(f"{number}. {body}" if body else f"{number}.")
            continue
        body = str(item[1]).strip()
        lines.append(f"{next_step}. {body}" if body else f"{next_step}.")
        next_step += 1
    return lines


def _frontmatter(recipe: Recipe, *, image_rel: str | None) -> list[str]:
    lines = ["---", f"title: {_yaml_quote(decode_entities(recipe.title).strip() or 'Recipe')}"]
    source = _markdown_source(recipe)
    if source:
        lines.append(f"source: {_yaml_quote(source)}")
    for key, raw in (
        ("prep_time", recipe.prep_time),
        ("cook_time", recipe.cook_time),
        ("total_time", recipe.total_time),
    ):
        value = format_duration_text(raw)
        if value:
            lines.append(f"{key}: {_yaml_quote(value)}")
    yield_text = decode_entities(recipe.yield_text).strip()
    if yield_text:
        lines.append(f"yield: {_yaml_quote(yield_text)}")
    lines.append(f"favorite: {'true' if recipe.favorite else 'false'}")
    tags = [decode_entities(tag).strip() for tag in recipe.tags if decode_entities(tag).strip()]
    if tags:
        lines.append("tags:")
        lines.extend(f"  - {_yaml_quote(tag)}" for tag in tags)
    if image_rel:
        lines.append(f"image: {_yaml_quote(image_rel)}")
    lines.append("---")
    return lines


def recipe_to_markdown(recipe: Recipe, *, slug: str, image_rel: str | None = None) -> str:
    """Render a recipe as Markdown with YAML frontmatter."""
    title = decode_entities(recipe.title).strip() or "Recipe"
    parts: list[str] = _frontmatter(recipe, image_rel=image_rel)
    parts.append("")
    parts.append(f"# {title}")
    if image_rel:
        parts.append("")
        parts.append(f"![{title}]({image_rel})")
    description = decode_entities(recipe.description).strip()
    if description:
        parts.append("")
        parts.append(description)
    ingredients = _ingredients_markdown(recipe)
    if ingredients:
        parts.append("")
        parts.append("## Ingredients")
        parts.append("")
        parts.extend(ingredients)
    directions = _directions_markdown(recipe)
    if directions:
        parts.append("")
        parts.append("## Directions")
        parts.append("")
        parts.extend(directions)
    notes = decode_entities(recipe.notes).strip()
    if notes:
        parts.append("")
        parts.append("## Notes")
        parts.append("")
        parts.append(notes)
    nutrition = decode_entities(recipe.nutrition).strip()
    if nutrition:
        parts.append("")
        parts.append("## Nutrition")
        parts.append("")
        parts.append(nutrition)
    return "\n".join(parts) + "\n"


def _write_markdown_member(
    zf: zipfile.ZipFile, recipe: Recipe, _index: int, state: dict[str, Any]
) -> None:
    used: set[str] = state["used"]
    slug = unique_slug(recipe.title, used)
    data, ext = recipe_image(recipe)
    image_rel = f"images/{slug}.{ext}" if data else None
    markdown = recipe_to_markdown(recipe, slug=slug, image_rel=image_rel)
    zf.writestr(f"{slug}.md", markdown.encode("utf-8"))
    if data and image_rel:
        zf.writestr(image_rel, data)


class MarkdownExportSession(ArchiveExportSession):
    def __init__(self, path: Path, recipes: list[Recipe]) -> None:
        super().__init__(path, recipes, _write_markdown_member)


def export_markdown_archive(path: Path, recipes: list[Recipe]) -> int:
    return export_archive(path, recipes, _write_markdown_member)


def export_markdown_zip_bytes(recipe: Recipe) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        _write_markdown_member(zf, recipe, 1, {"used": set()})
    return buf.getvalue()
