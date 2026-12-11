from __future__ import annotations

from pinchbowl.models import Recipe


def test_time_label_fallback_order() -> None:
    r = Recipe(id=1, uid="u", title="T", total_time="PT1H")
    assert r.time_label
    r2 = Recipe(id=1, uid="u", title="T", cook_time="30min")
    assert "30" in r2.time_label
    r3 = Recipe(id=1, uid="u", title="T", prep_time="10min")
    assert "10" in r3.time_label
    assert Recipe(id=1, uid="u", title="T").time_label == ""


def test_sort_minutes_fallback() -> None:
    assert Recipe(id=1, uid="u", title="T", total_time="PT1H").sort_minutes == 60
    assert Recipe(id=1, uid="u", title="T", cook_time="30min").sort_minutes == 30
    assert Recipe(id=1, uid="u", title="T", prep_time="10min").sort_minutes == 10
    assert Recipe(id=1, uid="u", title="T", cook_time="nope").sort_minutes is None
