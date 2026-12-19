"""Zip/gzip helpers for recipe archive import (in-memory, size-capped)."""

from __future__ import annotations

import gzip
import io
import zipfile
from pathlib import Path, PurePosixPath

from pinchbowl.images import MAX_BYTES
from pinchbowl.mela import MAX_RECIPE_BYTES

MAX_ARCHIVE_UNCOMPRESSED = 250 * 1024 * 1024
GZIP_MAGIC = b"\x1f\x8b"
_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}


def is_safe_zip_name(name: str) -> bool:
    """Reject absolute paths, Windows drives, and ``..`` segments."""
    raw = (name or "").replace("\\", "/")
    if not raw or raw.startswith("/") or raw.startswith("../"):
        return False
    if len(raw) >= 2 and raw[1] == ":":
        return False
    parts = PurePosixPath(raw).parts
    return ".." not in parts


def normalize_zip_name(name: str) -> str:
    return (name or "").replace("\\", "/")


def is_zip_dir(name: str) -> bool:
    return name.endswith("/")


def skip_zip_name(name: str) -> bool:
    lower = normalize_zip_name(name).lower()
    if is_zip_dir(name) or lower.startswith("__macosx/") or "/__macosx/" in lower:
        return True
    return not is_safe_zip_name(name)


def archive_uncompressed_size(zf: zipfile.ZipFile) -> int:
    total = 0
    for info in zf.infolist():
        if skip_zip_name(info.filename):
            continue
        total += max(0, int(info.file_size))
        if total > MAX_ARCHIVE_UNCOMPRESSED:
            raise ValueError("Archive is too large")
    return total


def open_zip(path: Path) -> zipfile.ZipFile:
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise ValueError(f"Could not read file: {exc}") from exc
    if size > MAX_ARCHIVE_UNCOMPRESSED:
        raise ValueError("Archive is too large")
    try:
        zf = zipfile.ZipFile(path)
    except zipfile.BadZipFile as exc:
        raise ValueError("Invalid zip archive") from exc
    try:
        archive_uncompressed_size(zf)
    except Exception:
        zf.close()
        raise
    return zf


def zip_namelist(zf: zipfile.ZipFile) -> list[str]:
    return [info.filename for info in zf.infolist() if not skip_zip_name(info.filename)]


def read_zip_member(
    zf: zipfile.ZipFile, name: str, *, max_bytes: int = MAX_RECIPE_BYTES
) -> bytes:
    if skip_zip_name(name):
        raise ValueError("Unsafe archive member")
    try:
        info = zf.getinfo(name)
    except KeyError as exc:
        raise ValueError("Archive member is missing") from exc
    if info.file_size > max_bytes:
        raise ValueError("Archive member is too large")
    with zf.open(name) as handle:
        raw = handle.read(max_bytes + 1)
    if len(raw) > max_bytes:
        raise ValueError("Archive member is too large")
    return raw


def maybe_gunzip(data: bytes, *, max_bytes: int = MAX_RECIPE_BYTES) -> bytes:
    if not data.startswith(GZIP_MAGIC):
        if len(data) > max_bytes:
            raise ValueError("Recipe file is too large")
        return data
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as handle:
            out = handle.read(max_bytes + 1)
    except OSError as exc:
        raise ValueError("Invalid gzip recipe file") from exc
    if len(out) > max_bytes:
        raise ValueError("Recipe file is too large")
    return out


def read_file_bytes(path: Path, *, max_bytes: int = MAX_RECIPE_BYTES) -> bytes:
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise ValueError(f"Could not read file: {exc}") from exc
    if size > max_bytes:
        raise ValueError("Recipe file is too large")
    try:
        return path.read_bytes()
    except OSError as exc:
        raise ValueError(f"Could not read file: {exc}") from exc


def is_image_name(name: str) -> bool:
    lower = normalize_zip_name(name).lower()
    return any(lower.endswith(ext) for ext in _IMAGE_EXTS)


def read_image_member(zf: zipfile.ZipFile, name: str) -> bytes:
    return read_zip_member(zf, name, max_bytes=MAX_BYTES)


def find_named_member(names: list[str], *candidates: str) -> str | None:
    lookup = {normalize_zip_name(n).lower(): n for n in names}
    for candidate in candidates:
        hit = lookup.get(normalize_zip_name(candidate).lower())
        if hit is not None:
            return hit
    return None
