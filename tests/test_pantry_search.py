from __future__ import annotations

from pinchbowl.pantry_search import (
    active_tokens,
    commit_terms,
    merge_chips,
    normalize_word,
    recipe_matches_all,
    text_matches_token,
    token_variants,
)


def test_commit_terms_single() -> None:
    assert commit_terms("chicken") == ["chicken"]
    assert commit_terms("  garlic  ") == ["garlic"]
    assert commit_terms("") == []
    assert commit_terms("   ") == []


def test_commit_terms_comma_separated() -> None:
    assert commit_terms("chicken, capsicum, garlic") == [
        "chicken",
        "capsicum",
        "garlic",
    ]
    assert commit_terms("chicken, capsicum, garlic,") == [
        "chicken",
        "capsicum",
        "garlic",
    ]
    assert commit_terms("  chicken ,  , garlic  ") == ["chicken", "garlic"]
    assert commit_terms(",") == []


def test_merge_chips_dedupes_case_insensitive() -> None:
    assert merge_chips(["Chicken"], ["chicken", "Garlic", " CHICKEN "]) == [
        "Chicken",
        "Garlic",
    ]


def test_active_tokens_includes_live() -> None:
    assert active_tokens(["chicken"], " garlic ") == ["chicken", "garlic"]
    assert active_tokens(["chicken"], "  ") == ["chicken"]
    assert active_tokens([], "") == []


def test_normalize_singular_plural() -> None:
    assert normalize_word("eggs") == "egg"
    assert normalize_word("egg") == "egg"
    assert normalize_word("tomatoes") == "tomato"
    assert normalize_word("tomato") == "tomato"
    assert normalize_word("berries") == "berry"
    assert normalize_word("berry") == "berry"
    # Short words are left alone.
    assert normalize_word("as") == "as"


def test_text_matches_token_plural_forms() -> None:
    assert text_matches_token("2 large eggs", "egg")
    assert text_matches_token("1 egg", "eggs")
    assert text_matches_token("chopped tomatoes", "tomato")
    assert text_matches_token("1 tomato", "tomatoes")
    assert text_matches_token("fresh berries", "berry")
    assert text_matches_token("1 berry", "berries")
    assert not text_matches_token("chicken stock", "beef")


def test_token_variants_include_stem_and_plural() -> None:
    variants = token_variants("tomato")
    assert "tomato" in variants
    assert "tomatoes" in variants
    variants = token_variants("berries")
    assert "berry" in variants
    assert "berries" in variants


def test_recipe_matches_all_and_semantics() -> None:
    assert recipe_matches_all(
        "Stir Fry",
        "chicken\ncapsicum\ngarlic",
        ["dinner"],
        ["chicken", "capsicum"],
    )
    assert not recipe_matches_all(
        "Stir Fry",
        "chicken\ngarlic",
        ["dinner"],
        ["chicken", "capsicum"],
    )
    # Title / tags count as match fields in multi mode.
    assert recipe_matches_all(
        "Garlic Chicken",
        "oil\nsalt",
        ["quick"],
        ["chicken", "garlic"],
    )
    assert recipe_matches_all(
        "Soup",
        "water",
        ["tomato", "soup"],
        ["tomato", "soup"],
    )
    # Instructions-only would not be passed here; empty tokens fail.
    assert not recipe_matches_all("A", "b", [], [])
