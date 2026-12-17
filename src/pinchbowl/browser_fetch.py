"""Open a recipe page in WebKit when a plain download is blocked."""

from __future__ import annotations

import logging
import os
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlsplit

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, GLib, Gtk

from pinchbowl.httpfetch import MAX_HTML_BYTES, response_needs_browser
from pinchbowl.schema_recipe import extract_recipe_from_html

log = logging.getLogger(__name__)

_CHECK_TIMEOUT_MS = 180_000
_POLL_MS = 1000
# A real article is much larger than a PerimeterX or Cloudflare interstitial.
_REAL_PAGE_CHARS = 20_000
_session = None


def webkit_available() -> bool:
    """True when WebKitGTK 6 can be imported."""
    try:
        _webkit()
    except (ImportError, ValueError):
        return False
    return True


def _webkit():  # type: ignore[no-untyped-def]
    gi.require_version("WebKit", "6.0")
    from gi.repository import WebKit

    return WebKit


def _session_dirs() -> tuple[str, str]:
    cache_root = os.environ.get("XDG_CACHE_HOME")
    root = Path(cache_root) if cache_root else Path.home() / ".cache"
    base = root / "pinch-bowl" / "page-check"
    data = base / "data"
    cache = base / "cache"
    data.mkdir(parents=True, exist_ok=True)
    cache.mkdir(parents=True, exist_ok=True)
    return str(data), str(cache)


def _network_session():  # type: ignore[no-untyped-def]
    """Persistent session so a completed site check is remembered."""
    global _session
    if _session is None:
        data, cache = _session_dirs()
        _session = _webkit().NetworkSession.new(data, cache)
    return _session


class PageCheckDialog(Adw.Dialog):
    """Load *url* and call *on_html* once the document is not a bot check."""

    def __init__(
        self,
        url: str,
        *,
        on_html: Callable[[str], None],
        on_error: Callable[[str], None],
        on_cancel: Callable[[], None],
        timeout_ms: int = _CHECK_TIMEOUT_MS,
    ) -> None:
        super().__init__()
        self._url = url
        self._on_html = on_html
        self._on_error = on_error
        self._on_cancel = on_cancel
        self._timeout_ms = timeout_ms
        self._finished = False
        self._js_pending = False
        self._poll_id = 0
        self._timeout_id = 0
        self._view = None

        host = urlsplit(url).hostname or url
        self.set_title("Add from the web")
        self.set_content_width(860)
        self.set_content_height(680)
        self.set_can_close(True)

        webkit = _webkit()
        settings = webkit.Settings()
        settings.set_enable_javascript(True)
        settings.set_enable_developer_extras(False)
        settings.set_javascript_can_open_windows_automatically(False)
        settings.set_javascript_can_access_clipboard(False)
        view = webkit.WebView(settings=settings, network_session=_network_session())
        view.set_vexpand(True)
        view.set_hexpand(True)
        view.connect("load-changed", self._on_load)
        view.connect("decide-policy", self._on_decide_policy)
        view.connect("permission-request", self._on_permission)
        self._view = view

        header = Adw.HeaderBar()
        header.set_title_widget(Adw.WindowTitle(title="Add from the web", subtitle=host))
        banner = Adw.Banner(
            title="If a check appears, complete it. The recipe is added when the page loads.",
            revealed=True,
            use_markup=False,
        )
        toolbar = Adw.ToolbarView()
        toolbar.add_top_bar(header)
        toolbar.add_top_bar(banner)
        toolbar.set_content(view)
        self.set_child(toolbar)
        self.connect("closed", self._on_closed)

    def present_for(self, parent: Gtk.Widget) -> None:
        """Show the dialog and start loading."""
        self.present(parent)
        if self._view is not None:
            self._view.load_uri(self._url)
        self._poll_id = GLib.timeout_add(_POLL_MS, self._poll)
        self._timeout_id = GLib.timeout_add(self._timeout_ms, self._on_timeout)
        GLib.idle_add(self._focus_view)

    def _focus_view(self) -> bool:
        if self._view is not None and not self._finished:
            self._view.grab_focus()
        return False

    def _on_load(self, _view, event) -> None:  # type: ignore[no-untyped-def]
        if event == _webkit().LoadEvent.FINISHED:
            self._read_html()

    def _on_decide_policy(self, _view, decision, decision_type) -> bool:  # type: ignore[no-untyped-def]
        webkit = _webkit()
        if decision_type != webkit.PolicyDecisionType.NAVIGATION_ACTION:
            return False
        uri = ""
        try:
            uri = decision.get_navigation_action().get_request().get_uri() or ""
        except Exception:
            log.debug("Page check could not read navigation URI", exc_info=True)
        scheme = urlsplit(uri).scheme.lower()
        if scheme in {"", "http", "https", "about", "blob", "data"}:
            decision.use()
        else:
            log.debug("Page check blocked navigation to %s", uri)
            decision.ignore()
        return True

    def _on_permission(self, _view, request) -> bool:  # type: ignore[no-untyped-def]
        request.deny()
        return True

    def _poll(self) -> bool:
        if self._finished:
            self._poll_id = 0
            return False
        self._read_html()
        if self._finished:
            self._poll_id = 0
            return False
        return True

    def _read_html(self) -> None:
        if self._finished or self._js_pending or self._view is None:
            return
        self._js_pending = True
        self._view.evaluate_javascript(
            "document.documentElement ? document.documentElement.outerHTML : ''",
            -1,
            None,
            None,
            None,
            self._on_js,
            None,
        )

    def _on_js(self, view, result, _data) -> None:  # type: ignore[no-untyped-def]
        self._js_pending = False
        if self._finished:
            return
        try:
            value = view.evaluate_javascript_finish(result)
        except Exception:
            log.debug("Page check could not read the document", exc_info=True)
            return
        if value is None:
            return
        html = value.to_string() or ""
        if not html or html == "null":
            return
        if len(html) > MAX_HTML_BYTES:
            html = html[:MAX_HTML_BYTES]
        if extract_recipe_from_html(html, page_url=self._url) is not None:
            self._succeed(html)
            return
        if response_needs_browser(html):
            return
        if len(html) >= _REAL_PAGE_CHARS:
            self._succeed(html)

    def _on_timeout(self) -> bool:
        self._timeout_id = 0
        self._fail("The site's check was not completed")
        return False

    def _succeed(self, html: str) -> None:
        if self._finished:
            return
        self._finished = True
        self._stop()
        try:
            self._on_html(html)
        finally:
            self.close()

    def _fail(self, message: str) -> None:
        if self._finished:
            return
        self._finished = True
        self._stop()
        try:
            self._on_error(message)
        finally:
            self.close()

    def _on_closed(self, _dialog: Adw.Dialog) -> None:
        self._stop()
        if not self._finished:
            self._finished = True
            self._on_cancel()

    def _stop(self) -> None:
        for attr in ("_poll_id", "_timeout_id"):
            source = getattr(self, attr)
            if source:
                GLib.source_remove(source)
                setattr(self, attr, 0)
        self._view = None
