from __future__ import annotations

from pinchbowl.notes_markup import notes_to_pango


def test_empty() -> None:
    assert notes_to_pango("") == ""
    assert notes_to_pango("   \n  ") == ""


def test_paragraphs() -> None:
    assert notes_to_pango("One\n\nTwo") == "One\n\nTwo"


def test_bullets() -> None:
    out = notes_to_pango("- flour\n* sugar")
    assert out == "• flour\n• sugar"


def test_bold_and_italic() -> None:
    assert notes_to_pango("Use **more** salt") == "Use <b>more</b> salt"
    assert notes_to_pango("A *little* heat") == "A <i>little</i> heat"
    assert (
        notes_to_pango("**bold** and *italic*")
        == "<b>bold</b> and <i>italic</i>"
    )


def test_escapes_markup() -> None:
    assert notes_to_pango("a <b>tag</b> & x") == "a &lt;b&gt;tag&lt;/b&gt; &amp; x"
    assert notes_to_pango("**a <i>b</i>**") == "<b>a &lt;i&gt;b&lt;/i&gt;</b>"


def test_bullet_with_bold() -> None:
    assert notes_to_pango("- **important** tip") == "• <b>important</b> tip"
