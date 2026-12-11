from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from pinchbowl.store import Store


@pytest.fixture
def tmp_xdg(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point XDG data/config at a temp tree so Store/images never touch ~/.local."""
    data = tmp_path / "xdg-data"
    config = tmp_path / "xdg-config"
    data.mkdir()
    config.mkdir()
    monkeypatch.setenv("XDG_DATA_HOME", str(data))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(config))
    monkeypatch.delenv("PINCHBOWL_DATA_DIR", raising=False)
    monkeypatch.delenv("PINCHBOWL_VERSION", raising=False)
    return tmp_path


@pytest.fixture
def store(tmp_xdg: Path) -> Iterator[Store]:
    """Empty Store on a temp DB; closed after the test."""
    from pinchbowl.paths import recipes_db_path

    db = Store(recipes_db_path())
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(autouse=True)
def _clear_image_caches() -> Iterator[None]:
    """Reset list-thumb caches so image tests do not leak state."""
    yield
    try:
        from pinchbowl import images

        images._texture_cache.clear()
        images._thumb_queue.clear()
        images._thumb_idle_scheduled = False
    except Exception:
        pass
