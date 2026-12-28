"""Daily refresh of the hibernated ThingsBoard mirrors."""

from __future__ import annotations

import json
from typing import Any

import pytest

from k8s.runtime.k8s_service_account import KubernetesApiError
from sensors.thingsboard import mirror_refresh
from sensors.thingsboard.regional_postgres import HIBERNATED_REGIONS, REFRESHED_REGIONS
from sensors.thingsboard.mirror_refresh import (
    HIBERNATION,
    REFRESH_MARK,
    RefreshSettings,
    refresh_mirror,
)
from tests.support.image_pin_support import OUR_REGISTRY, assert_pinned
from tests.support.k8s_manifest_support import (
    manifest_documents,
    manifest_resource,
    pod_spec_of,
)


CLUSTER = "thingsboard-postgres-pacific"
CLUSTER_PATH = f"/apis/postgresql.cnpg.io/v1/namespaces/nrp-thingsboard/clusters/{CLUSTER}"
MANIFEST = "sensors/thingsboard/k8s/thingsboard-mirror-refresh.yaml"
SETTINGS = RefreshSettings(
    ready_timeout_seconds=600, sleep_timeout_seconds=120, poll_seconds=10
)
# South-East needed 8,760 seconds to stream on December 15, while West OSDs were down, and
# 5,318 seconds on December 16. Pacific needed 1,142 and 767 seconds.
SLOWEST_CATCH_UP_SECONDS = 8760


class FakeClock:
    """Advance time only when the code under test sleeps."""

    def __init__(self) -> None:
        self.seconds = 1000.0

    def monotonic(self) -> float:
        return self.seconds

    def sleep(self, seconds: float) -> None:
        self.seconds += seconds

    def now(self) -> str:
        return f"t+{int(self.seconds - 1000)}"


class FakeCluster:
    """Answer the cluster and Pod requests of one CloudNativePG mirror.

    The Pod becomes Ready ``ready_after`` seconds after the wake and goes away
    ``gone_after`` seconds after the hibernation patch.
    """

    def __init__(
        self,
        clock: FakeClock,
        annotations: dict[str, str],
        *,
        ready_after: float | None = 30,
        gone_after: float = 20,
        fail_pod_list: bool = False,
        log_error: bool = False,
        log_text: str = "restore_command failed\nstill not streaming\n",
    ) -> None:
        self.clock = clock
        self.annotations = dict(annotations)
        self.ready_after = ready_after
        self.gone_after = gone_after
        self.fail_pod_list = fail_pod_list
        self.log_error = log_error
        self.log_text = log_text
        self.patches: list[dict[str, Any]] = []
        self.log_reads = 0
        self.woken_at: float | None = 0.0 if annotations.get(HIBERNATION) == "off" else None
        self.slept_at: float | None = None

    def request(self, path: str, **options: Any) -> Any:
        method = options.get("method", "GET")
        if path == CLUSTER_PATH and method == "GET":
            return {"metadata": {"name": CLUSTER, "annotations": dict(self.annotations)}}
        if path == CLUSTER_PATH and method == "PATCH":
            assert options["content_type"] == "application/merge-patch+json"
            changes = options["payload"]["metadata"]["annotations"]
            self.patches.append(changes)
            for key, value in changes.items():
                if value is None:
                    self.annotations.pop(key, None)
                else:
                    self.annotations[key] = value
            if changes.get(HIBERNATION) == "off":
                self.woken_at = self.clock.seconds
            if changes.get(HIBERNATION) == "on":
                self.slept_at = self.clock.seconds
            return {}
        if path == f"/api/v1/namespaces/nrp-thingsboard/pods/{CLUSTER}-1/log":
            assert options["query"] == {
                "container": "postgres",
                "tailLines": "200",
                "limitBytes": "65536",
            }
            assert options["response_json"] is False
            self.log_reads += 1
            if self.log_error:
                raise KubernetesApiError("GET", path, 400, "container is waiting to start")
            return self.log_text
        if path == "/api/v1/namespaces/nrp-thingsboard/pods":
            assert options["query"] == {
                "labelSelector": f"cnpg.io/cluster={CLUSTER},cnpg.io/podRole=instance"
            }
            if self.fail_pod_list:
                raise KubernetesApiError("GET", path, 503, "unavailable")
            return {"items": self._pods()}
        raise AssertionError(f"unexpected request {method} {path}")

    def _pods(self) -> list[dict[str, Any]]:
        now = self.clock.seconds
        if self.woken_at is None:
            return []
        if self.slept_at is not None and now - self.slept_at >= self.gone_after:
            return []
        ready = self.ready_after is not None and now - self.woken_at >= self.ready_after
        return [
            {
                "metadata": {"name": CLUSTER + "-1"},
                "spec": {"nodeName": "node-a"},
                "status": {
                    "conditions": [{"type": "Ready", "status": "True" if ready else "False"}]
                },
            }
        ]


