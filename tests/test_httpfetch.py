from __future__ import annotations

from urllib.error import HTTPError, URLError

from pinchbowl.httpfetch import (
    HttpsOnlyRedirectHandler,
    fetch_failure_needs_browser,
    fetch_text,
    friendly_fetch_error,
    request_headers,
    response_needs_browser,
)


def test_redirect_handler_rejects_ftp() -> None:
    handler = HttpsOnlyRedirectHandler()
    req = type("Req", (), {"full_url": "https://example.test/a"})()
    try:
        handler.redirect_request(req, None, 302, "Found", {}, "ftp://evil.example/x")
        raise AssertionError("expected HTTPError")
    except HTTPError as exc:
        assert "ftp" in str(exc.reason).lower() or "disallowed" in str(exc).lower()


def test_request_headers_look_like_a_document_download() -> None:
    headers = {key.lower(): value for key, value in request_headers().items()}
    assert headers["user-agent"].startswith("PinchBowl/")
    assert "text/html" in headers["accept"]
    assert headers["accept-language"].startswith("en")


def test_fetch_text_sends_document_headers(monkeypatch) -> None:
    captured: dict[str, str] = {}

    class _Body:
        def read(self, _n: int) -> bytes:
            return b"<html>ok</html>"

        def __enter__(self) -> _Body:
            return self

        def __exit__(self, *_args: object) -> bool:
            return False

    def _open(req, timeout=None):  # type: ignore[no-untyped-def]
        captured.update({key.lower(): value for key, value in req.header_items()})
        captured["timeout"] = str(timeout)
        return _Body()

    monkeypatch.setattr("pinchbowl.httpfetch._opener.open", _open)
    assert fetch_text("https://example.test/recipe") == "<html>ok</html>"
    assert captured["user-agent"].startswith("PinchBowl/")
    assert "text/html" in captured["accept"]
    assert captured["accept-language"].startswith("en")


def test_browser_check_detection() -> None:
    denied = HTTPError("", 403, "Forbidden", {}, None)
    missing = HTTPError("", 404, "Missing", {}, None)
    assert fetch_failure_needs_browser(denied)
    assert not fetch_failure_needs_browser(missing)
    assert not fetch_failure_needs_browser(TimeoutError())
    assert response_needs_browser(
        "<html><title>Access to this page has been denied.</title> PerimeterX</html>"
    )
    assert not response_needs_browser(
        '<html><script type="application/ld+json">{"@type":"Recipe","name":"Soup"}</script></html>'
    )


def test_friendly_fetch_error_messages() -> None:
    assert "403" in friendly_fetch_error(HTTPError("", 403, "Forbidden", {}, None))
    assert "404" in friendly_fetch_error(HTTPError("", 404, "Missing", {}, None))
    assert "timed out" in friendly_fetch_error(TimeoutError()).lower()
    assert "reach" in friendly_fetch_error(URLError("nodename")).lower()
    assert friendly_fetch_error(ValueError("Page is too large")) == "Page is too large"
