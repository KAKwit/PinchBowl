from __future__ import annotations

import pinchbowl.timers as timers_mod
from pinchbowl.timers import TimerManager


class _FakeGLib:
    SOURCE_CONTINUE = True
    SOURCE_REMOVE = False

    def __init__(self) -> None:
        self.sources: dict[int, object] = {}
        self._next = 1

    def timeout_add_seconds(self, _interval: int, callback, *args):  # noqa: ANN001
        sid = self._next
        self._next += 1
        self.sources[sid] = (callback, args)
        return sid

    def source_remove(self, sid: int) -> bool:
        return self.sources.pop(sid, None) is not None


def test_timer_manager_add_cancel_clear(monkeypatch) -> None:  # noqa: ANN001
    fake = _FakeGLib()
    monkeypatch.setattr(timers_mod, "_glib", lambda: fake)

    finished: list[str] = []
    mgr = TimerManager()
    mgr.on_finished = lambda t: finished.append(t.id)

    timer = mgr.add(5, label="Test")
    assert timer is not None
    assert mgr.count == 1
    assert timer.id in {t.id for t in mgr.timers}

    # Simulate one tick that finishes immediately by forcing remaining to 1 then tick.
    assert timer._source_id in fake.sources
    callback, args = fake.sources[timer._source_id]
    timer.remaining_seconds = 1
    # _on_timeout returns False when finished
    assert callback(*args) is False
    assert finished == [timer.id]
    assert mgr.count == 0

    t2 = mgr.add(10)
    assert t2 is not None
    mgr.cancel(t2.id)
    assert mgr.count == 0

    t3 = mgr.add(3)
    t4 = mgr.add(4)
    assert t3 and t4
    mgr.clear()
    assert mgr.count == 0
