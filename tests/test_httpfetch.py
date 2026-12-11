from __future__ import annotations

from urllib.error import HTTPError, URLError

from pinchbowl.httpfetch import (
    HttpsOnlyRedirectHandler,
    friendly_fetch_error,
)


def test_redirect_handler_rejects_ftp() -> None:
    handler = HttpsOnlyRedirectHandler()
    req = type("Req", (), {"full_url": "https://example.test/a"})()
    try:
        handler.redirect_request(req, None, 302, "Found", {}, "ftp://evil.example/x")
        raise AssertionError("expected HTTPError")
    except HTTPError as exc:
        assert "ftp" in str(exc.reason).lower() or "disallowed" in str(exc).lower()


def test_friendly_fetch_error_messages() -> None:
    assert "403" in friendly_fetch_error(HTTPError("", 403, "Forbidden", {}, None))
    assert "404" in friendly_fetch_error(HTTPError("", 404, "Missing", {}, None))
    assert "timed out" in friendly_fetch_error(TimeoutError()).lower()
    assert "reach" in friendly_fetch_error(URLError("nodename")).lower()
    assert friendly_fetch_error(ValueError("Page is too large")) == "Page is too large"
