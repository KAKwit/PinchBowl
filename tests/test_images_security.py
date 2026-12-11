from __future__ import annotations

import base64
from pathlib import Path

from pinchbowl.images import (
    MAX_BYTES,
    absolute_image_url,
    apply_mapped_image,
    download_image,
    save_data_uri_image,
    sniff_image,
)


def _tiny_png() -> bytes:
    return base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8"
        "z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
    )


def test_sniff_image() -> None:
    assert sniff_image(_tiny_png()) == "png"
    assert sniff_image(b"not-an-image") is None
    assert sniff_image(b"\xff\xd8\xff" + b"\x00" * 9) == "jpg"


def test_absolute_image_url() -> None:
    assert (
        absolute_image_url("//cdn.example/a.jpg", "https://site.test/r")
        == "https://cdn.example/a.jpg"
    )
    assert (
        absolute_image_url("/img.jpg", "https://site.test/recipes/x") == "https://site.test/img.jpg"
    )
    assert absolute_image_url("https://a.test/x.png") == "https://a.test/x.png"


def test_download_image_rejects_non_http(tmp_xdg: Path) -> None:
    assert download_image("ftp://evil.example/x.jpg") == ""
    assert download_image("file:///etc/passwd") == ""


def test_save_data_uri_image(tmp_xdg: Path) -> None:
    png = _tiny_png()
    uri = "data:image/png;base64," + base64.b64encode(png).decode("ascii")
    path = save_data_uri_image(uri, stem="data")
    assert path
    assert Path(path).is_file()
    assert save_data_uri_image("data:text/plain;base64,YQ==") == ""
    assert save_data_uri_image("not-a-data-uri") == ""


def test_apply_mapped_image_skips_remote_when_disabled(tmp_xdg: Path) -> None:
    mapped = {
        "title": "X",
        "_image_url": "https://example.test/photo.jpg",
        "_page_url": "https://example.test/r",
    }
    out = apply_mapped_image(mapped, fetch_remote=False)
    assert "_image_url" not in out
    assert out["image_path"] == ""


def test_apply_mapped_image_allows_data_uri_without_remote(tmp_xdg: Path) -> None:
    png = _tiny_png()
    uri = "data:image/png;base64," + base64.b64encode(png).decode("ascii")
    out = apply_mapped_image(
        {"title": "X", "_image_url": uri},
        fetch_remote=False,
    )
    assert out["image_path"]
    assert Path(out["image_path"]).is_file()


def test_oversized_bytes_rejected(tmp_xdg: Path) -> None:
    from pinchbowl.images import save_image_bytes

    huge = b"\x89PNG\r\n\x1a\n" + b"\x00" * (MAX_BYTES + 8)
    assert save_image_bytes(huge) == ""
