from __future__ import annotations

from pinchbowl.urls import http_uri


def test_http_uri_allowlist() -> None:
    assert http_uri("https://example.test/r") == "https://example.test/r"
    assert http_uri("http://example.test/r") == "http://example.test/r"
    assert http_uri("HTTPS://Example.TEST/R") == "HTTPS://Example.TEST/R"
    assert http_uri("smb://evil.example/share") is None
    assert http_uri("file:///tmp/x") is None
    assert http_uri("javascript:alert(1)") is None
    assert http_uri("") is None
