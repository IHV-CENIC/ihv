"""Contracts for the external ChirpStack archive watchdog dead-man."""

from __future__ import annotations

from pathlib import Path
from urllib.error import HTTPError, URLError

import pytest
import yaml

from k8s.nodes.cluster_node_exclusions import MANIFEST as NODE_REGISTRY, load_manifest
from sensors.chirpstack import chirpstack_archive_deadman as deadman


ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "k8s/monitoring/chirpstack-archive-deadman.yaml"
RECONCILER = ROOT / "k8s/monitoring/reconcile_thingsboard_influxdb_alerts.sh"


def test_heartbeat_evaluation_uses_cluster_received_age() -> None:
    """Accept a heartbeat under the age limit and reject one over it."""

    healthy, summary = deadman.evaluate_heartbeat(
        {
            "watchdogId": "chirpstack-archive",
            "observedAt": "2026-08-21T23:00:00Z",
            "receivedAt": "2026-08-21T23:00:00Z",
            "ageSeconds": 179.9,
            "healthy": True,
            "failedChecks": [],
        },
        180,
    )
    stale, stale_summary = deadman.evaluate_heartbeat(
        {
            "watchdogId": "chirpstack-archive",
            "observedAt": "2026-08-21T23:00:00Z",
            "receivedAt": "2026-08-21T23:00:00Z",
            "ageSeconds": 180.1,
            "healthy": True,
            "failedChecks": [],
        },
        180,
    )

    assert healthy
    assert "179.9s old" in summary
    assert not stale
    assert "180.1s old" in stale_summary


def test_backup_identity_evaluates_independently() -> None:
    """Accept only the dedicated backup identity for backup dead-man runs."""

    payload = {
        "watchdogId": "chirpstack-archive-backup",
        "observedAt": "2026-08-21T23:00:00Z",
        "receivedAt": "2026-08-21T23:00:00Z",
        "ageSeconds": 1,
        "healthy": False,
        "failedChecks": ["archive-backup"],
    }
    healthy, summary = deadman.evaluate_heartbeat(
        payload, 180, expected_watchdog_id="chirpstack-archive-backup"
    )
    assert not healthy
    assert "archive-backup" in summary
    with pytest.raises(ValueError, match="wrong watchdogId"):
        deadman.evaluate_heartbeat(payload, 180)


@pytest.mark.parametrize(
    "payload",
    [
        {
            "watchdogId": "other",
            "ageSeconds": 1,
            "healthy": True,
            "failedChecks": [],
        },
        {"watchdogId": "chirpstack-archive", "healthy": True, "failedChecks": []},
        {
            "watchdogId": "chirpstack-archive",
            "observedAt": "2026-08-21T23:00:00Z",
            "receivedAt": "2026-08-21T23:00:00Z",
            "ageSeconds": True,
            "healthy": True,
            "failedChecks": [],
        },
        {
            "watchdogId": "chirpstack-archive",
            "observedAt": "2026-08-21T23:00:00Z",
            "receivedAt": "2026-08-21T23:00:00Z",
            "ageSeconds": -1,
            "healthy": True,
            "failedChecks": [],
        },
        {
            "watchdogId": "chirpstack-archive",
            "observedAt": "2026-08-21T23:00:00Z",
            "receivedAt": "2026-08-21T23:00:00Z",
            "ageSeconds": 1,
            "healthy": "yes",
            "failedChecks": [],
        },
    ],
)
def test_heartbeat_evaluation_fails_closed(payload: dict[str, object]) -> None:
    """Raise on a heartbeat payload that carries no usable age and watchdog identity."""

    with pytest.raises(ValueError):
        deadman.evaluate_heartbeat(payload, 180)


def test_heartbeat_evaluation_propagates_local_watchdog_failure() -> None:
    """Report the local watchdog's failed check names even when the heartbeat arrives fresh."""

    healthy, summary = deadman.evaluate_heartbeat(
        {
            "watchdogId": "chirpstack-archive",
            "observedAt": "2026-08-21T23:00:00Z",
            "receivedAt": "2026-08-21T23:00:00Z",
            "ageSeconds": 1,
            "healthy": False,
            "failedChecks": ["mqtt-bridge", "delivery-backlog"],
        },
        180,
    )

    assert not healthy
    assert "mqtt-bridge, delivery-backlog" in summary


