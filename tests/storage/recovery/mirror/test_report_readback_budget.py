"""Protect shared recovery deadlines, cancellation and aggregate byte scheduling."""

from types import SimpleNamespace
import threading

import pytest

from storage.recovery.mirror import report_readback_budget as owner
from storage.recovery.mirror.report_readback_core import ReadbackGuard


class _Event:
    """Record scheduled waits without delaying the test process."""

    def __init__(self):
        self.cancelled = False
        self.waits = []

    def set(self):
        """Cancel subsequent data checks and scheduled waits."""
        self.cancelled = True

    def is_set(self):
        """Return the simulated worker cancellation state."""
        return self.cancelled

    def wait(self, seconds):
        """Record one scheduled interval and report cancellation."""
        self.waits.append(seconds)
        return self.cancelled


def _clock(monkeypatch):
    """Control time and event waits while retaining the actual schedule lock."""
    clock = SimpleNamespace(now=0.0)
    monkeypatch.setattr(owner, "time", SimpleNamespace(monotonic=lambda: clock.now))
    monkeypatch.setattr(owner, "threading", SimpleNamespace(Event=_Event, Lock=threading.Lock))
    return clock


def test_resumable_data_expires_before_retention_and_failure_can_retain_proof(monkeypatch):
    """Reserve the original two minutes after data reads and preserve failure evidence."""
    clock = _clock(monkeypatch)
    budget = owner.ReadbackBudget(seconds=10200, retention_seconds=120)
    clock.now = 10079
    budget.check_data_deadline()
    clock.now = 10080
    with pytest.raises(ReadbackGuard, match="Readback deadline reached"):
        budget.check_data_deadline()
    budget.stop.set()
    clock.now = 10199
    budget.check_retention_deadline()
    clock.now = 10200
    with pytest.raises(ReadbackGuard, match="Checkpoint retention deadline reached"):
        budget.check_retention_deadline()


@pytest.mark.parametrize("seconds", [240, 10200])
def test_nonresumable_modes_keep_their_complete_data_interval(monkeypatch, seconds):
    """Keep both preflight and complete reads valid until their exact original cutoff."""
    clock = _clock(monkeypatch)
    budget = owner.ReadbackBudget(seconds=seconds)
    clock.now = seconds - 1
    budget.check_data_deadline()
    clock.now = seconds
    with pytest.raises(ReadbackGuard, match="Readback deadline reached"):
        budget.check_data_deadline()


def test_streams_share_future_byte_reservations_and_idle_time_does_not_accumulate(monkeypatch):
    """Charge two streams together at 32 MiB/s and resume scheduling from the current time."""
    clock = _clock(monkeypatch)
    budget = owner.ReadbackBudget(seconds=240)
    budget.throttle(16 * 1024 * 1024)
    budget.throttle(16 * 1024 * 1024)
    clock.now = 3
    budget.throttle(16 * 1024 * 1024)
    assert budget.stop.waits == [0.5, 1.0, 0.5]


def test_cancelled_worker_aborts_data_and_stream_waits(monkeypatch):
    """Keep cancellation independent of elapsed data time."""
    _clock(monkeypatch)
    budget = owner.ReadbackBudget(seconds=240)
    budget.stop.set()
    with pytest.raises(ReadbackGuard, match="Readback deadline reached"):
        budget.check_data_deadline()
    with pytest.raises(ReadbackGuard, match="Readback stopped"):
        budget.throttle(1024)
