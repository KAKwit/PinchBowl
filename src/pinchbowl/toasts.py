"""Adw toast helpers that treat titles as plain text."""

from __future__ import annotations

from gi.repository import Adw


def plain_toast(title: str) -> Adw.Toast:
    """Build a toast that does not interpret ``title`` as Pango markup."""
    toast = Adw.Toast(title=title)
    toast.set_use_markup(False)
    return toast
