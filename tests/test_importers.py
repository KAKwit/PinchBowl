from __future__ import annotations

import base64
import gzip
import io
import json
import zipfile
from pathlib import Path

import pytest

from pinchbowl.importers import ImportSession, detect_and_import_file
from pinchbowl.recipe_io import import_recipe_file
from pinchbowl.store import Store


def _tiny_png() -> bytes:
    return base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
    )


def _gzip_json(data: dict) -> bytes:
    return gzip.compress(json.dumps(data).encode("utf-8"))


def _paprika_recipe(**overrides: object) -> dict:
    payload = {
        "uid": "PAPRIKA-1",
        "name": "Paprika Soup",
        "description": "Warm bowl",
        "ingredients": "Broth:\n1 l stock\nSalt:",
        "directions": "Simmer.\nServe.",
        "notes": "Taste first",
        "nutritional_info": "120 kcal",
        "prep_time": "10 min",
        "cook_time": "20 min",
        "total_time": "30 min",
        "servings": "4",
        "source": "example.test",
        "source_url": "https://example.test/soup?utm_source=share",
        "categories": ["Dinner", "Soup"],
        "photo_data": base64.b64encode(_tiny_png()).decode("ascii"),
    }
    payload.update(overrides)
    return payload


def test_paprika_archive_maps_fields_and_image(tmp_xdg: Path, store: Store, tmp_path: Path) -> None:
    archive = tmp_path / "library.paprikarecipes"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("soup.paprikarecipe", _gzip_json(_paprika_recipe()))
    result = detect_and_import_file(archive, store)
    assert result.imported == 1
    recipe = store.list_recipes()[0]
    assert recipe.title == "Paprika Soup"
    assert recipe.uid == "paprika:PAPRIKA-1"
    assert "Broth:" in recipe.ingredients
    assert recipe.notes == "Taste first"
    assert recipe.nutrition == "120 kcal"
    assert recipe.yield_text == "4"
    assert recipe.prep_time == "10min"
    assert "utm_source" not in recipe.source_url
    assert recipe.tags == ["Dinner", "Soup"]
    assert recipe.image_path
    assert Path(recipe.image_path).is_file()


def test_paprika_single_gzip_file(tmp_xdg: Path, store: Store, tmp_path: Path) -> None:
    path = tmp_path / "cake.paprikarecipe"
    path.write_bytes(_gzip_json(_paprika_recipe(name="Paprika Cake", photo_data="")))
    recipe = import_recipe_file(path, store)
    assert recipe.title == "Paprika Cake"


