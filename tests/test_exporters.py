from __future__ import annotations

import base64
from pathlib import Path

from pinchbowl.exporters import (
    MealieExportSession,
    PaprikaExportSession,
    export_mealie_json_bytes,
    export_mealie_zip_bytes,
    export_paprika_archive,
    export_paprika_bytes,
    export_tandoor_archive,
    export_tandoor_bytes,
)
from pinchbowl.images import save_image_bytes
from pinchbowl.importers import detect_and_import_file
from pinchbowl.recipe_io import import_recipe_file
from pinchbowl.store import Store


def _tiny_png() -> bytes:
    return base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
    )


def _sample_recipe(store: Store):
    image_path = save_image_bytes(_tiny_png(), stem="export-sample")
    return store.upsert_recipe(
        uid="sample-export-1",
        title="Export Tomato Soup",
        description="Weeknight bowl",
        ingredients="Broth:\n1 l stock\nSalt:\n1 tsp salt",
        instructions="Simmer the stock.\nServe hot.",
        notes="Taste first",
        nutrition="120 kcal",
        yield_text="4 bowls",
        prep_time="10min",
        cook_time="20min",
        total_time="30min",
        source="example.test",
        source_url="https://example.test/soup",
        image_path=image_path,
        tags=["Dinner", "Soup"],
        favorite=True,
    )


def _assert_roundtrip(recipe, *, expect_image: bool = True) -> None:
    assert recipe.title == "Export Tomato Soup"
    assert "Broth:" in recipe.ingredients
    assert "1 l stock" in recipe.ingredients
    assert "Salt:" in recipe.ingredients
    assert "1 tsp salt" in recipe.ingredients
    assert "Simmer the stock." in recipe.instructions
    assert "Serve hot." in recipe.instructions
    assert set(recipe.tags) == {"Dinner", "Soup"}
    if expect_image:
        assert recipe.image_path
        assert Path(recipe.image_path).read_bytes() == _tiny_png()


def test_paprika_single_roundtrip(tmp_xdg: Path, store: Store, tmp_path: Path) -> None:
    recipe = _sample_recipe(store)
    path = tmp_path / "soup.paprikarecipe"
    path.write_bytes(export_paprika_bytes(recipe))
    store.clear_library()
    imported = import_recipe_file(path, store)
    _assert_roundtrip(imported)


def test_paprika_archive_roundtrip(tmp_xdg: Path, store: Store, tmp_path: Path) -> None:
    recipe = _sample_recipe(store)
    archive = tmp_path / "library.paprikarecipes"
    assert export_paprika_archive(archive, [recipe]) == 1
    store.clear_library()
    result = detect_and_import_file(archive, store)
    assert result.imported == 1
    _assert_roundtrip(store.list_recipes()[0])


def test_tandoor_roundtrip(tmp_xdg: Path, store: Store, tmp_path: Path) -> None:
    recipe = _sample_recipe(store)
    path = tmp_path / "soup.zip"
    path.write_bytes(export_tandoor_bytes(recipe))
    store.clear_library()
    result = detect_and_import_file(path, store)
    assert result.imported == 1
    _assert_roundtrip(store.list_recipes()[0])


def test_mealie_json_roundtrip(tmp_xdg: Path, store: Store, tmp_path: Path) -> None:
    recipe = _sample_recipe(store)
    path = tmp_path / "soup.json"
    path.write_bytes(export_mealie_json_bytes(recipe))
    store.clear_library()
    imported = import_recipe_file(path, store)
    _assert_roundtrip(imported, expect_image=False)


def test_mealie_zip_roundtrip(tmp_xdg: Path, store: Store, tmp_path: Path) -> None:
    recipe = _sample_recipe(store)
    path = tmp_path / "soup.zip"
    path.write_bytes(export_mealie_zip_bytes(recipe))
    store.clear_library()
    result = detect_and_import_file(path, store)
    assert result.imported == 1
    _assert_roundtrip(store.list_recipes()[0])


def test_library_sessions_export_counts(tmp_xdg: Path, store: Store, tmp_path: Path) -> None:
    first = _sample_recipe(store)
    second = store.upsert_recipe(
        title="Export Salad",
        ingredients="lettuce",
        instructions="toss",
        tags=["Lunch"],
    )
    recipes = [first, second]

    paprika = tmp_path / "all.paprikarecipes"
    with PaprikaExportSession(paprika, recipes) as session:
        assert session.export_next() is not None
        assert session.export_next() is not None
        assert session.export_next() is None
        assert session.exported == 2

    tandoor = tmp_path / "all-tandoor.zip"
    assert export_tandoor_archive(tandoor, recipes) == 2

    mealie = tmp_path / "all-mealie.zip"
    with MealieExportSession(mealie, recipes) as session:
        while session.export_next() is not None:
            pass
        assert session.exported == 2

    store.clear_library()
    assert detect_and_import_file(paprika, store).imported == 2
    store.clear_library()
    assert detect_and_import_file(tandoor, store).imported == 2
    store.clear_library()
    assert detect_and_import_file(mealie, store).imported == 2


def test_export_session_discard(tmp_xdg: Path, store: Store, tmp_path: Path) -> None:
    recipe = _sample_recipe(store)
    archive = tmp_path / "partial.paprikarecipes"
    archive.write_bytes(b"keep-me")
    session = PaprikaExportSession(archive, [recipe])
    assert session.export_next() is not None
    session.discard()
    session.close()
    assert archive.read_bytes() == b"keep-me"
    assert not archive.with_name(archive.name + ".tmp").exists()
