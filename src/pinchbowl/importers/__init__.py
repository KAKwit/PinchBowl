"""Detect and import recipe files from Mealie, Mela, Paprika, Schema.org, and Tandoor."""

from __future__ import annotations

import json
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pinchbowl.importers.archive import (
    GZIP_MAGIC,
    MAX_ARCHIVE_UNCOMPRESSED,
    maybe_gunzip,
    normalize_zip_name,
    open_zip,
    read_file_bytes,
    read_zip_member,
    zip_namelist,
)
from pinchbowl.importers.mealie import (
    backup_image_bytes,
    backup_recipe_payloads,
    find_mealie_image,
    is_mealie_recipe,
    is_mealie_zip,
    load_json_member,
    mealie_export_json_members,
    parse_mealie_recipe,
)
from pinchbowl.importers.paprika import is_paprika_member, load_paprika_object, parse_paprika
from pinchbowl.importers.tandoor import (
    inner_zip_has_recipe,
    is_tandoor_outer_member,
    parse_tandoor_inner_zip,
)
from pinchbowl.mela import MAX_RECIPE_BYTES, MelaImportSession, parse_melarecipe
from pinchbowl.models import Recipe
from pinchbowl.recipe_io import _is_mela_recipe, map_recipe_file_data
from pinchbowl.schema_recipe import _walk_for_recipe, is_schema_recipe
from pinchbowl.store import Store


@dataclass
class ImportResult:
    imported: int
    skipped: int
    failed: int
    recipe: Recipe | None = None


def _looks_like_json_bytes(raw: bytes) -> bool:
    stripped = raw.lstrip()
    return stripped.startswith(b"{") or stripped.startswith(b"[")


def _load_json_path(path: Path) -> Any:
    raw = read_file_bytes(path, max_bytes=MAX_RECIPE_BYTES)
    if raw.startswith(GZIP_MAGIC):
        raw = maybe_gunzip(raw)
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Invalid JSON: {exc}") from exc


def classify_json(data: Any) -> str:
    if isinstance(data, dict) and is_mealie_recipe(data):
        return "mealie"
    if isinstance(data, (list, dict)):
        schema_node = _walk_for_recipe(data)
        if schema_node is not None:
            return "schema"
        if isinstance(data, dict) and is_schema_recipe(data):
            return "schema"
    if isinstance(data, dict) and _is_mela_recipe(data):
        return "mela"
    raise ValueError("Unrecognized recipe format")


def _zip_kind(names: list[str], zf: zipfile.ZipFile) -> str:
    lowered = [normalize_zip_name(n).lower() for n in names]
    if any(n.endswith(".melarecipe") for n in lowered):
        return "mela"
    if any(n.endswith(".paprikarecipe") for n in lowered):
        return "paprika"
    for name in names:
        if not is_tandoor_outer_member(name):
            continue
        try:
            raw = read_zip_member(zf, name, max_bytes=MAX_ARCHIVE_UNCOMPRESSED)
        except ValueError:
            continue
        if inner_zip_has_recipe(raw):
            return "tandoor"
    if is_mealie_zip(names):
        return "mealie"
    if any(n.endswith(".json") for n in lowered):
        return "mela"
    raise ValueError("Unrecognized recipe archive")