def _tandoor_inner_zip() -> bytes:
    recipe = {
        "id": 42,
        "name": "Tandoor Stew",
        "description": "Hearty",
        "keywords": [{"name": "Stew"}, {"name": "Dinner"}],
        "working_time": 15,
        "waiting_time": 45,
        "servings": 6,
        "servings_text": "6 bowls",
        "source_url": "https://example.test/stew",
        "steps": [
            {
                "name": "Prep",
                "order": 0,
                "instruction": "Chop the veg.",
                "ingredients": [
                    {
                        "amount": 2,
                        "unit": {"name": "tbsp"},
                        "food": {"name": "oil"},
                        "note": "olive",
                    }
                ],
            },
            {
                "name": "Cook",
                "order": 1,
                "instruction": "Simmer until tender.",
                "ingredients": [
                    {
                        "is_header": True,
                        "food": {"name": "Sauce"},
                    },
                    {
                        "original_text": "400 g tomatoes",
                        "amount": 400,
                        "unit": {"name": "g"},
                        "food": {"name": "tomatoes"},
                    },
                ],
            },
        ],
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as inner:
        inner.writestr("42/recipe.json", json.dumps(recipe))
        inner.writestr("42/image.png", _tiny_png())
    return buf.getvalue()


def test_tandoor_nested_zip(tmp_xdg: Path, store: Store, tmp_path: Path) -> None:
    archive = tmp_path / "tandoor.zip"
    with zipfile.ZipFile(archive, "w") as outer:
        outer.writestr("42.zip", _tandoor_inner_zip())
    result = detect_and_import_file(archive, store)
    assert result.imported == 1
    recipe = store.list_recipes()[0]
    assert recipe.title == "Tandoor Stew"
    assert recipe.uid == "tandoor:42"
    assert "Prep:" in recipe.ingredients
    assert "2 tbsp oil olive" in recipe.ingredients
    assert "Sauce:" in recipe.ingredients
    assert "400 g tomatoes" in recipe.ingredients
    assert "Chop the veg." in recipe.instructions
    assert recipe.yield_text == "6 bowls"
    assert recipe.prep_time == "15min"
    assert recipe.cook_time == "45min"
    assert recipe.total_time == "1hr"
    assert set(recipe.tags) == {"Stew", "Dinner"}
    assert recipe.image_path
    assert Path(recipe.image_path).is_file()


def _mealie_recipe() -> dict:
    return {
        "id": "mealie-1",
        "slug": "mealie-pancakes",
        "groupId": "group-1",
        "name": "Mealie Pancakes",
        "description": "Fluffy",
        "recipeIngredient": [
            {"title": "Batter", "display": "200 g flour"},
            {
                "quantity": 2,
                "unit": {"name": "item"},
                "food": {"name": "eggs"},
                "note": "large",
            },
        ],
        "recipeInstructions": [
            {"title": "Mix", "text": "Whisk until smooth."},
            {"text": "Fry until golden."},
        ],
        "prepTime": "PT10M",
        "performTime": "PT15M",
        "totalTime": "PT25M",
        "recipeYield": "8",
        "orgURL": "https://example.test/pancakes?utm_campaign=x",
        "tags": [{"name": "Breakfast"}],
        "recipeCategory": [{"name": "Brunch"}],
    }


def test_mealie_json(tmp_xdg: Path, store: Store, tmp_path: Path) -> None:
    path = tmp_path / "pancakes.json"
    path.write_text(json.dumps(_mealie_recipe()), encoding="utf-8")
    recipe = import_recipe_file(path, store)
    assert recipe.title == "Mealie Pancakes"
    assert recipe.uid == "mealie:mealie-1"
    assert "Batter:" in recipe.ingredients
    assert "200 g flour" in recipe.ingredients
    assert "2 item eggs large" in recipe.ingredients
    assert "Mix: Whisk until smooth." in recipe.instructions
    assert recipe.prep_time == "10min"
    assert recipe.cook_time == "15min"
    assert recipe.total_time == "25min"
    assert recipe.yield_text == "8"
    assert "utm_campaign" not in recipe.source_url
    assert recipe.tags == ["Breakfast", "Brunch"]


def test_mealie_export_zip_with_image(tmp_xdg: Path, store: Store, tmp_path: Path) -> None:
    archive = tmp_path / "mealie.zip"
    slug = "mealie-pancakes"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr(f"recipes/{slug}/{slug}.json", json.dumps(_mealie_recipe()))
        zf.writestr(f"recipes/{slug}/images/original.webp", _tiny_png())
    result = detect_and_import_file(archive, store)
    assert result.imported == 1
    recipe = store.list_recipes()[0]
    assert recipe.title == "Mealie Pancakes"
    assert recipe.image_path
    assert Path(recipe.image_path).is_file()


def test_mealie_backup_database_json(tmp_xdg: Path, store: Store, tmp_path: Path) -> None:
    database = {
        "recipes": [
            {
                "id": "rid-9",
                "slug": "backup-dal",
                "name": "Backup Dal",
                "description": "From backup",
                "prep_time": "PT5M",
                "perform_time": "PT20M",
                "total_time": "PT25M",
                "recipe_yield": "4",
                "org_url": "https://example.test/dal",
            }
        ],
        "recipes_ingredients": [
            {
                "id": "ing-1",
                "recipe_id": "rid-9",
                "position": 0,
                "quantity": 1,
                "unit_id": "u1",
                "food_id": "f1",
                "note": "",
            }
        ],
        "recipe_instructions": [
            {
                "id": "st-1",
                "recipe_id": "rid-9",
                "position": 0,
                "text": "Cook the lentils.",
            }
        ],
        "ingredients_units": [{"id": "u1", "name": "cup"}],
        "ingredients_foods": [{"id": "f1", "name": "lentils"}],
        "tags": [{"id": "t1", "name": "Vegan"}],
        "categories": [{"id": "c1", "name": "Mains"}],
        "recipes_to_tags": [{"recipe_id": "rid-9", "tag_id": "t1"}],
        "recipes_to_categories": [{"recipe_id": "rid-9", "category_id": "c1"}],
    }
    archive = tmp_path / "mealie-backup.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("database.json", json.dumps(database))
        zf.writestr("data/recipes/rid-9/images/original.jpg", _tiny_png())
    result = detect_and_import_file(archive, store)
    assert result.imported == 1
    recipe = store.list_recipes()[0]
    assert recipe.title == "Backup Dal"
    assert recipe.uid == "mealie:rid-9"
    assert "1 cup lentils" in recipe.ingredients
    assert "Cook the lentils." in recipe.instructions
    assert recipe.prep_time == "5min"
    assert recipe.cook_time == "20min"
    assert set(recipe.tags) == {"Vegan", "Mains"}
    assert recipe.image_path
    assert Path(recipe.image_path).is_file()


def test_schema_json_still_imports(tmp_xdg: Path, store: Store, tmp_path: Path) -> None:
    path = tmp_path / "schema.json"
    path.write_text(
        json.dumps(
            {
                "@type": "Recipe",
                "name": "Schema Dish",
                "recipeIngredient": ["salt"],
                "recipeInstructions": ["Season"],
            }
        ),
        encoding="utf-8",
    )
    recipe = import_recipe_file(path, store)
    assert recipe.title == "Schema Dish"
    assert recipe.tags == []


def test_mela_json_still_imports(tmp_xdg: Path, store: Store, tmp_path: Path) -> None:
    path = tmp_path / "mela.json"
    path.write_text(
        json.dumps(
            {
                "title": "Mela Dish",
                "ingredients": "pepper",
                "instructions": "grind",
                "id": "mela-keep",
            }
        ),
        encoding="utf-8",
    )
    recipe = import_recipe_file(path, store)
    assert recipe.title == "Mela Dish"
    assert recipe.uid == "mela-keep"


def test_malformed_files_raise(tmp_xdg: Path, store: Store, tmp_path: Path) -> None:
    bad_gzip = tmp_path / "bad.paprikarecipe"
    bad_gzip.write_bytes(b"\x1f\x8bnot-gzip")
    with pytest.raises(ValueError):
        detect_and_import_file(bad_gzip, store)

    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{nope", encoding="utf-8")
    with pytest.raises(ValueError):
        detect_and_import_file(bad_json, store)

    unknown = tmp_path / "notes.txt"
    unknown.write_text("hello", encoding="utf-8")
    with pytest.raises(ValueError):
        detect_and_import_file(unknown, store)

    empty_zip = tmp_path / "empty.zip"
    with zipfile.ZipFile(empty_zip, "w") as zf:
        zf.writestr("readme.txt", "no recipes")
    with pytest.raises(ValueError):
        detect_and_import_file(empty_zip, store)


def test_batch_skips_bad_paprika_member(tmp_xdg: Path, store: Store, tmp_path: Path) -> None:
    archive = tmp_path / "mixed.paprikarecipes"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("ok.paprikarecipe", _gzip_json(_paprika_recipe(photo_data="")))
        zf.writestr("bad.paprikarecipe", b"not-a-recipe")
    with ImportSession(archive, store) as session:
        assert session.total == 2
        while session.import_next() is not None:
            pass
        assert session.imported == 1
        assert session.failed == 1
    assert store.list_recipes()[0].title == "Paprika Soup"
