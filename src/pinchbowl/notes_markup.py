"""Lightweight Markdown-ish notes → safe Pango markup for display."""

from __future__ import annotations

import html
import re

# Bold before italic so **…** wins over *…*.
_BOLD = re.compile(r"\*\*(.+?)\*\*")
_ITALIC = re.compile(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)")
_BULLET = re.compile(r"^[\-\*]\s+(.+)$")


def _escape(text: str) -> str:
    """Escape for Pango/XML without requiring GTK."""
    return html.escape(text or "", quote=False)


def _inline_markup(escaped: str) -> str:
    """Apply bold/italic on already-escaped text (asterisks are safe)."""

    def bold(match: re.Match[str]) -> str:
        return f"<b>{match.group(1)}</b>"

    def italic(match: re.Match[str]) -> str:
        return f"<i>{match.group(1)}</i>"

    out = _BOLD.sub(bold, escaped)
    return _ITALIC.sub(italic, out)


def notes_to_pango(text: str) -> str:
    """Convert plain notes with light Markdown to Pango markup.

    Supports paragraphs (blank-line separated), ``- `` / ``* `` bullets,
    ``**bold**``, and ``*italic*``. All user text is escaped first.
    """
    raw = (text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not raw:
        return ""

    paragraphs = re.split(r"\n\s*\n", raw)
    blocks: list[str] = []
    for para in paragraphs:
        lines = para.split("\n")
        rendered: list[str] = []
        for line in lines:
            stripped = line.strip()
            if not stripped:
                continue
            bullet = _BULLET.match(stripped)
            if bullet:
                body = _inline_markup(_escape(bullet.group(1)))
                rendered.append(f"• {body}")
            else:
                rendered.append(_inline_markup(_escape(stripped)))
        if rendered:
            blocks.append("\n".join(rendered))
    return "\n\n".join(blocks)
