from __future__ import annotations

from pinchbowl.ingredients import clean_ingredient_line, ingredient_line_markup


def test_clean_wprm_double_brackets() -> None:
    assert clean_ingredient_line("salt ((or more))") == "salt (or more)"
    assert clean_ingredient_line("onion (, finely sliced)") == "onion (finely sliced)"


def test_ingredient_line_markup_escapes() -> None:
    markup = ingredient_line_markup("1 cup A & B <extra>")
    assert "&amp;" in markup
    assert "&lt;extra&gt;" in markup
    assert 'weight="bold"' in markup


def test_ingredient_heading_markup() -> None:
    markup = ingredient_line_markup("# Sauce")
    assert "Sauce" in markup
    assert 'weight="bold"' in markup
