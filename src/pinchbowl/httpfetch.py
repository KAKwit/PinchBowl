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
    req = Request(text, headers={"User-Agent": user_agent()})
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
