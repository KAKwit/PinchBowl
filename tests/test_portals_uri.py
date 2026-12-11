from __future__ import annotations

from pinchbowl.portals import _http_uri


def test_http_uri_allowlist() -> None:
    assert _http_uri("https://example.test/r") == "https://example.test/r"
    assert _http_uri("http://example.test/r") == "http://example.test/r"
    assert _http_uri("HTTPS://Example.TEST/R") == "HTTPS://Example.TEST/R"
    assert _http_uri("smb://evil.example/share") is None
    assert _http_uri("file:///tmp/x") is None
    assert _http_uri("javascript:alert(1)") is None
    assert _http_uri("") is None
