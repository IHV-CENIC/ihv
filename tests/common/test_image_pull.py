"""Transient image-pull messages: one set for the recovery, a copy in the Dagster check."""

from __future__ import annotations

import importlib.util
from pathlib import Path

from common.values.image_pull import (
    IMAGE_PULL_WAITING_REASONS,
    TRANSIENT_IMAGE_PULL_MESSAGE_MARKERS,
    transient_image_pull_message,
)

ROOT = Path(__file__).resolve().parents[2]


def test_a_canceled_or_timed_out_pull_is_transient_and_a_missing_image_is_not() -> None:
    """containerd's cancel after 5 minutes without progress can pass on another node."""

    assert transient_image_pull_message(
        'rpc error: code = Canceled desc = failed to pull and unpack image "x": '
        "context canceled"
    )
    assert transient_image_pull_message("dial tcp 10.0.0.1:443: i/o timeout")
    assert not transient_image_pull_message('failed to resolve reference "x": not found')
    assert not transient_image_pull_message("pull access denied, repository does not exist")


def test_the_dagster_run_pod_check_keeps_the_same_markers_and_reasons() -> None:
    """The Dagster check runs as a script without ``common``, so it keeps a copy of the set."""

    path = ROOT / "ingestion/dagster/health/run_pod_health.py"
    spec = importlib.util.spec_from_file_location("run_pod_health_copy", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    assert (
        set(module.TRANSIENT_IMAGE_PULL_MESSAGE_MARKERS)
        == TRANSIENT_IMAGE_PULL_MESSAGE_MARKERS
    )
    assert set(module.TRANSIENT_IMAGE_PULL_REASONS) == IMAGE_PULL_WAITING_REASONS