def test_heartbeat_fetch_retries_one_transient_transport_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Retry a transport failure once and return the heartbeat the second attempt gives."""

    attempts: list[int] = []
    delays: list[float] = []

    def fetch_once() -> dict[str, object]:
        attempts.append(len(attempts) + 1)
        if len(attempts) == 1:
            raise URLError("TLS handshake timed out")
        return {"watchdogId": "chirpstack-archive", "ageSeconds": 1}

    monkeypatch.setattr(deadman, "_fetch_heartbeat_once", fetch_once)
    monkeypatch.setattr(deadman.time, "sleep", delays.append)

    assert deadman._fetch_heartbeat()["ageSeconds"] == 1
    assert attempts == [1, 2]
    assert delays == [deadman.HEARTBEAT_FETCH_RETRY_DELAY_SECONDS]


def test_heartbeat_fetch_fails_after_bounded_transport_retries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Stop after three transport attempts and raise the last error."""

    attempts: list[int] = []
    delays: list[float] = []

    def fetch_once() -> dict[str, object]:
        attempts.append(len(attempts) + 1)
        raise URLError("service unavailable")

    monkeypatch.setattr(deadman, "_fetch_heartbeat_once", fetch_once)
    monkeypatch.setattr(deadman.time, "sleep", delays.append)

    with pytest.raises(URLError, match="service unavailable"):
        deadman._fetch_heartbeat()

    assert attempts == [1, 2, 3]
    assert delays == [
        deadman.HEARTBEAT_FETCH_RETRY_DELAY_SECONDS,
        deadman.HEARTBEAT_FETCH_RETRY_DELAY_SECONDS,
    ]


