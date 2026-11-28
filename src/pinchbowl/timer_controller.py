"""App-wide kitchen timers: shared manager, header chrome, finish alerts."""

from __future__ import annotations

from collections.abc import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gio, Gtk, Pango

from pinchbowl.timers import (
    PRESET_MINUTES,
    CookTimer,
    TimerManager,
    format_remaining,
    label_for_seconds,
    start_timer_alarm,
    stop_timer_alarm,
)


class _TimerButtonState:
    """Per-MenuButton popover state sharing one TimerManager."""

    def __init__(self, button: Gtk.MenuButton, popover: Gtk.Popover, box: Gtk.Box) -> None:
        self.button = button
        self.popover = popover
        self.box = box
        self.show_add_panel = True
        self.remaining_labels: dict[str, Gtk.Label] = {}


class TimerController:
    """Owns session timers and builds header MenuButtons bound to them."""

    def __init__(
        self,
        window: Gtk.Window,
        *,
        recipe_title: Callable[[], str] | None = None,
        on_toast: Callable[[str], None] | None = None,
    ) -> None:
        self._window = window
        self._recipe_title = recipe_title or (lambda: "Recipe")
        self._on_toast = on_toast
        self._manager = TimerManager()
        self._manager.on_changed = self._on_changed
        self._manager.on_tick = self._on_tick
        self._manager.on_finished = self._on_finished
        self._buttons: list[_TimerButtonState] = []

    @property
    def count(self) -> int:
        return self._manager.count

    def start_seconds(self, seconds: int) -> None:
        for state in self._buttons:
            state.show_add_panel = False
        self._manager.add(seconds)

    def clear(self) -> None:
        stop_timer_alarm()
        self._manager.clear()

    def handle_activate_link(self, uri: str) -> bool:
        """Start a timer from a ``timer:<seconds>`` Pango link. Return True if handled."""
        if not uri.startswith("timer:"):
            return False
        raw = uri[len("timer:") :]
        try:
            seconds = int(raw)
        except ValueError:
            return False
        if seconds <= 0:
            return False
        self.start_seconds(seconds)
        if self._on_toast is not None:
            self._on_toast(f"Timer started — {label_for_seconds(seconds)}")
        return True

    def make_button(self) -> Gtk.MenuButton:
        button = Gtk.MenuButton()
        button.add_css_class("flat")
        button.add_css_class("circular")
        button.set_valign(Gtk.Align.CENTER)
        icon = Gtk.Image.new_from_icon_name("alarm-symbolic")
        icon.set_pixel_size(16)
        button.set_child(icon)
        button.set_tooltip_text("Timers")
        button.set_direction(Gtk.ArrowType.DOWN)

        popover = Gtk.Popover()
        popover.add_css_class("pb-timer-popover")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_margin_top(10)
        box.set_margin_bottom(10)
        box.set_margin_start(12)
        box.set_margin_end(12)
        popover.set_child(box)
        button.set_popover(popover)

        state = _TimerButtonState(button, popover, box)
        self._buttons.append(state)
        button.connect(
            "notify::active",
            lambda btn, *_: self._on_button_active(state, btn),
        )
        self._rebuild_popover(state)
        return button

    def _on_button_active(self, state: _TimerButtonState, button: Gtk.MenuButton) -> None:
        if button.get_active():
            state.show_add_panel = self._manager.count == 0
            self._rebuild_popover(state)

    def _on_changed(self) -> None:
        for state in self._buttons:
            self._rebuild_popover(state)

    def _on_tick(self) -> None:
        for state in self._buttons:
            for timer in self._manager.timers:
                label = state.remaining_labels.get(timer.id)
                if label is not None:
                    label.set_text(format_remaining(timer.remaining_seconds))
            self._sync_button(state)

    def _clear_popover(self, state: _TimerButtonState) -> None:
        while (child := state.box.get_first_child()) is not None:
            state.box.remove(child)
        state.remaining_labels.clear()

    def _rebuild_popover(self, state: _TimerButtonState) -> None:
        self._clear_popover(state)
        box = state.box
        active = self._manager.timers

        if active and not state.show_add_panel:
            heading = Gtk.Label(label="Timers", xalign=0)
            heading.add_css_class("heading")
            box.append(heading)
            for timer in active:
                box.append(self._make_timer_row(state, timer))
            add_label = Gtk.Label(label="Add timer")
            add_label.set_halign(Gtk.Align.CENTER)
            add_label.set_hexpand(True)
            add_btn = Gtk.Button()
            add_btn.set_child(add_label)
            add_btn.add_css_class("flat")
            add_btn.set_hexpand(True)
            add_btn.set_halign(Gtk.Align.FILL)
            add_btn.connect(
                "clicked",
                lambda *_: self._show_add_panel(state),
            )
            box.append(add_btn)
            self._sync_button(state)
            return

        if active:
            heading = Gtk.Label(label="Timers", xalign=0)
            heading.add_css_class("heading")
            box.append(heading)
            for timer in active:
                box.append(self._make_timer_row(state, timer))
            sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
            sep.set_margin_top(4)
            sep.set_margin_bottom(4)
            box.append(sep)

        add_heading = Gtk.Label(label="Add timer", xalign=0)
        add_heading.add_css_class("heading")
        box.append(add_heading)

        presets = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        for minutes in PRESET_MINUTES:
            btn = Gtk.Button(label=f"{minutes} min")
            btn.add_css_class("pill")
            btn.connect(
                "clicked",
                lambda _b, m=minutes: self._start_minutes(m),
            )
            presets.append(btn)
        box.append(presets)

        custom = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        custom.set_margin_top(4)
        adj = Gtk.Adjustment(
            value=3, lower=1, upper=180, step_increment=1, page_increment=5
        )
        spin = Gtk.SpinButton(adjustment=adj, climb_rate=1, digits=0)
        spin.set_valign(Gtk.Align.CENTER)
        spin.set_width_chars(4)
        start = Gtk.Button(label="Start")
        start.add_css_class("suggested-action")
        start.add_css_class("pill")
        start.connect(
            "clicked",
            lambda *_: self._start_minutes(int(spin.get_value())),
        )
        custom.append(spin)
        mins_label = Gtk.Label(label="min")
        mins_label.add_css_class("dim-label")
        custom.append(mins_label)
        custom.append(start)
        box.append(custom)

        if active:
            back = Gtk.Button(label="Back to timers")
            back.add_css_class("flat")
            back.set_halign(Gtk.Align.START)
            back.set_margin_top(4)
            back.connect(
                "clicked",
                lambda *_: self._hide_add_panel(state),
            )
            box.append(back)

        self._sync_button(state)

    def _make_timer_row(self, state: _TimerButtonState, timer: CookTimer) -> Gtk.Box:
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        row.set_hexpand(True)

        name = Gtk.Label(label=timer.label, xalign=0)
        name.set_hexpand(True)
        name.set_ellipsize(Pango.EllipsizeMode.END)
        name.set_halign(Gtk.Align.START)

        remaining = Gtk.Label(label=format_remaining(timer.remaining_seconds), xalign=1)
        remaining.add_css_class("numeric")
        remaining.set_width_chars(6)
        state.remaining_labels[timer.id] = remaining

        cancel = Gtk.Button()
        cancel.add_css_class("flat")
        cancel.add_css_class("circular")
        cancel.set_icon_name("window-close-symbolic")
        cancel.set_tooltip_text("Cancel timer")
        cancel.connect(
            "clicked",
            lambda *_args, tid=timer.id: self._manager.cancel(tid),
        )

        row.append(name)
        row.append(remaining)
        row.append(cancel)
        return row

    def _sync_button(self, state: _TimerButtonState) -> None:
        n = self._manager.count
        if n:
            state.button.add_css_class("pb-timer-active")
            state.button.set_tooltip_text(
                f"{n} active timer" + ("" if n == 1 else "s")
            )
        else:
            state.button.remove_css_class("pb-timer-active")
            state.button.set_tooltip_text("Timers")

    def _show_add_panel(self, state: _TimerButtonState) -> None:
        state.show_add_panel = True
        self._rebuild_popover(state)

    def _hide_add_panel(self, state: _TimerButtonState) -> None:
        state.show_add_panel = False
        self._rebuild_popover(state)

    def _start_minutes(self, minutes: int) -> None:
        self.start_seconds(max(1, int(minutes)) * 60)

    def _on_finished(self, timer: CookTimer) -> None:
        start_timer_alarm()
        title = self._recipe_title() or "Recipe"
        body = f"{timer.label} · {title}"
        notif_id = f"timer-{timer.id}"

        app = self._window.get_application()
        if app is not None:
            notification = Gio.Notification.new("Timer finished")
            notification.set_body(body)
            notification.set_priority(Gio.NotificationPriority.URGENT)
            try:
                notification.set_icon(Gio.ThemedIcon.new("alarm-symbolic"))
            except Exception:
                pass
            notification.set_default_action("app.stop-timer-alarm")
            app.send_notification(notif_id, notification)

        dialog = Adw.AlertDialog(
            heading="Timer finished",
            body=body,
        )
        dialog.add_response("ok", "OK")
        dialog.set_default_response("ok")
        dialog.set_close_response("ok")
        dialog.connect(
            "response",
            lambda *_: self._on_alert_dismissed(notif_id),
        )
        dialog.present(self._window)

    def _on_alert_dismissed(self, notification_id: str) -> None:
        stop_timer_alarm()
        app = self._window.get_application()
        if app is not None:
            app.withdraw_notification(notification_id)
