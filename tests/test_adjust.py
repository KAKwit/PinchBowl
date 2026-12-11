from __future__ import annotations

import pytest

from pinchbowl.adjust import (
    adjust_ingredient_line,
    adjust_ingredients,
    nearest_scale_factor,
    parse_servings,
    scale_label,
    scale_yield_text,
)


def test_parse_servings_and_scale_label() -> None:
    assert parse_servings("Serves 8") == 8
    assert parse_servings("4–6 people") == 4
    assert scale_label(0.5) == "½×"
    assert scale_label(1.5) == "1½×"
    assert nearest_scale_factor(1.4) == 1.5


def test_scale_simple_line() -> None:
    assert adjust_ingredient_line("2 cups flour", 2.0, "original") == "4 cups flour"
    assert adjust_ingredient_line("½ tsp salt", 2.0, "original") == "1 tsp salt"


@pytest.mark.parametrize(
    ("line", "system", "expected"),
    [
        ("300g/10oz butter", "metric", "300g butter"),
        ("300g/10oz butter", "us", "10oz butter"),
        ("2 cups flour", "original", "2 cups flour"),
    ],
)
def test_dual_metric_us_exact(line: str, system: str, expected: str) -> None:
    assert adjust_ingredient_line(line, 1.0, system) == expected


def test_heading_passthrough() -> None:
    assert adjust_ingredient_line("# Sauce", 2.0, "metric") == "# Sauce"


def test_scale_yield_and_block() -> None:
    assert scale_yield_text("8 servings", 2.0) == "16 servings"
    block = adjust_ingredients("1 cup milk\n# Topping\n2 tbsp sugar", 0.5, "original")
    assert block == "½ cups milk\n# Topping\n1 tbsp sugar"


def test_line_without_unit_unchanged() -> None:
    assert adjust_ingredient_line("salt and pepper", 2.0, "metric") == "salt and pepper"
