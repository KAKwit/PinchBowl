from __future__ import annotations

from pinchbowl.timer_markup import linkify_step_markup


def test_single_units() -> None:
    assert (
        linkify_step_markup("Bake for 15 minutes.")
        == 'Bake for <a href="timer:900">15 minutes</a>.'
    )
    assert linkify_step_markup("Rest 45 secs") == 'Rest <a href="timer:45">45 secs</a>'
    assert linkify_step_markup("Wait 2 hours") == 'Wait <a href="timer:7200">2 hours</a>'


def test_combined_hours_minutes() -> None:
    assert linkify_step_markup("Cook 1 hr 30 mins") == 'Cook <a href="timer:5400">1 hr 30 mins</a>'
    assert (
        linkify_step_markup("Simmer for 1 hour 15 minutes until thick.")
        == 'Simmer for <a href="timer:4500">1 hour 15 minutes</a> until thick.'
    )


def test_ranges() -> None:
    assert (
        linkify_step_markup("Bake 20-25 minutes") == 'Bake <a href="timer:1200">20-25 minutes</a>'
    )
    assert linkify_step_markup("Bake 20–25 mins") == 'Bake <a href="timer:1200">20–25 mins</a>'


def test_xml_escaping() -> None:
    assert (
        linkify_step_markup("Mix A & B for 5 minutes <gently>")
        == 'Mix A &amp; B for <a href="timer:300">5 minutes</a> &lt;gently&gt;'
    )


def test_non_duration_numbers_unchanged() -> None:
    assert linkify_step_markup("Add 2 eggs and 3 cups flour") == ("Add 2 eggs and 3 cups flour")
    assert linkify_step_markup("Preheat to 180") == "Preheat to 180"
    assert linkify_step_markup("Step 12 of the recipe") == "Step 12 of the recipe"


def test_absurd_duration_clamped() -> None:
    # Must not raise OverflowError; clamp to 24h.
    markup = linkify_step_markup("Bake for 999999999 hours")
    assert 'href="timer:86400"' in markup


def test_heaped_and_handfuls_not_timers() -> None:
    # Combined branch used to match the leading "h" inside these words.
    assert linkify_step_markup("Add 2 heaped tablespoons") == "Add 2 heaped tablespoons"
    assert linkify_step_markup("Add 4 handfuls of spinach") == ("Add 4 handfuls of spinach")
    assert linkify_step_markup("Cook 1 hr 30 mins") == 'Cook <a href="timer:5400">1 hr 30 mins</a>'
