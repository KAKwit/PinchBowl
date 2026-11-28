from __future__ import annotations

from pathlib import Path

import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf

from pinchbowl import images
from pinchbowl.paths import APPLICATION_ID
from pinchbowl.search_provider import SearchProvider
from pinchbowl.store import Store


def _solid_png(path: Path, width: int = 200, height: int = 150) -> None:
    pixbuf = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, width, height)
    pixbuf.fill(0x336699FF)
    pixbuf.savev(str(path), "png", [], [])


def test_initial_results_match_title_tags_ingredients(store: Store) -> None:
    pasta = store.upsert_recipe(
        title="Tomato Basil Pasta",
        ingredients="spaghetti\ntomatoes",
        instructions="boil",
        tags=["Italian", "Weeknight"],
        total_time="PT30M",
    )
    soup = store.upsert_recipe(
        title="Lentil Soup",
        ingredients="lentils\nstock",
        instructions="simmer",
        tags=["Soup"],
        source="example.test",
    )
    provider = SearchProvider(store)

    by_title = provider.initial_results(["tomato"])
    assert by_title == [str(pasta.id)]

    by_tag = provider.initial_results(["italian"])
    assert by_tag == [str(pasta.id)]

    by_ingredient = provider.initial_results(["lentils"])
    assert by_ingredient == [str(soup.id)]

    assert provider.initial_results(["  "]) == []
    assert provider.initial_results([]) == []


def test_subsearch_narrows_previous_results(store: Store) -> None:
    a = store.upsert_recipe(
        title="Chicken Curry",
        ingredients="chicken\ncurry powder",
        instructions="cook",
        tags=["Dinner"],
    )
    b = store.upsert_recipe(
        title="Chicken Salad",
        ingredients="chicken\nlettuce",
        instructions="toss",
        tags=["Lunch"],
    )
    c = store.upsert_recipe(
        title="Beef Stew",
        ingredients="beef\ncarrot",
        instructions="braise",
        tags=["Dinner"],
    )
    provider = SearchProvider(store)

    previous = provider.initial_results(["chicken"])
    assert set(previous) == {str(a.id), str(b.id)}
    assert str(c.id) not in previous

    narrowed = provider.subsearch_results(previous, ["salad"])
    assert narrowed == [str(b.id)]

    # Preserve previous order when filtering.
    ordered = [str(b.id), str(a.id), str(c.id)]
    assert provider.subsearch_results(ordered, ["chicken"]) == [
        str(b.id),
        str(a.id),
    ]


def test_result_metas_description_and_icon_fallback(
    store: Store, tmp_xdg: Path
) -> None:
    plain = store.upsert_recipe(
        title="Plain Toast",
        ingredients="bread",
        instructions="toast",
        source="kitchen.notes",
        total_time="PT5M",
    )
    tagged = store.upsert_recipe(
        title="Herb Eggs",
        ingredients="eggs\nherbs",
        instructions="fry",
        tags=["Breakfast", "Quick", "Vegetarian", "Extra"],
        total_time="PT10M",
    )
    src = tmp_xdg / "hero.png"
    _solid_png(src)
    stored = images.save_image_bytes(src.read_bytes(), stem="hero")
    pictured = store.upsert_recipe(
        title="Photo Cake",
        ingredients="flour\nsugar",
        instructions="bake",
        image_path=stored,
        total_time="PT1H",
    )
    provider = SearchProvider(store)

    metas = provider.result_metas(
        [str(plain.id), str(tagged.id), str(pictured.id), "nope", "0"]
    )
    assert len(metas) == 3

    plain_meta = metas[0]
    assert plain_meta["id"].get_string() == str(plain.id)
    assert plain_meta["name"].get_string() == "Plain Toast"
    assert "5min" in plain_meta["description"].get_string()
    assert "kitchen.notes" in plain_meta["description"].get_string()
    assert plain_meta["gicon"].get_string() == APPLICATION_ID

    tagged_meta = metas[1]
    desc = tagged_meta["description"].get_string()
    # Store keeps tags sorted; description shows at most the first three.
    assert desc.count(",") == 2
    assert "Breakfast" in desc
    assert "Extra" in desc
    assert "Quick" in desc
    assert "Vegetarian" not in desc

    pictured_meta = metas[2]
    gicon = pictured_meta["gicon"].get_string()
    assert gicon != APPLICATION_ID
    assert "file" in gicon or gicon.startswith("/")
    thumb = images.list_thumb_path(stored)
    assert thumb is not None and thumb.is_file()
