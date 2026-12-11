from __future__ import annotations

from pathlib import Path

from pinchbowl.settings import DEFAULTS, Settings


def test_default_sort_is_title_ascending(tmp_xdg: Path) -> None:
    assert DEFAULTS["list_sort"] == "title"
    assert DEFAULTS["list_sort_ascending"] is True
    settings = Settings()
    assert settings.list_sort == "title"
    assert settings.list_sort_ascending is True


def test_reset_to_defaults_restores_title_ascending(tmp_xdg: Path) -> None:
    settings = Settings()
    settings.update(list_sort="created", list_sort_ascending=False, notify=False)
    settings.reset_to_defaults()
    assert settings.list_sort == "title"
    assert settings.list_sort_ascending is True


def test_welcome_seen_defaults_false(tmp_xdg: Path) -> None:
    settings = Settings()
    assert settings.welcome_seen is False


def test_welcome_seen_round_trip(tmp_xdg: Path) -> None:
    settings = Settings()
    settings.update(welcome_seen=True, notify=False)
    reloaded = Settings()
    assert reloaded.welcome_seen is True


def test_reset_to_defaults_preserves_welcome_seen(tmp_xdg: Path) -> None:
    settings = Settings()
    settings.update(welcome_seen=True, notify=False)
    settings.update(font_size=18, notify=False)
    settings.reset_to_defaults()
    assert settings.welcome_seen is True
    assert settings.font_size == 15


def test_load_ignores_non_object_json(tmp_xdg: Path) -> None:
    from pinchbowl.paths import settings_path

    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("[]\n", encoding="utf-8")
    settings = Settings()
    assert settings.font_size == DEFAULTS["font_size"]


def test_load_ignores_non_finite_numbers(tmp_xdg: Path) -> None:
    from pinchbowl.paths import settings_path

    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    # 1e400 becomes +inf in json.loads; int(+inf) would OverflowError without guards.
    path.write_text(
        '{"font_size": 1e400, "window_width": 1e400, "mela_watch_size": 1e400}\n',
        encoding="utf-8",
    )
    settings = Settings()
    assert settings.font_size == DEFAULTS["font_size"]
    assert settings.window_width == 1480
    assert settings.mela_watch_size == 0


def test_save_is_atomic(tmp_xdg: Path) -> None:
    settings = Settings()
    settings.update(font_size=18, notify=False)
    from pinchbowl.paths import settings_path

    path = settings_path()
    assert path.is_file()
    assert not path.with_name(path.name + ".tmp").exists()
    reloaded = Settings()
    assert reloaded.font_size == 18
