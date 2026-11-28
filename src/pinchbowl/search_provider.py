"""GNOME Shell SearchProvider2 D-Bus service for Pinch Bowl recipes."""

from __future__ import annotations

from collections.abc import Callable

import gi

gi.require_version("Gio", "2.0")
gi.require_version("GLib", "2.0")

from gi.repository import Gio, GLib

from pinchbowl.images import ensure_list_thumb
from pinchbowl.models import Recipe
from pinchbowl.paths import APPLICATION_ID
from pinchbowl.store import Store

BUS_NAME = "dev.kakwit.PinchBowl.SearchProvider"
OBJECT_PATH = "/dev/kakwit/PinchBowl/SearchProvider"
INTERFACE_NAME = "org.gnome.Shell.SearchProvider2"

INTERFACE_XML = """
<node>
  <interface name="org.gnome.Shell.SearchProvider2">
    <method name="GetInitialResultSet">
      <arg type="as" name="terms" direction="in"/>
      <arg type="as" name="results" direction="out"/>
    </method>
    <method name="GetSubsearchResultSet">
      <arg type="as" name="previous_results" direction="in"/>
      <arg type="as" name="terms" direction="in"/>
      <arg type="as" name="results" direction="out"/>
    </method>
    <method name="GetResultMetas">
      <arg type="as" name="identifiers" direction="in"/>
      <arg type="aa{sv}" name="metas" direction="out"/>
    </method>
    <method name="ActivateResult">
      <arg type="s" name="identifier" direction="in"/>
      <arg type="as" name="terms" direction="in"/>
      <arg type="u" name="timestamp" direction="in"/>
    </method>
    <method name="LaunchSearch">
      <arg type="as" name="terms" direction="in"/>
      <arg type="u" name="timestamp" direction="in"/>
    </method>
  </interface>
</node>
"""


def _query_from_terms(terms: list[str]) -> str:
    return " ".join(t.strip() for t in terms if t and t.strip()).strip()


def _recipe_description(recipe: Recipe) -> str:
    parts: list[str] = []
    if recipe.time_label:
        parts.append(recipe.time_label)
    if recipe.tags:
        parts.append(", ".join(recipe.tags[:3]))
    elif recipe.source.strip():
        parts.append(recipe.source.strip())
    return " · ".join(parts)


def _recipe_gicon(recipe: Recipe) -> str:
    if recipe.image_path.strip():
        thumb = ensure_list_thumb(recipe.image_path)
        if thumb:
            icon = Gio.FileIcon.new(Gio.File.new_for_path(thumb))
            text = icon.to_string()
            if text:
                return text
    return APPLICATION_ID


def _parse_recipe_id(identifier: str) -> int | None:
    try:
        value = int(identifier)
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None


