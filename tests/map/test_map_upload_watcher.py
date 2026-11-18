"""Focused regression coverage for direct upload-watcher owners and deployment boundaries."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
import yaml

import ingestion.dagster.dagster_upload_watcher_scaling as watcher_scaling
import ingestion.dagster.dagster_upload_watcher_settings as watcher_settings
import ingestion.dagster.dagster_upload_watcher_snapshot as watcher_snapshot
import ingestion.dagster.dagster_upload_watcher_state as watcher_state
from ingestion.dagster.dagster_upload_watcher_settings import UploadWatcherSettings
from ingestion.dagster.dagster_upload_watcher_state import (
    MediaQueueCounts,
    ScaleDecision,
    UploadWatcherState,
    next_watcher_state,
)
from ingestion.dagster.dagster_upload_watcher_snapshot import (
    UploadSnapshot,
    stable_upload_snapshot,
)
from ingestion.dagster.dagster_upload_watcher_scaling import (
    apply_scale_decision,
)
from common.values.text_values import nonempty_string_or_none


class _S3Client:
    """Return each staged listing page in turn and record every request."""

    def __init__(self, responses: list[dict[str, object]]) -> None:
        self.responses = responses
        self.requests: list[dict[str, object]] = []

    def list_objects_v2(self, **kwargs: object) -> dict[str, object]:
        self.requests.append(kwargs)
        return self.responses.pop(0)


class _ScaleClient:
    """Record each Deployment scale patch the watcher applies."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict[str, object]]] = []

    def patch_namespaced_deployment_scale(
        self,
        name: str,
        namespace: str,
        body: dict[str, object],
    ) -> None:
        self.calls.append((name, namespace, body))


def test_settings_require_a_bounded_ready_marker_source_and_controls() -> None:
    """Read the watched bucket, prefix, and every bound from the environment."""

    settings = UploadWatcherSettings.from_env(
        {
            "MAP_UPLOAD_WATCHER_URI": "s3://bucket/watch/",
            "MAP_UPLOAD_WATCHER_MAX_OBJECTS": "12",
            "MAP_UPLOAD_WATCHER_SETTLE_SECONDS": "30",
            "MAP_UPLOAD_WATCHER_POLL_SECONDS": "15",
            "MAP_UPLOAD_WATCHER_COOLDOWN_SECONDS": "300",
            "POD_NAMESPACE": "watcher-ns",
        }
    )

    assert settings.bucket == "bucket"
    assert settings.prefix == "watch/"
    assert settings.max_objects == 12
    assert settings.settle_seconds == 30
    assert settings.poll_seconds == 15
    assert settings.cooldown_seconds == 300
    assert settings.namespace == "watcher-ns"

    with pytest.raises(ValueError, match="MAP_UPLOAD_WATCHER_URI"):
        UploadWatcherSettings.from_env({"MAP_UPLOAD_WATCHER_URI": "bucket/watch"})
    with pytest.raises(ValueError, match="MAP_UPLOAD_WATCHER_POLL_SECONDS"):
        UploadWatcherSettings.from_env({"MAP_UPLOAD_WATCHER_POLL_SECONDS": "1"})


