from __future__ import annotations

from pinchbowl.glib_log import is_benign_log


def test_is_benign_log() -> None:
    assert is_benign_log("Gdk", "Vulkan: VK_SUBOPTIMAL_KHR")
    assert is_benign_log(
        "Gdk",
        "Duplicate call to gdk_frame_timings_presented() with different values",
    )
    assert is_benign_log(
        "Gtk",
        "Trying to measure GtkWidget 200, but it needs at least 201",
    )
    assert not is_benign_log("Gdk", "Some other warning")
    assert not is_benign_log("Gtk", "Critical assertion failed")