class SearchProvider:
    """Implements org.gnome.Shell.SearchProvider2 against the recipe Store."""

    def __init__(
        self,
        store: Store,
        *,
        on_activate_result: Callable[[str], None] | None = None,
        on_launch_search: Callable[[list[str]], None] | None = None,
        application: Gio.Application | None = None,
    ) -> None:
        self.store = store
        self.on_activate_result = on_activate_result
        self.on_launch_search = on_launch_search
        self.application = application
        self._owner_id = 0
        self._registration_id = 0
        self._connection: Gio.DBusConnection | None = None

    def initial_results(self, terms: list[str]) -> list[str]:
        query = _query_from_terms(terms)
        if not query:
            return []
        recipes = self.store.list_recipes(filter_key="all", query=query)
        return [str(r.id) for r in recipes]

    def subsearch_results(
        self, previous_results: list[str], terms: list[str]
    ) -> list[str]:
        if not previous_results:
            return []
        hits = set(self.initial_results(terms))
        return [rid for rid in previous_results if rid in hits]

    def result_metas(self, identifiers: list[str]) -> list[dict[str, GLib.Variant]]:
        metas: list[dict[str, GLib.Variant]] = []
        for identifier in identifiers:
            recipe_id = _parse_recipe_id(identifier)
            if recipe_id is None:
                continue
            recipe = self.store.get(recipe_id)
            if recipe is None:
                continue
            metas.append(
                {
                    "id": GLib.Variant("s", str(recipe.id)),
                    "name": GLib.Variant("s", recipe.title),
                    "description": GLib.Variant("s", _recipe_description(recipe)),
                    "gicon": GLib.Variant("s", _recipe_gicon(recipe)),
                }
            )
        return metas

    def register(self) -> None:
        """Own the SearchProvider bus name and export the D-Bus object."""
        if self._owner_id:
            return
        self._owner_id = Gio.bus_own_name(
            Gio.BusType.SESSION,
            BUS_NAME,
            Gio.BusNameOwnerFlags.NONE,
            self._on_bus_acquired,
            None,
            None,
        )

    def unregister(self) -> None:
        if self._registration_id and self._connection is not None:
            try:
                self._connection.unregister_object(self._registration_id)
            except Exception:
                pass
            self._registration_id = 0
            self._connection = None
        if self._owner_id:
            Gio.bus_unown_name(self._owner_id)
            self._owner_id = 0

    def _on_bus_acquired(
        self, connection: Gio.DBusConnection, _name: str
    ) -> None:
        node = Gio.DBusNodeInfo.new_for_xml(INTERFACE_XML)
        interface = node.lookup_interface(INTERFACE_NAME)
        if interface is None:
            return
        self._connection = connection
        self._registration_id = connection.register_object(
            OBJECT_PATH,
            interface,
            self._on_method_call,
            None,
            None,
        )

    def _hold(self) -> None:
        if self.application is not None:
            self.application.hold()

    def _release(self) -> None:
        if self.application is not None:
            self.application.release()

    def _on_method_call(
        self,
        _connection: Gio.DBusConnection,
        _sender: str,
        _object_path: str,
        _interface_name: str,
        method_name: str,
        parameters: GLib.Variant,
        invocation: Gio.DBusMethodInvocation,
    ) -> None:
        self._hold()
        try:
            if method_name == "GetInitialResultSet":
                (terms,) = parameters.unpack()
                results = self.initial_results(list(terms))
                invocation.return_value(GLib.Variant("(as)", (results,)))
            elif method_name == "GetSubsearchResultSet":
                previous, terms = parameters.unpack()
                results = self.subsearch_results(list(previous), list(terms))
                invocation.return_value(GLib.Variant("(as)", (results,)))
            elif method_name == "GetResultMetas":
                (identifiers,) = parameters.unpack()
                metas = self.result_metas(list(identifiers))
                # Build aa{sv} manually so nested Variants stay typed.
                builder = GLib.VariantBuilder.new(GLib.VariantType.new("aa{sv}"))
                for meta in metas:
                    entry = GLib.VariantBuilder.new(GLib.VariantType.new("a{sv}"))
                    for key, value in meta.items():
                        entry.add_value(
                            GLib.Variant("{sv}", (key, value))
                        )
                    builder.add_value(entry.end())
                invocation.return_value(
                    GLib.Variant.new_tuple(builder.end())
                )
            elif method_name == "ActivateResult":
                identifier, _terms, _timestamp = parameters.unpack()
                if self.on_activate_result is not None:
                    self.on_activate_result(str(identifier))
                invocation.return_value(None)
            elif method_name == "LaunchSearch":
                terms, _timestamp = parameters.unpack()
                if self.on_launch_search is not None:
                    self.on_launch_search(list(terms))
                invocation.return_value(None)
            else:
                invocation.return_error_literal(
                    Gio.dbus_error_quark(),
                    Gio.DBusError.UNKNOWN_METHOD,
                    f"Unknown method: {method_name}",
                )
        except Exception as exc:
            invocation.return_error_literal(
                Gio.dbus_error_quark(),
                Gio.DBusError.FAILED,
                str(exc),
            )
        finally:
            self._release()