def test_upload_snapshot_waits_for_settle_window_and_paginates() -> None:
    """Skip objects newer than the settle window, and page through the full listing."""

    now_epoch = 1_000
    client = _S3Client(
        [
            {
                "Contents": [
                    {
                        "Key": "new/a.jpg",
                        "ETag": '"etag-a"',
                        "Size": 5,
                        "LastModified": datetime.fromtimestamp(900, UTC),
                    },
                    {
                        "Key": "new/too-new.mp4",
                        "ETag": '"etag-new"',
                        "Size": 7,
                        "LastModified": datetime.fromtimestamp(980, UTC),
                    },
                ],
                "IsTruncated": True,
                "NextContinuationToken": "second-page",
            },
            {
                "Contents": [
                    {
                        "Key": "new/b.jpg",
                        "ETag": '"etag-b"',
                        "Size": 6,
                        "LastModified": datetime.fromtimestamp(890, UTC),
                    },
                    {
                        "Key": "new/folder/",
                        "ETag": '"folder"',
                        "Size": 0,
                        "LastModified": datetime.fromtimestamp(890, UTC),
                    },
                ],
                "IsTruncated": False,
            },
        ]
    )
    settings = UploadWatcherSettings(
        bucket="bucket",
        prefix="new/",
        max_objects=2,
        settle_seconds=90,
        poll_seconds=15,
        cooldown_seconds=300,
        namespace="ihv-cenic",
    )

    snapshot = stable_upload_snapshot(client, settings, now_epoch=now_epoch)

    assert snapshot.object_count == 2
    assert len(snapshot.fingerprint) == 64
    assert client.requests == [
        {"Bucket": "bucket", "Prefix": "new/"},
        {
            "Bucket": "bucket",
            "Prefix": "new/",
            "ContinuationToken": "second-page",
        },
    ]


def test_upload_snapshot_rejects_a_partial_listing() -> None:
    """Refuse a truncated listing instead of scaling on an incomplete view."""

    client = _S3Client(
        [
            {
                "Contents": [
                    {
                        "Key": "new/a.jpg",
                        "ETag": "etag-a",
                        "Size": 5,
                        "LastModified": 1,
                    },
                    {
                        "Key": "new/b.jpg",
                        "ETag": "etag-b",
                        "Size": 5,
                        "LastModified": 1,
                    },
                ],
                "IsTruncated": False,
            }
        ]
    )
    settings = UploadWatcherSettings(
        bucket="bucket",
        prefix="new/",
        max_objects=1,
        settle_seconds=0,
        poll_seconds=15,
        cooldown_seconds=300,
        namespace="ihv-cenic",
    )

    with pytest.raises(RuntimeError, match="MAX_OBJECTS"):
        stable_upload_snapshot(client, settings, now_epoch=1_000)


def test_state_arms_then_combines_upload_change_with_queue_cooldown() -> None:
    """Arm on the first snapshot, then scale on an upload change or a queue cooldown."""

    initial_snapshot = UploadSnapshot("initial", 2)
    state, decision, uploads_changed = next_watcher_state(
        UploadWatcherState(),
        initial_snapshot,
        MediaQueueCounts(worker_jobs=0, stt_jobs=0),
        now_epoch=100,
        cooldown_seconds=300,
    )

    assert not uploads_changed
    assert decision == ScaleDecision(worker_replicas=None, stt_replicas=None)
    assert state.upload_fingerprint == "initial"
    assert state.idle_since_epoch == 100

    state, decision, uploads_changed = next_watcher_state(
        state,
        UploadSnapshot("changed", 3),
        MediaQueueCounts(worker_jobs=2, stt_jobs=1),
        now_epoch=110,
        cooldown_seconds=300,
    )

    assert uploads_changed
    assert decision == ScaleDecision(worker_replicas=1, stt_replicas=1)
    assert state.idle_since_epoch is None

    state, decision, uploads_changed = next_watcher_state(
        state,
        UploadSnapshot("changed", 3),
        MediaQueueCounts(worker_jobs=0, stt_jobs=0),
        now_epoch=120,
        cooldown_seconds=300,
    )

    assert not uploads_changed
    assert decision == ScaleDecision(worker_replicas=None, stt_replicas=None)
    assert state.idle_since_epoch == 120

    state, decision, _ = next_watcher_state(
        state,
        UploadSnapshot("changed", 3),
        MediaQueueCounts(worker_jobs=0, stt_jobs=0),
        now_epoch=420,
        cooldown_seconds=300,
    )

    assert decision == ScaleDecision(worker_replicas=0, stt_replicas=0)
    assert state.worker_replicas == 0
    assert state.stt_replicas == 0
    assert UploadWatcherState.from_cursor(state.to_cursor()) == state