def run(fake: FakeCluster, clock: FakeClock) -> dict[str, Any]:
    return refresh_mirror(
        fake,
        CLUSTER,
        SETTINGS,
        sleep=clock.sleep,
        monotonic=clock.monotonic,
        now=clock.now,
    )


def test_refresh_wakes_the_mirror_waits_until_it_streams_and_hibernates_it_again():
    """Wake a hibernated mirror, wait until it streams, and hibernate it again."""

    clock = FakeClock()
    fake = FakeCluster(clock, {HIBERNATION: "on"}, ready_after=30, gone_after=20)

    receipt = run(fake, clock)

    assert fake.patches == [
        {HIBERNATION: "off", REFRESH_MARK: "t+0"},
        {HIBERNATION: "on", REFRESH_MARK: None},
    ]
    assert fake.annotations == {HIBERNATION: "on"}
    assert receipt == {
        "cluster": CLUSTER,
        "outcome": "refreshed",
        "woken": "t+0",
        "ready": "t+30",
        "secondsToReady": 30,
        "pod": CLUSTER + "-1",
        "node": "node-a",
        "hibernated": "t+50",
    }


def test_refresh_hibernates_the_mirror_again_when_it_does_not_catch_up():
    """Hibernate a mirror that never streams, and keep its log tail in the timeout receipt."""

    clock = FakeClock()
    fake = FakeCluster(clock, {HIBERNATION: "on"}, ready_after=None)

    receipt = run(fake, clock)

    assert fake.annotations == {HIBERNATION: "on"}
    assert receipt["outcome"] == "timeout"
    assert receipt["hibernated"] == "t+620"
    assert "ready" not in receipt
    # The Pod and its log go away with the hibernation, so the receipt keeps the log tail.
    assert receipt["logTail"] == ["restore_command failed", "still not streaming"]
    assert fake.log_reads == 1


def test_refresh_names_the_first_segment_that_the_primary_removed():
    """Name the removed segment of a timed-out mirror: the catch-up Job starts there."""

    clock = FakeClock()
    line = (
        '{"level":"info","record":{"error_severity":"FATAL","sql_state_code":"08P01",'
        '"message":"could not receive data from WAL stream: ERROR:  requested WAL segment '
        '0000000B00000090000000CD has already been removed","backend_type":"walreceiver"}}\n'
    )
    fake = FakeCluster(clock, {HIBERNATION: "on"}, ready_after=None, log_text=line)

    receipt = run(fake, clock)

    assert receipt["outcome"] == "timeout"
    assert receipt["missingSegment"] == "0000000B00000090000000CD"
    assert fake.annotations == {HIBERNATION: "on"}


def test_refresh_keeps_the_timeout_receipt_when_the_log_cannot_be_read():
    """Record the log read error in the timeout receipt and still hibernate the mirror."""

    clock = FakeClock()
    fake = FakeCluster(clock, {HIBERNATION: "on"}, ready_after=None, log_error=True)

    receipt = run(fake, clock)

    assert receipt["outcome"] == "timeout"
    assert receipt["logTail"] == [
        f"log of {CLUSTER}-1 unavailable: HTTP 400 for "
        f"/api/v1/namespaces/nrp-thingsboard/pods/{CLUSTER}-1/log: "
        "container is waiting to start"
    ]
    assert fake.annotations == {HIBERNATION: "on"}


def test_refresh_hibernates_the_mirror_again_after_an_api_error():
    """Hibernate the mirror again before a Kubernetes API error leaves the refresh."""

    clock = FakeClock()
    fake = FakeCluster(clock, {HIBERNATION: "on"}, fail_pod_list=True)

    with pytest.raises(KubernetesApiError):
        run(fake, clock)

    assert fake.patches[-1] == {HIBERNATION: "on", REFRESH_MARK: None}
    assert fake.annotations == {HIBERNATION: "on"}


def test_refresh_leaves_a_mirror_that_someone_else_woke():
    """Skip an awake mirror that has no refresh mark, because someone else woke it."""

    clock = FakeClock()
    fake = FakeCluster(clock, {HIBERNATION: "off"})

    receipt = run(fake, clock)

    assert fake.patches == []
    assert receipt == {
        "cluster": CLUSTER,
        "outcome": "skipped",
        "reason": "the mirror is awake and no refresh woke it",
    }


def test_refresh_finishes_a_refresh_that_stopped_before_it_hibernated_the_mirror():
    """Finish an earlier refresh whose mark is still on an awake mirror."""

    clock = FakeClock()
    fake = FakeCluster(clock, {HIBERNATION: "off", REFRESH_MARK: "yesterday"}, ready_after=0)

    receipt = run(fake, clock)

    assert receipt["outcome"] == "refreshed"
    assert fake.annotations == {HIBERNATION: "on"}


def test_refresh_reports_a_mirror_that_does_not_go_back_to_sleep():
    """Report no hibernation time when the mirror Pod stays after the sleep timeout."""

    clock = FakeClock()
    fake = FakeCluster(clock, {HIBERNATION: "on"}, ready_after=0, gone_after=10_000)

    receipt = run(fake, clock)

    assert receipt["outcome"] == "refreshed"
    assert receipt["hibernated"] is None


