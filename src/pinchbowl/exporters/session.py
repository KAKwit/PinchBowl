"""Chunked zip export with cancel-safe temp files."""

from __future__ import annotations

import os
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from pinchbowl.models import Recipe

WriteOne = Callable[[zipfile.ZipFile, Recipe, int, dict[str, Any]], None]


class ArchiveExportSession:
    """Write recipes to a zip one at a time for progress UI.

    Writes to a sibling ``.tmp`` file and only replaces ``path`` on success.
    """

    def __init__(self, path: Path, recipes: list[Recipe], write_one: WriteOne) -> None:
        self.path = path
        self._tmp_path = path.with_name(path.name + ".tmp")
        self._recipes = list(recipes)
        self._write_one = write_one
        self._index = 0
        self._exported = 0
        self._state: dict[str, Any] = {"used": set()}
        self._discard = False
        self._closed = False
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self._tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        self._zf = zipfile.ZipFile(self._tmp_path, "w", compression=zipfile.ZIP_DEFLATED)

    @property
    def total(self) -> int:
        return len(self._recipes)

    @property
    def exported(self) -> int:
        return self._exported

    def export_next(self) -> tuple[int, str] | None:
        if self._index >= len(self._recipes):
            return None
        recipe = self._recipes[self._index]
        self._index += 1
        self._write_one(self._zf, recipe, self._index, self._state)
        self._exported += 1
        return self._index, recipe.title

    def discard(self) -> None:
        self._discard = True

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self._zf.close()
        finally:
            if self._discard:
                try:
                    self._tmp_path.unlink(missing_ok=True)
                except OSError:
                    pass
            else:
                try:
                    os.replace(self._tmp_path, self.path)
                except OSError:
                    try:
                        self._tmp_path.unlink(missing_ok=True)
                    except OSError:
                        pass

    def __enter__(self) -> ArchiveExportSession:
        return self

    def __exit__(self, exc_type: object, *_exc: object) -> None:
        if exc_type is not None:
            self.discard()
        self.close()


def export_archive(path: Path, recipes: list[Recipe], write_one: WriteOne) -> int:
    with ArchiveExportSession(path, recipes, write_one) as session:
        while session.export_next() is not None:
            pass
        return session.exported
