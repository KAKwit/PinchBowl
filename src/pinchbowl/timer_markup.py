"""Turn instruction durations into clickable ``timer:<seconds>`` Pango links."""

from __future__ import annotations

import re

from gi.repository import GLib

# Combined "1 hr 30 mins", single units, and ranges "20-25 minutes" / "20–25 mins".
_DURATION = re.compile(
    r"""
    (?P<range>
        (?P<lo>\d+(?:\.\d+)?)\s*[-–]\s*(?P<hi>\d+(?:\.\d+)?)
        \s*(?P<range_unit>hours?|hrs?|hr|h|minutes?|mins?|min|m|seconds?|secs?|sec|s)\b
    )
    |
    (?P<combined>
        (?P<h>\d+(?:\.\d+)?)\s*(?:hours?|hrs?|hr|h)
        (?:\s*(?P<hm>\d+(?:\.\d+)?)\s*(?:minutes?|mins?|min|m))?
        (?:\s*(?P<hs>\d+(?:\.\d+)?)\s*(?:seconds?|secs?|sec|s))?
    )
    |
    (?P<single>
        (?P<n>\d+(?:\.\d+)?)
        \s*(?P<unit>hours?|hrs?|hr|h|minutes?|mins?|min|m|seconds?|secs?|sec|s)\b
    )
    """,
    re.IGNORECASE | re.VERBOSE,
)


def _unit_to_seconds(value: float, unit: str) -> int:
    initial = unit.lower()[0]
    if initial == "h":
        return int(round(value * 3600))
    if initial == "m":
        return int(round(value * 60))
    return int(round(value))


def _match_seconds(match: re.Match[str]) -> int:
    if match.group("range"):
        return _unit_to_seconds(float(match.group("lo")), match.group("range_unit"))
    if match.group("combined"):
        total = _unit_to_seconds(float(match.group("h")), "h")
        if match.group("hm"):
            total += _unit_to_seconds(float(match.group("hm")), "m")
        if match.group("hs"):
            total += _unit_to_seconds(float(match.group("hs")), "s")
        return total
    return _unit_to_seconds(float(match.group("n")), match.group("unit"))


def linkify_step_markup(text: str) -> str:
    """Escape step text and wrap durations in ``<a href="timer:N">`` links."""
    raw = text or ""
    if not raw:
        return ""

    parts: list[str] = []
    last = 0
    for match in _DURATION.finditer(raw):
        seconds = _match_seconds(match)
        if seconds <= 0:
            continue
        parts.append(GLib.markup_escape_text(raw[last : match.start()]))
        label = GLib.markup_escape_text(match.group(0))
        parts.append(f'<a href="timer:{seconds}">{label}</a>')
        last = match.end()
    parts.append(GLib.markup_escape_text(raw[last:]))
    return "".join(parts)
