"""Exercise the module command used by the deployed media worker."""

from __future__ import annotations

import runpy
import sys
from types import SimpleNamespace

import pytest

import map.field_capture.storage as field_capture_storage
from tests.support.field_capture_settings_test_support import field_capture_settings_values
from map.field_capture.persistence.repository import FieldCaptureRepository
from map.field_capture.settings import FieldCaptureSettings


def test_worker_module_enters_startup_and_propagates_configuration_errors(monkeypatch) -> None:
    """The deployed module command must enter startup rather than exit successfully."""

    def reject_configuration() -> None:
        raise ValueError("worker startup reached")

    monkeypatch.setattr(FieldCaptureSettings, "from_env", reject_configuration)
    monkeypatch.delitem(sys.modules, "map.field_capture.worker", raising=False)

    with pytest.raises(ValueError, match="worker startup reached"):
        runpy.run_module("map.field_capture.worker", run_name="__main__")


def test_worker_module_keeps_polling_an_empty_queue_and_closes_on_interrupt(
    monkeypatch,
) -> None:
    """An idle worker keeps polling until interrupted, then closes its repository."""

    calls: list[str] = []
    sleeps: list[int] = []

    class EmptyQueue:
        def requeue_stale_media_jobs(self, lease_seconds: int) -> None:
            assert lease_seconds == 900
            calls.append("requeue")

        def claim_next_media_job(self) -> None:
            calls.append("claim")

    repository = SimpleNamespace(media_jobs=EmptyQueue(), close=lambda: calls.append("close"))
    settings = FieldCaptureSettings.from_env(field_capture_settings_values())
    monkeypatch.setattr(FieldCaptureSettings, "from_env", lambda: settings)
    monkeypatch.setattr(FieldCaptureRepository, "from_settings", lambda _: repository)
    monkeypatch.setattr(field_capture_storage, "_build_s3_client", lambda _: object())

    def interrupt_after_three_polls(seconds: int) -> None:
        sleeps.append(seconds)
        if len(sleeps) == 3:
            raise KeyboardInterrupt

    monkeypatch.setattr("time.sleep", interrupt_after_three_polls)
    monkeypatch.delitem(sys.modules, "map.field_capture.worker", raising=False)
    with pytest.raises(KeyboardInterrupt):
        runpy.run_module("map.field_capture.worker", run_name="__main__")

    assert sleeps == [5, 5, 5]
    assert calls == ["requeue", "claim"] * 3 + ["close"]