def test_heartbeat_fetch_does_not_retry_a_missing_heartbeat(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Raise a 404 at once, because a missing heartbeat is an answer, not a transport fault."""

    attempts: list[int] = []
    delays: list[float] = []

    def fetch_once() -> dict[str, object]:
        attempts.append(len(attempts) + 1)
        raise HTTPError("http://sensor", 404, "not found", {}, None)

    monkeypatch.setattr(deadman, "_fetch_heartbeat_once", fetch_once)
    monkeypatch.setattr(deadman.time, "sleep", delays.append)

    with pytest.raises(HTTPError) as raised:
        deadman._fetch_heartbeat()

    assert raised.value.code == 404
    raised.value.close()
    assert attempts == [1]
    assert delays == []


def test_deadman_sends_failure_and_recovery_through_shared_sender(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Send one failure for a stale heartbeat and one recovery when it comes back."""

    transitions: list[dict[str, object]] = []
    monkeypatch.setenv("DEADMAN_MAX_AGE_SECONDS", "180")
    monkeypatch.setattr(
        deadman,
        "_send_transition",
        lambda **values: transitions.append(values) or 0,
    )
    monkeypatch.setattr(
        deadman,
        "_fetch_heartbeat",
        lambda: {
            "watchdogId": "chirpstack-archive",
            "ageSeconds": 181,
            "observedAt": "2026-08-21T23:00:00Z",
            "receivedAt": "2026-08-21T23:00:01Z",
            "healthy": True,
            "failedChecks": [],
        },
    )

    assert deadman.run_deadman() == 1
    monkeypatch.setattr(
        deadman,
        "_fetch_heartbeat",
        lambda: {
            "watchdogId": "chirpstack-archive",
            "observedAt": "2026-08-21T23:00:00Z",
            "receivedAt": "2026-08-21T23:00:00Z",
            "ageSeconds": 1,
            "healthy": True,
            "failedChecks": [],
        },
    )
    assert deadman.run_deadman() == 0
    assert [transition["status"] for transition in transitions] == ["failing", "ok"]
    assert [transition["details"]["ageSeconds"] for transition in transitions] == [181, 1]


def test_deadman_transition_uses_shared_json_detail_dispatch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep temporary diagnostic-file ownership inside the shared alert sender."""

    calls: list[tuple[deadman.AlertTransition, object]] = []
    monkeypatch.setenv("DEADMAN_NAMESPACE", "monitoring")
    monkeypatch.setenv("DEADMAN_STATE_OWNER", "archive-deadman")
    monkeypatch.setattr(
        deadman,
        "send_transition_with_json_details",
        lambda transition, details: calls.append((transition, details)) or 7,
    )

    details = {"healthy": False, "failedChecks": ["receipt"]}
    result = deadman._send_transition(
        status="failing",
        reason="heartbeat stale",
        details=details,
    )

    assert result == 7
    transition, captured_details = calls[0]
    assert transition == deadman.AlertTransition(
        resource_type=deadman.RESOURCE_TYPE,
        resource_name=deadman.RESOURCE_NAME,
        namespace="monitoring",
        status="failing",
        reason="heartbeat stale",
        exit_code="1",
        state_owner_namespace="monitoring",
        state_owner_resource_type="cronjob",
        state_owner_resource_name="archive-deadman",
    )
    assert captured_details is details


def test_deadman_manifest_is_minute_level_external_and_least_privileged() -> None:
    """Run the deadman every minute from outside the archive host, with one narrow Role."""

    documents = [document for document in yaml.safe_load_all(MANIFEST.read_text()) if document]
    role = next(document for document in documents if document["kind"] == "Role")
    cronjob = next(document for document in documents if document["kind"] == "CronJob")
    pod_spec = cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    container = pod_spec["containers"][0]
    environment = {entry["name"]: entry for entry in container["env"]}

    assert role["rules"] == [
        {
            "apiGroups": ["batch"],
            "resources": ["cronjobs"],
            "resourceNames": ["ihv-chirpstack-archive-deadman"],
            "verbs": ["get", "patch"],
        }
    ]
    assert cronjob["spec"]["schedule"] == "* * * * *"
    assert cronjob["spec"]["concurrencyPolicy"] == "Allow"
    assert cronjob["spec"]["jobTemplate"]["spec"]["activeDeadlineSeconds"] == 300
    assert pod_spec["affinity"]["nodeAffinity"][
        "requiredDuringSchedulingIgnoredDuringExecution"
    ]["nodeSelectorTerms"][0]["matchExpressions"] == [
        {
            "key": "kubernetes.io/hostname",
            "operator": "NotIn",
            "values": [
                "k8s-chase-ci-05.calit2.optiputer.net",
                "gpn-cisco1-nautilus.greatplains.net",
                "gpn-fiona-mizzou-7.rnet.missouri.edu",
                "pas.pitt.net.internet2.edu",
                "pas.hart2.net.internet2.edu",
                "hcc-chase-shor-c4705.unl.edu",
                "hcc-nrp-sec-c1109.unl.edu",
                "nautilus02.hsrn.nyu.edu",
                "bak-hpc1.csub.edu",
                "bak-hpc2.csub.edu",
                "k8s-3090-01.clemson.edu",
                "ry-gpu-15.sdsc.optiputer.net",
                "ry-gpu-16.sdsc.optiputer.net",
                "nautilus-ext-gpu01.fullerton.edu",
                "hcc-prp-c5038.unl.edu",
                "hcc-chase-shor-c4709.unl.edu",
            ],
        },
        {
            "key": "kubernetes.io/hostname",
            "operator": "NotIn",
            "values": load_manifest(NODE_REGISTRY)["profiles"]["archive-deadman"],
        },
    ]
    assert environment["DEADMAN_HEARTBEAT_STATUS_URL"]["value"] == deadman.DEFAULT_STATUS_URL
    assert environment["DEADMAN_MAX_AGE_SECONDS"]["value"] == "180"
    assert environment["DEADMAN_HTTP_TIMEOUT_SECONDS"]["value"] == "10"
    assert environment["FAILURE_ALERT_STATE_BACKEND"]["value"] == ("kubernetes-annotation")
    assert environment["FAILURE_ALERT_NOTIFICATIONS_ENABLED"]["value"] == "0"
    assert container["resources"]["requests"] == container["resources"]["limits"]
    assert container["envFrom"] == [
        {"secretRef": {"name": "ihv-prometheus-email-smtp"}},
        {"secretRef": {"name": "ihv-failure-slack", "optional": True}},
        {"secretRef": {"name": "ihv-chirpstack-archive-deadman-token"}},
    ]


def test_reconciler_copies_only_heartbeat_token_and_uses_deadman_image() -> None:
    """Use the deadman image and copy only the heartbeat token into the target namespace."""

    source = RECONCILER.read_text(encoding="utf-8")
    asset_owner = (ROOT / "k8s/failure_logging/failure_logging_asset_paths.sh").read_text(
        encoding="utf-8"
    )

    builder = (ROOT / "k8s/images/build_runtime_image_in_k8s.sh").read_text()
    assert "chirpstack_archive_deadman.py" in builder
    assert "chirpstack_archive_deadman.py" not in source
    assert "common/config/environment.py" in asset_owner
    assert "chirpstack-archive-deadman.yaml" in source
    assert "map-sensor-ingestion-runtime" in source
    assert "ihv-chirpstack-archive-deadman-token" in source
    assert "SENSOR_INGESTION_TOKEN: .data.SENSOR_INGESTION_TOKEN" in source
    assert not hasattr(deadman, "_positive_float")


def test_backup_deadman_has_separate_state_and_shared_token() -> None:
    """Read backup health with a distinct dead-man state and the existing narrow token."""

    path = ROOT / "k8s/monitoring/chirpstack-archive-backup-deadman.yaml"
    documents = [document for document in yaml.safe_load_all(path.read_text()) if document]
    role = next(document for document in documents if document["kind"] == "Role")
    cronjob = next(document for document in documents if document["kind"] == "CronJob")
    pod_spec = cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    container = pod_spec["containers"][0]
    environment = {
        entry["name"]: entry["value"] for entry in container["env"] if "value" in entry
    }

    assert role["rules"][0]["resourceNames"] == ["ihv-chirpstack-archive-backup-deadman"]
    assert pod_spec["affinity"]["nodeAffinity"][
        "requiredDuringSchedulingIgnoredDuringExecution"
    ]["nodeSelectorTerms"][0]["matchExpressions"][1] == {
        "key": "kubernetes.io/hostname",
        "operator": "NotIn",
        "values": load_manifest(NODE_REGISTRY)["profiles"]["archive-deadman"],
    }
    assert environment["DEADMAN_WATCHDOG_ID"] == "chirpstack-archive-backup"
    assert environment["DEADMAN_RESOURCE_NAME"] == "chirpstack-archive-backup-watchdog"
    assert environment["DEADMAN_STATE_OWNER"] == "ihv-chirpstack-archive-backup-deadman"
    assert environment["DEADMAN_HEARTBEAT_STATUS_URL"].endswith(
        "watchdog_id=chirpstack-archive-backup"
    )
    assert container["envFrom"][-1] == {
        "secretRef": {"name": "ihv-chirpstack-archive-deadman-token"}
    }


def test_delayed_healthy_observation_cannot_send_recovery(monkeypatch):
    """Replay the September 12 heartbeat delayed across the PostGIS outage."""
    payload = {
        "watchdogId": "chirpstack-archive",
        "observedAt": "2026-09-12T20:06:03.106877Z",
        "receivedAt": "2026-09-12T20:20:28.714796+00:00",
        "ageSeconds": 39.9,
        "healthy": True,
        "failedChecks": [],
    }
    transitions = []
    monkeypatch.setattr(deadman, "_fetch_heartbeat", lambda: payload)
    monkeypatch.setattr(deadman, "_send_transition", lambda **kw: transitions.append(kw) or 0)
    assert deadman.run_deadman() == 1
    assert transitions[-1]["status"] == "failing"
    assert "observation" in transitions[-1]["reason"]
    payload.update(observedAt="2026-09-12T20:20:28Z")
    assert deadman.run_deadman() == 0
    assert transitions[-1]["status"] == "ok"


@pytest.mark.parametrize(
    "field,value",
    [
        ("observedAt", None),
        ("receivedAt", "bad-time"),
        ("observedAt", "2026-09-12T20:00:00"),
        ("ageSeconds", float("nan")),
        ("ageSeconds", float("inf")),
    ],
)
def test_observation_freshness_requires_valid_timestamps_and_age(field, value):
    """Reject absent timestamps and nonfinite ages instead of clearing an alert."""
    payload = {
        "watchdogId": "chirpstack-archive",
        "observedAt": "2026-09-12T20:00:00Z",
        "receivedAt": "2026-09-12T20:00:01Z",
        "ageSeconds": 1,
        "healthy": True,
        "failedChecks": [],
    }
    payload[field] = value
    with pytest.raises(ValueError):
        deadman.evaluate_heartbeat(payload, 180)
