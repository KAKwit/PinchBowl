from __future__ import annotations

import base64
import zipfile
from pathlib import Path

from pinchbowl.exporters import (
    MarkdownExportSession,
    MealieExportSession,
    PaprikaExportSession,
    export_markdown_archive,
    export_markdown_zip_bytes,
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


def _zip_text(archive: zipfile.ZipFile, name: str) -> str:
    return archive.read(name).decode("utf-8")


def test_markdown_zip_layout_and_content(tmp_xdg: Path, store: Store, tmp_path: Path) -> None:
    recipe = _sample_recipe(store)
    path = tmp_path / "soup.zip"
    path.write_bytes(export_markdown_zip_bytes(recipe))
    with zipfile.ZipFile(path) as archive:
        names = set(archive.namelist())
        assert names == {"export-tomato-soup.md", "images/export-tomato-soup.png"}
        body = _zip_text(archive, "export-tomato-soup.md")
        assert archive.read("images/export-tomato-soup.png") == _tiny_png()
    assert 'title: "Export Tomato Soup"' in body
    assert 'source: "https://example.test/soup"' in body
    assert 'prep_time: "10min"' in body
    assert 'cook_time: "20min"' in body
    assert 'total_time: "30min"' in body
    assert 'yield: "4 bowls"' in body
    assert "favorite: true" in body
    assert '  - "Dinner"' in body
    assert '  - "Soup"' in body
    assert 'image: "images/export-tomato-soup.png"' in body
    assert "# Export Tomato Soup" in body
    assert "![Export Tomato Soup](images/export-tomato-soup.png)" in body
    assert "Weeknight bowl" in body
    assert "## Ingredients" in body
    assert "### Broth" in body
    assert "- 1 l stock" in body
    assert "### Salt" in body
    assert "- 1 tsp salt" in body
    assert "## Directions" in body
    assert "1. Simmer the stock." in body
    assert "2. Serve hot." in body
    assert "## Notes" in body
    assert "Taste first" in body
    assert "## Nutrition" in body
    assert "120 kcal" in body


def test_markdown_zip_omits_image_notes_and_empty_keys(
    tmp_xdg: Path, store: Store, tmp_path: Path
) -> None:
    recipe = store.upsert_recipe(
        title="Bare Soup",
        ingredients="water",
        instructions="Boil.",
        favorite=False,
    )
    path = tmp_path / "bare.zip"
    path.write_bytes(export_markdown_zip_bytes(recipe))
    with zipfile.ZipFile(path) as archive:
        names = set(archive.namelist())
        assert names == {"bare-soup.md"}
        body = _zip_text(archive, "bare-soup.md")
    assert "image:" not in body
    assert "![" not in body
    assert "## Notes" not in body
    assert "## Nutrition" not in body
    assert "source:" not in body
    assert "prep_time:" not in body
    assert "cook_time:" not in body
    assert "total_time:" not in body
    assert "yield:" not in body
    assert "tags:" not in body
    assert "favorite: false" in body
    assert "- water" in body
    assert "1. Boil." in body


def test_markdown_archive_unique_slugs(tmp_xdg: Path, store: Store, tmp_path: Path) -> None:
    image_path = save_image_bytes(_tiny_png(), stem="dup-soup")
    first = store.upsert_recipe(
        uid="dup-1",
        title="Tomato Soup",
        ingredients="stock",
        instructions="Simmer.",
        image_path=image_path,
    )
    second = store.upsert_recipe(
        uid="dup-2",
        title="Tomato Soup",
        ingredients="water",
        instructions="Boil.",
        image_path=image_path,
    )
    archive_path = tmp_path / "library.zip"
    assert export_markdown_archive(archive_path, [first, second]) == 2
    with zipfile.ZipFile(archive_path) as archive:
        names = set(archive.namelist())
    assert names == {
        "tomato-soup.md",
        "tomato-soup-2.md",
        "images/tomato-soup.png",
        "images/tomato-soup-2.png",
    }


def test_markdown_session_export_count(tmp_xdg: Path, store: Store, tmp_path: Path) -> None:
    first = _sample_recipe(store)
    second = store.upsert_recipe(
        title="Export Salad",
        ingredients="lettuce",
        instructions="toss",
        tags=["Lunch"],
    )
    archive = tmp_path / "all-markdown.zip"
    with MarkdownExportSession(archive, [first, second]) as session:
        assert session.export_next() is not None
        assert session.export_next() is not None
        assert session.export_next() is None
        assert session.exported == 2
    with zipfile.ZipFile(archive) as zf:
        names = set(zf.namelist())
    assert "export-tomato-soup.md" in names
    assert "export-salad.md" in names


def test_markdown_session_discard(tmp_xdg: Path, store: Store, tmp_path: Path) -> None:
    recipe = _sample_recipe(store)
    archive = tmp_path / "partial-markdown.zip"
    archive.write_bytes(b"keep-me")
    session = MarkdownExportSession(archive, [recipe])
    assert session.export_next() is not None
    session.discard()
    session.close()
    assert archive.read_bytes() == b"keep-me"
    assert not archive.with_name(archive.name + ".tmp").exists()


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
