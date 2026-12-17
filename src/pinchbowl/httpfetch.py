"""Shared http(s) fetch helpers with redirect and size limits."""

from __future__ import annotations

import logging
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from pinchbowl.paths import version

log = logging.getLogger(__name__)

DEFAULT_TIMEOUT = 20
MAX_HTML_BYTES = 10 * 1024 * 1024


class HttpsOnlyRedirectHandler(HTTPRedirectHandler):
    """Follow redirects only to http(s); block ftp and other schemes."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        scheme = urlsplit(newurl).scheme.lower()
        if scheme not in {"http", "https"}:
            raise HTTPError(newurl, code, f"redirect to disallowed scheme {scheme}", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_opener = build_opener(HttpsOnlyRedirectHandler)


def user_agent() -> str:
    return f"PinchBowl/{version()} (GNOME recipe app)"


# Some sites reject a download that only sends a User-Agent. Accept and
# Accept-Language match a normal document request. A 403 after that is a
# browser check (PerimeterX on The Kitchn) and needs WebKit.
HTML_ACCEPT = "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
ACCEPT_LANGUAGE = "en-US,en;q=0.9"
_BLOCK_MARKERS = (
    "access to this page has been denied",
    "perimeterx",
    "px-captcha",
    "cf-browser-verification",
    "/cdn-cgi/challenge-platform/",
    "just a moment...",
    "just a moment…",
)


def request_headers() -> dict[str, str]:
    return {
        "User-Agent": user_agent(),
        "Accept": HTML_ACCEPT,
        "Accept-Language": ACCEPT_LANGUAGE,
    }


def fetch_bytes(
    url: str,
    *,
    max_bytes: int,
    timeout: float = DEFAULT_TIMEOUT,
) -> bytes:
    """GET ``url`` (http/https only) and return at most ``max_bytes`` of body."""
    text = (url or "").strip()
    if not text.lower().startswith("http://") and not text.lower().startswith("https://"):
        raise ValueError("Only http and https URLs are supported")
    req = Request(text, headers=request_headers())
    with _opener.open(req, timeout=timeout) as resp:
        data = resp.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError("Response is too large")
    return data


def fetch_text(
    url: str,
    *,
    max_bytes: int = MAX_HTML_BYTES,
    timeout: float = DEFAULT_TIMEOUT,
) -> str:
    """GET ``url`` and decode as UTF-8 text (replacement on errors)."""
    return fetch_bytes(url, max_bytes=max_bytes, timeout=timeout).decode("utf-8", errors="replace")


def fetch_failure_needs_browser(exc: BaseException) -> bool:
    """True when a plain download was refused and a browser check may succeed."""
    return isinstance(exc, HTTPError) and exc.code == 403


def response_needs_browser(html: str) -> bool:
    """True when *html* is a bot-check page rather than the requested document."""
    sample = (html or "")[:100_000].lower()
    return any(marker in sample for marker in _BLOCK_MARKERS)


def friendly_fetch_error(exc: BaseException) -> str:
    """Short user-facing message for import/network failures."""
    if isinstance(exc, HTTPError):
        if exc.code == 403:
            return "That site blocked the download (HTTP 403)"
        if exc.code == 404:
            return "Recipe page not found (HTTP 404)"
        return f"Download failed (HTTP {exc.code})"
    if isinstance(exc, URLError):
        reason = getattr(exc, "reason", None)
        if isinstance(reason, TimeoutError) or "timed out" in str(reason).lower():
            return "Download timed out"
        return "Could not reach that address"
    if isinstance(exc, TimeoutError):
        return "Download timed out"
    if isinstance(exc, ValueError):
        return str(exc) or "Invalid URL"
    text = str(exc).strip()
    if text:
        return f"Import failed: {text}"
    return "Import failed"