class ImportSession:
    """Import recipes from a local path one at a time for progress UI."""

    def __init__(self, path: Path, store: Store, *, new_only: bool = False) -> None:
        self.path = Path(path)
        self.store = store
        self.new_only = new_only
        self._zf: zipfile.ZipFile | None = None
        self._mela: MelaImportSession | None = None
        self._kind = ""
        self._members: list[Any] = []
        self._index = 0
        self._imported = 0
        self._skipped = 0
        self._failed = 0
        self.last_recipe: Recipe | None = None
        try:
            self._prepare()
        except Exception:
            self.close()
            raise

    def _prepare(self) -> None:
        suffix = self.path.suffix.lower()
        if suffix in {".melarecipe", ".melarecipes"}:
            self._open_mela()
            return
        if suffix == ".paprikarecipe":
            self._kind = "paprika-single"
            self._members = [self.path.name]
            return
        if suffix == ".paprikarecipes":
            self._open_paprika_archive()
            return
        if suffix == ".json":
            self._open_json()
            return
        if suffix == ".zip" or zipfile.is_zipfile(self.path):
            self._open_zip()
            return
        raw = read_file_bytes(self.path, max_bytes=MAX_RECIPE_BYTES)
        if raw.startswith(GZIP_MAGIC):
            self._kind = "paprika-single"
            self._members = [self.path.name]
            return
        if _looks_like_json_bytes(raw):
            self._open_json()
            return
        raise ValueError("Unrecognized recipe format")

    def _open_mela(self) -> None:
        self._kind = "mela"
        self._mela = MelaImportSession(self.path, self.store, new_only=self.new_only)
        self._members = list(range(self._mela.total))

    def _open_paprika_archive(self) -> None:
        self._zf = open_zip(self.path)
        self._kind = "paprika"
        self._members = [n for n in zip_namelist(self._zf) if is_paprika_member(n)]

    def _open_json(self) -> None:
        data = _load_json_path(self.path)
        kind = classify_json(data)
        self._kind = "json-mela" if kind == "mela" else kind
        self._members = [data]

    def _open_zip(self) -> None:
        self._zf = open_zip(self.path)
        names = zip_namelist(self._zf)
        self._kind = _zip_kind(names, self._zf)
        if self._kind == "mela":
            self._zf.close()
            self._zf = None
            self._open_mela()
            return
        if self._kind == "paprika":
            self._members = [n for n in names if is_paprika_member(n)]
            return
        if self._kind == "tandoor":
            members: list[str] = []
            assert self._zf is not None
            for name in names:
                if not is_tandoor_outer_member(name):
                    continue
                try:
                    raw = read_zip_member(
                        self._zf, name, max_bytes=MAX_ARCHIVE_UNCOMPRESSED
                    )
                except ValueError:
                    continue
                if inner_zip_has_recipe(raw):
                    members.append(name)
            self._members = members
            return
        if self._kind == "mealie":
            lowered = [normalize_zip_name(n).lower() for n in names]
            if "database.json" in lowered:
                db_name = next(n for n in names if normalize_zip_name(n).lower() == "database.json")
                raw = read_zip_member(
                    self._zf, db_name, max_bytes=MAX_ARCHIVE_UNCOMPRESSED
                )
                try:
                    database = json.loads(raw.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                    raise ValueError("Invalid Mealie backup") from exc
                if not isinstance(database, dict):
                    raise ValueError("Invalid Mealie backup")
                self._members = backup_recipe_payloads(database)
                self._kind = "mealie-backup"
                return
            self._members = mealie_export_json_members(names)
            return
        raise ValueError("Unrecognized recipe archive")

    @property
    def total(self) -> int:
        if self._mela is not None:
            return self._mela.total
        return len(self._members)

    @property
    def imported(self) -> int:
        if self._mela is not None:
            return self._mela.imported
        return self._imported

    @property
    def skipped(self) -> int:
        if self._mela is not None:
            return self._mela.skipped
        return self._skipped

    @property
    def failed(self) -> int:
        return self._failed

    def _remember(self, recipe: Recipe) -> None:
        self.last_recipe = recipe
        self._imported += 1

    def _already_present(self, mapped: dict[str, Any]) -> bool:
        uid = mapped.get("uid")
        if uid and self.store.find_by_uid(str(uid)) is not None:
            return True
        source_url = str(mapped.get("source_url") or "")
        if source_url and self.store.find_by_canonical_url(source_url) is not None:
            return True
        return False

    def _upsert(self, mapped: dict[str, Any]) -> Recipe:
        recipe = self.store.upsert_recipe(**mapped, update_existing=not self.new_only)
        self._remember(recipe)
        return recipe

    def _import_mela_next(self) -> tuple[int, str] | None:
        assert self._mela is not None
        before = self._mela.imported
        result = self._mela.import_next()
        if result is None:
            return None
        if self._mela.imported > before:
            row = self.store.conn.execute(
                "SELECT id FROM recipes ORDER BY updated_at DESC, id DESC LIMIT 1"
            ).fetchone()
            if row is not None:
                self.last_recipe = self.store.get(int(row["id"]))
        return result

    def import_next(self) -> tuple[int, str] | None:
        """Import one recipe. Returns ``(1-based index, title)`` or ``None`` if done."""
        if self._kind == "mela":
            return self._import_mela_next()
        while self._index < len(self._members):
            item = self._members[self._index]
            self._index += 1
            index = self._index
            try:
                mapped = self._map_item(item)
                if self.new_only and self._already_present(mapped):
                    self._skipped += 1
                    continue
                recipe = self._upsert(mapped)
            except Exception as exc:
                if self.total == 1:
                    if isinstance(exc, ValueError):
                        raise
                    raise ValueError(str(exc) or "Import failed") from exc
                self._failed += 1
                continue
            return index, recipe.title
        return None

    def _map_item(self, item: Any) -> dict[str, Any]:
        if self._kind == "paprika-single":
            raw = read_file_bytes(self.path, max_bytes=MAX_RECIPE_BYTES)
            return parse_paprika(load_paprika_object(raw))
        if self._kind == "paprika":
            assert self._zf is not None
            raw = read_zip_member(self._zf, str(item), max_bytes=MAX_RECIPE_BYTES)
            return parse_paprika(load_paprika_object(raw))
        if self._kind == "tandoor":
            assert self._zf is not None
            raw = read_zip_member(
                self._zf, str(item), max_bytes=MAX_ARCHIVE_UNCOMPRESSED
            )
            fallback = Path(normalize_zip_name(str(item))).stem
            return parse_tandoor_inner_zip(raw, fallback_id=fallback)
        if self._kind == "mealie" and isinstance(item, dict):
            return parse_mealie_recipe(item)
        if self._kind == "mealie":
            assert self._zf is not None
            data = load_json_member(self._zf, str(item))
            if not isinstance(data, dict):
                raise ValueError("Invalid Mealie recipe JSON")
            image = find_mealie_image(self._zf, str(item))
            return parse_mealie_recipe(data, image_bytes=image)
        if self._kind == "mealie-backup":
            if not isinstance(item, dict):
                raise ValueError("Invalid Mealie backup recipe")
            image = b""
            if self._zf is not None and item.get("id") is not None:
                image = backup_image_bytes(self._zf, str(item["id"]))
            return parse_mealie_recipe(item, image_bytes=image)
        if self._kind == "schema":
            return map_recipe_file_data(item)
        if self._kind == "json-mela":
            if not isinstance(item, dict):
                raise ValueError("Invalid .melarecipe file")
            mapped = parse_melarecipe(item)
            if not str(mapped.get("title") or "").strip():
                raise ValueError("Recipe JSON is missing a title")
            return mapped
        raise ValueError("Unrecognized recipe format")

    def close(self) -> None:
        if self._mela is not None:
            self._mela.close()
            self._mela = None
        if self._zf is not None:
            self._zf.close()
            self._zf = None

    def __enter__(self) -> ImportSession:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()


def detect_and_import_file(path: Path, store: Store) -> ImportResult:
    """Detect the recipe file format and import every recipe it contains."""
    with ImportSession(path, store) as session:
        while True:
            try:
                result = session.import_next()
            except ValueError:
                raise
            if result is None:
                break
        if session.imported == 0:
            if session.failed or session.skipped:
                raise ValueError("No recipes could be imported from that file")
            raise ValueError("No recipes found in that file")
        return ImportResult(
            imported=session.imported,
            skipped=session.skipped,
            failed=session.failed,
            recipe=session.last_recipe,
        )