def test_scale_decision_touches_only_the_two_allowed_deployments() -> None:
    """Scale only the media worker and speech deployments, and only when asked."""

    client = _ScaleClient()

    apply_scale_decision(
        client,
        ScaleDecision(worker_replicas=1, stt_replicas=None),
        namespace="ihv-cenic",
    )

    assert client.calls == [
        (
            "map-field-capture-media-worker",
            "ihv-cenic",
            {"spec": {"replicas": 1}},
        )
    ]


def test_watcher_owners_keep_settings_snapshot_and_state_separate() -> None:
    """Keep configuration, S3 transport, and durable state on direct owners."""

    settings_source = Path(watcher_settings.__file__).read_text(encoding="utf-8")
    snapshot_source = Path(watcher_snapshot.__file__).read_text(encoding="utf-8")
    state_source = Path(watcher_state.__file__).read_text(encoding="utf-8")

    for source in (settings_source, snapshot_source, state_source):
        assert "from dagster import" not in source
        assert "build_unified_upload_watcher_sensor" not in source
    assert "def stable_upload_snapshot" not in settings_source
    assert "def stable_upload_snapshot" not in state_source
    assert "def next_watcher_state" not in settings_source
    assert "def next_watcher_state" not in snapshot_source
    for name in ("S3ListClient", "UploadObject", "UploadSnapshot", "stable_upload_snapshot"):
        assert name not in watcher_settings.__dict__
        assert name not in watcher_state.__dict__
    assert watcher_settings.__all__ == ["UploadWatcherSettings"]
    assert watcher_snapshot.__all__ == [
        "S3ListClient",
        "UploadSnapshot",
        "stable_upload_snapshot",
    ]
    assert watcher_state.__all__ == [
        "MediaQueueCounts",
        "ScaleDecision",
        "UploadWatcherState",
        "next_watcher_state",
    ]
    assert watcher_snapshot._optional_text is nonempty_string_or_none
    assert watcher_state._optional_text is nonempty_string_or_none
    assert watcher_scaling.__all__ == [
        "DeploymentScaleClient",
        "apply_scale_decision",
        "read_media_queue_counts",
    ]
    assert "MediaQueueCounts" not in watcher_scaling.__dict__
    assert "ScaleDecision" not in watcher_scaling.__dict__
    module_dir = Path(watcher_state.__file__).parent
    assert not (module_dir / "dagster_upload_watcher.py").exists()
    assert not (module_dir / "dagster_upload_watcher_core.py").exists()


def test_dagster_daemon_has_only_the_watcher_scale_permission() -> None:
    """Give the Dagster daemon one Role that scales the watcher deployments alone."""

    documents = [
        document
        for document in yaml.safe_load_all(
            Path("ingestion/dagster/k8s/dagster.yaml").read_text()
        )
        if document
    ]
    daemon = next(
        document
        for document in documents
        if document["kind"] == "Deployment"
        and document["metadata"]["name"] == "map-dagster-daemon"
    )
    watcher_role = next(
        document
        for document in documents
        if document["kind"] == "Role"
        and document["metadata"]["name"] == "map-dagster-field-capture-watcher"
    )
    watcher_binding = next(
        document
        for document in documents
        if document["kind"] == "RoleBinding"
        and document["metadata"]["name"] == "map-dagster-field-capture-watcher"
    )

    assert daemon["spec"]["template"]["spec"]["serviceAccountName"] == "map-dagster-daemon"
    assert daemon["spec"]["template"]["spec"]["automountServiceAccountToken"] is True
    assert watcher_role["rules"] == [
        {
            "apiGroups": ["apps"],
            "resources": ["deployments/scale"],
            "resourceNames": [
                "map-field-capture-media-worker",
                "map-field-capture-stt",
            ],
            "verbs": ["get", "patch", "update"],
        }
    ]
    assert watcher_binding["subjects"] == [
        {
            "kind": "ServiceAccount",
            "name": "map-dagster-daemon",
            "namespace": "ihv-cenic",
        }
    ]