@pytest.mark.parametrize(
    ("receipts", "code"),
    (
        ([{"outcome": "refreshed", "hibernated": "t"}, {"outcome": "skipped"}], 0),
        (
            [
                {"outcome": "refreshed", "hibernated": "t"},
                {"outcome": "timeout", "hibernated": "t"},
            ],
            1,
        ),
        ([{"outcome": "refreshed", "hibernated": None}], 1),
        ([{"outcome": "error", "error": "KubernetesApiError: HTTP 503"}], 1),
    ),
)
def test_main_prints_one_receipt_and_fails_when_a_mirror_was_not_refreshed(
    monkeypatch, capsys, receipts, code
):
    """Print every receipt, and exit 1 when one mirror timed out, failed, or stayed awake."""

    clusters = [f"mirror-{index}" for index in range(len(receipts))]
    results = dict(zip(clusters, receipts, strict=True))

    def fake_refresh(client, cluster, settings, **_):
        result = results[cluster]
        if result["outcome"] == "error":
            raise KubernetesApiError("GET", "/x", 503, "unavailable")
        return {"cluster": cluster, **result}

    monkeypatch.setattr(mirror_refresh, "refresh_mirror", fake_refresh)
    monkeypatch.setattr(
        mirror_refresh.KubernetesServiceAccountClient, "from_environment", lambda: object()
    )

    arguments = [argument for cluster in clusters for argument in ("--cluster", cluster)]
    assert mirror_refresh.main(arguments) == code

    printed = json.loads(capsys.readouterr().out)
    assert [receipt["cluster"] for receipt in printed["receipts"]] == clusters
    if receipts[-1]["outcome"] == "error":
        assert printed["receipts"][-1]["outcome"] == "error"
        assert "HTTP 503" in printed["receipts"][-1]["error"]


def test_main_needs_at_least_one_mirror(capsys):
    """Reject a run with no --cluster argument."""

    with pytest.raises(SystemExit) as raised:
        mirror_refresh.main([])

    assert raised.value.code == 2
    assert "--cluster" in capsys.readouterr().err


def test_cronjob_refreshes_each_hibernated_mirror_with_access_to_only_those_clusters():
    """Run the module for each refreshed mirror with a Role limited to those clusters.

    The wait for each mirror covers the slowest catch-up we measured, and the Job deadline
    covers that wait and the stop of every mirror in turn.
    """

    documents = manifest_documents(MANIFEST)
    assert set(REFRESHED_REGIONS) <= set(HIBERNATED_REGIONS)
    mirrors = ["thingsboard-postgres-" + region for region in REFRESHED_REGIONS]
    cronjob = manifest_resource(documents, "CronJob", "thingsboard-mirror-refresh")
    pod = pod_spec_of(cronjob)
    container = pod["containers"][0]

    assert container["command"] == [
        "python3",
        "/opt/ihv-runtime/failure-logging.pyz",
        "--",
        "python3",
        "-m",
        "sensors.thingsboard.mirror_refresh",
    ]
    arguments = container["args"]
    ready_timeout = float(arguments[arguments.index("--ready-timeout-seconds") + 1])
    assert arguments == [
        *(argument for mirror in mirrors for argument in ("--cluster", mirror)),
        "--ready-timeout-seconds",
        arguments[-1],
    ]
    assert ready_timeout >= SLOWEST_CATCH_UP_SECONDS
    assert_pinned(container["image"], OUR_REGISTRY + "ihv-failure-runtime")
    assert cronjob["metadata"]["namespace"] == mirror_refresh.NAMESPACE
    assert cronjob["spec"]["concurrencyPolicy"] == "Forbid"
    job = cronjob["spec"]["jobTemplate"]["spec"]
    assert job["backoffLimit"] == 0
    assert job["activeDeadlineSeconds"] >= len(mirrors) * (
        ready_timeout + RefreshSettings().sleep_timeout_seconds
    )

    role = manifest_resource(documents, "Role", "thingsboard-mirror-refresh")
    assert role["rules"] == [
        {
            "apiGroups": ["postgresql.cnpg.io"],
            "resources": ["clusters"],
            "resourceNames": mirrors,
            "verbs": ["get", "patch"],
        },
        {"apiGroups": [""], "resources": ["pods"], "verbs": ["list"]},
        {
            "apiGroups": [""],
            "resources": ["pods/log"],
            "resourceNames": [mirror + "-1" for mirror in mirrors],
            "verbs": ["get"],
        },
    ]
    binding = manifest_resource(documents, "RoleBinding", "thingsboard-mirror-refresh")
    assert binding["subjects"] == [
        {
            "kind": "ServiceAccount",
            "name": pod["serviceAccountName"],
            "namespace": mirror_refresh.NAMESPACE,
        }
    ]
    assert binding["roleRef"]["name"] == role["metadata"]["name"]
