"""Stalled-pull recovery: stall signals, the outcome of each workload, limits, and changes."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
import yaml

from dev.tools.python_sources import tracked_source_paths
from k8s.failure_logging import pull_stall_recovery as recovery
from k8s.failure_logging.pull_stall_recovery import Decision, Owners
from k8s.failure_logging.pull_stalls import Stall, find_stalls

from tests.support.kubernetes_api_server import local_kubernetes_api

ROOT = Path(__file__).resolve().parents[3]
NOW = datetime(2027, 1, 1, 21, 0, tzinfo=timezone.utc)
IMAGE = "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-failure-runtime@sha256:ab"
SIZES = {"gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-failure-runtime": 20_000_000}
CANCELED = (
    f'Back-off pulling image "{IMAGE}": ErrImagePull: rpc error: code = Canceled desc = '
    f'failed to pull and unpack image "{IMAGE}": context canceled'
)


def _iso(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def _pod(
    name: str = "check-1-abc",
    waiting: Mapping[str, str] | None = None,
    *,
    phase: str = "Pending",
    node: str = "pas.port.net.internet2.edu",
    owner: tuple[str, str] | None = ("Job", "check-1"),
    labels: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    metadata: dict[str, Any] = {
        "name": name,
        "namespace": "nrp-thingsboard",
        "uid": f"uid-{name}",
    }
    if owner:
        metadata["ownerReferences"] = [
            {"kind": owner[0], "name": owner[1], "controller": True}
        ]
    if labels:
        metadata["labels"] = dict(labels)
    state = {"waiting": dict(waiting or {"reason": "ContainerCreating"})}
    return {
        "metadata": metadata,
        "spec": {"nodeName": node, "containers": [{"name": "check", "image": IMAGE}]},
        "status": {"phase": phase, "containerStatuses": [{"name": "check", "state": state}]},
    }


def _event(
    reason: str, message: str, at: datetime, pod: str = "check-1-abc"
) -> dict[str, Any]:
    return {
        "reason": reason,
        "message": message,
        "firstTimestamp": _iso(at),
        "lastTimestamp": _iso(at),
        "involvedObject": {"kind": "Pod", "name": pod, "uid": f"uid-{pod}"},
    }


def _job(
    name: str = "check-1", cronjob: str | None = "check", **annotations: str
) -> dict[str, Any]:
    metadata: dict[str, Any] = {"name": name, "annotations": dict(annotations)}
    if cronjob:
        metadata["ownerReferences"] = [
            {"kind": "CronJob", "name": cronjob, "controller": True}
        ]
    return {"metadata": metadata}


def _cronjob(schedule: str, last_success: datetime | None) -> dict[str, Any]:
    status = {"lastSuccessfulTime": _iso(last_success)} if last_success else {}
    return {"metadata": {"name": "check"}, "spec": {"schedule": schedule}, "status": status}


@pytest.mark.parametrize(
    ("schedule", "runs"),
    [
        ("* * * * *", 1440),
        ("*/15 * * * *", 96),
        ("11-59/15 * * * *", 96),
        ("7,37 * * * *", 48),
        ("21 * * * *", 24),
        ("0 3,7,11,15,19,23 * * *", 6),
        ("0 5 */2 * *", 1),
        ("@hourly", 24),
    ],
)
def test_runs_per_day_counts_the_minute_and_hour_fields(schedule: str, runs: int) -> None:
    """Hourly or more often is 24 runs a day or more."""

    assert recovery.runs_per_day(schedule) == runs


def test_a_canceled_pull_is_a_verdict_stall_from_the_waiting_message() -> None:
    """containerd's cancel after 5 minutes without progress is a transient verdict."""

    stalls = find_stalls(
        _pod(waiting={"reason": "ImagePullBackOff", "message": CANCELED}), [], SIZES, NOW
    )

    assert [(stall.signal, stall.container, stall.node) for stall in stalls] == [
        ("verdict", "check", "pas.port.net.internet2.edu")
    ]


def test_a_short_back_off_message_takes_the_reason_from_the_failed_event() -> None:
    """The waiting message can omit the error; the newest ``Failed`` event has it."""

    pod = _pod(
        waiting={"reason": "ImagePullBackOff", "message": f'Back-off pulling image "{IMAGE}"'}
    )
    events = [_event("Failed", f'Failed to pull image "{IMAGE}": i/o timeout', NOW)]

    assert [stall.signal for stall in find_stalls(pod, events, SIZES, NOW)] == ["verdict"]


def test_equal_time_pull_failures_use_the_last_message() -> None:
    """Keep event order when a permanent failure and a timeout share a timestamp."""
    pod = _pod(waiting={"reason": "ImagePullBackOff"})
    timeout = _event("Failed", CANCELED, NOW)
    missing = _event("BackOff", f'Image "{IMAGE}" not found', NOW)
    assert not find_stalls(pod, [timeout, missing], SIZES, NOW)
    assert find_stalls(pod, [missing, timeout], SIZES, NOW)[0].signal == "verdict"


def test_a_missing_image_is_no_stall_because_another_node_cannot_help() -> None:
    """A permanent failure needs a change to the Pod, not a new node."""

    pod = _pod(
        waiting={"reason": "ErrImagePull", "message": 'failed to resolve "x": not found'}
    )

    assert find_stalls(pod, [], SIZES, NOW) == []


def test_a_pull_past_its_budget_is_a_budget_stall_until_the_image_is_pulled() -> None:
    """A 20 MB image has 190 s; 200 s without ``Pulled`` is a stall, 100 s is not."""

    pulling = _event("Pulling", f'Pulling image "{IMAGE}"', NOW - timedelta(seconds=200))
    pulled = _event("Pulled", f'Successfully pulled image "{IMAGE}" in 199s', NOW)
    early = _event("Pulling", f'Pulling image "{IMAGE}"', NOW - timedelta(seconds=100))

    assert [s.signal for s in find_stalls(_pod(), [pulling], SIZES, NOW)] == ["budget"]
    assert find_stalls(_pod(), [pulling, pulled], SIZES, NOW) == []
    assert find_stalls(_pod(), [pulled, pulling], SIZES, NOW) == []
    assert find_stalls(_pod(), [early], SIZES, NOW) == []
    assert find_stalls(_pod(), [], SIZES, NOW) == []


def test_a_running_or_deleting_pod_has_no_stall() -> None:
    """Only a Pending Pod that is not being deleted counts."""

    waiting = {"reason": "ImagePullBackOff", "message": CANCELED}
    deleting = _pod(waiting=waiting)
    deleting["metadata"]["deletionTimestamp"] = _iso(NOW)

    assert find_stalls(_pod(waiting=waiting, phase="Running"), [], SIZES, NOW) == []
    assert find_stalls(deleting, [], SIZES, NOW) == []


STALL = Stall("nrp-thingsboard", "check-1-abc", "check", IMAGE, "n1", "verdict", "x")


def test_a_frequent_cronjob_ends_its_first_lost_run_quietly_and_fails_the_second() -> None:
    """A 15-minute check deletes the Job when the run before succeeded, else fails it."""

    job = _job(**{recovery.SCHEDULED_ANNOTATION: _iso(NOW - timedelta(minutes=5))})
    quiet = Owners(job=job, cronjob=_cronjob("*/15 * * * *", NOW - timedelta(minutes=20)))
    loud = Owners(job=job, cronjob=_cronjob("*/15 * * * *", NOW - timedelta(minutes=40)))

    first = recovery.decide(_pod(), STALL, quiet)
    second = recovery.decide(_pod(), STALL, loud)

    assert (first.outcome, first.action) == ("end-run", "delete-job")
    assert (second.outcome, second.action) == ("end-run", "fail-job")
    assert first.workload == "CronJob/check" and first.owner == "Job/check-1"


def test_a_daily_cronjob_and_a_deployment_replace_and_others_report() -> None:
    """Backups, restarts, and Deployments evict; a StatefulSet or a bare Job reports."""

    daily = recovery.decide(
        _pod(), STALL, Owners(job=_job(), cronjob=_cronjob("30 2 * * *", NOW))
    )
    rs = {"metadata": {"name": "api-7f"}}
    deployment = recovery.decide(_pod(), STALL, Owners(replicaset=rs, deployment="api"))
    dagster = recovery.decide(_pod(), STALL, Owners(job=_job(cronjob=None)))
    stateful = recovery.decide(_pod(owner=("StatefulSet", "db")), STALL, Owners())

    assert (daily.outcome, daily.action) == ("replace", "evict")
    assert (deployment.outcome, deployment.action, deployment.workload) == (
        "replace",
        "evict",
        "Deployment/api",
    )
    assert (dagster.outcome, dagster.action) == ("report", "none")
    assert (stateful.outcome, stateful.action) == ("report", "none")


def test_the_label_overrides_and_a_third_replacement_is_reported() -> None:
    """``ihv.io/pull-stall-outcome`` wins; a Job with two replacements gets no third."""

    owners = Owners(job=_job(), cronjob=_cronjob("30 2 * * *", NOW))
    labelled = recovery.decide(_pod(labels={recovery.OUTCOME_LABEL: "report"}), STALL, owners)
    tired = Owners(
        job=_job(**{recovery.REPLACEMENTS_ANNOTATION: "2"}),
        cronjob=_cronjob("30 2 * * *", NOW),
    )

    assert (labelled.outcome, labelled.action) == ("report", "none")
    assert recovery.decide(_pod(), STALL, tired).outcome == "report"


def test_a_job_that_an_eviction_would_fail_is_reported() -> None:
    """Without an Ignore rule, a Job with ``backoffLimit: 0`` would fail, so no eviction."""

    daily = _cronjob("30 2 * * *", NOW)
    last_try = _job()
    last_try["spec"] = {"backoffLimit": 0}
    ignoring = _job()
    ignoring["spec"] = {
        "backoffLimit": 0,
        "podFailurePolicy": {
            "rules": [
                {
                    "action": "Ignore",
                    "onPodConditions": [{"type": "DisruptionTarget", "status": "True"}],
                }
            ]
        },
    }
    retrying = _job()
    retrying["spec"] = {"backoffLimit": 1}

    assert (
        recovery.decide(_pod(), STALL, Owners(job=last_try, cronjob=daily)).outcome == "report"
    )
    assert (
        recovery.decide(_pod(), STALL, Owners(job=ignoring, cronjob=daily)).action == "evict"
    )
    assert (
        recovery.decide(_pod(), STALL, Owners(job=retrying, cronjob=daily)).action == "evict"
    )


def _evict(node: str) -> Decision:
    stall = Stall("ns", f"p-{node}", "c", IMAGE, node, "verdict", "x")
    return Decision(stall, "replace", "evict", "r")


def test_stalls_on_four_nodes_at_once_change_nothing_and_a_run_changes_at_most_six() -> None:
    """A wide stall points at the registry; more than six changes wait for a later run."""

    wide = recovery.limit([_evict(f"n{index}") for index in range(4)])
    many = recovery.limit([_evict("n1") for _ in range(8)])

    assert {decision.action for decision in wide} == {"none"}
    assert [decision.action for decision in many] == ["evict"] * 6 + ["none"] * 2


class FakeClient:
    """A Kubernetes API that answers listings and owners, and records each change."""

    def __init__(self, objects: Mapping[str, Any]) -> None:
        self.objects = dict(objects)
        self.changes: list[tuple[str, str, Any]] = []

    def request(
        self,
        path: str,
        *,
        method: str = "GET",
        query: Mapping[str, str] | None = None,
        payload: Mapping[str, Any] | None = None,
        content_type: str | None = None,
    ) -> Any:
        if method != "GET":
            self.changes.append((method, path, payload))
            return {}
        return self.objects[path]


def _client(pod: dict[str, Any], job: dict[str, Any], cronjob: dict[str, Any]) -> FakeClient:
    return FakeClient(
        {
            "/api/v1/namespaces/nrp-thingsboard/pods": {"items": [pod], "metadata": {}},
            "/api/v1/namespaces/nrp-thingsboard/events": {"items": [], "metadata": {}},
            "/apis/batch/v1/namespaces/nrp-thingsboard/jobs/check-1": job,
            "/apis/batch/v1/namespaces/nrp-thingsboard/cronjobs/check": cronjob,
        }
    )


def test_recovery_ignores_the_previous_pod_and_keeps_uidless_events_in_order() -> None:
    """A name reused after a pull failure must not trigger a second eviction."""
    pod = _pod(waiting={"reason": "ImagePullBackOff"})
    client = _client(pod, _job(), _cronjob("30 2 * * *", NOW))
    stale = _event("Failed", CANCELED, NOW)
    stale["involvedObject"]["uid"] = "earlier"
    events = client.objects["/api/v1/namespaces/nrp-thingsboard/events"]["items"]
    events.extend([stale, _event("Failed", CANCELED, NOW, pod="another")])
    assert recovery.recover(client, ["nrp-thingsboard"], SIZES, NOW, evidence=None) == ([], 0)
    assert not client.changes

    current = _event("Failed", CANCELED, NOW)
    current["involvedObject"].pop("uid")
    events.extend([current, _event("Pulled", "other image", NOW)])
    saved = []

    def evidence(pod, rows, decision):
        """Record the evidence the dry run would save."""
        saved.extend(rows)
        return "prefix"

    decisions, errors = recovery.recover(
        client, ["nrp-thingsboard"], SIZES, NOW, evidence=evidence, dry_run=True
    )
    assert errors == 0 and [d.action for d in decisions] == ["evict"]
    assert saved == events[2:]
    assert not client.changes


def test_a_replacement_saves_evidence_first_then_counts_and_evicts() -> None:
    """The Job annotation counts the replacement, and the eviction names the Pod."""

    pod = _pod(waiting={"reason": "ImagePullBackOff", "message": CANCELED})
    client = _client(pod, _job(), _cronjob("30 2 * * *", NOW))
    order: list[str] = []

    def evidence(p: Mapping[str, Any], e: Sequence[Mapping[str, Any]], d: Decision) -> str:
        order.append(f"evidence {d.action} before {len(client.changes)} changes")
        return "prefix"

    decisions, errors = recovery.recover(
        client, ["nrp-thingsboard"], SIZES, NOW, evidence=evidence
    )

    assert errors == 0 and [d.done for d in decisions] == [True]
    assert order == ["evidence evict before 0 changes"]
    assert [(method, path) for method, path, _ in client.changes] == [
        ("PATCH", "/apis/batch/v1/namespaces/nrp-thingsboard/jobs/check-1"),
        ("POST", "/api/v1/namespaces/nrp-thingsboard/pods/check-1-abc/eviction"),
    ]
    assert client.changes[0][2] == {
        "metadata": {"annotations": {recovery.REPLACEMENTS_ANNOTATION: "1"}}
    }


def test_an_ended_run_deletes_or_fails_the_job_and_a_dry_run_changes_nothing() -> None:
    """A frequent check deletes its Job in the background, or sets its deadline to 1 s."""

    pod = _pod(waiting={"reason": "ImagePullBackOff", "message": CANCELED})
    scheduled = {recovery.SCHEDULED_ANNOTATION: _iso(NOW - timedelta(minutes=5))}
    quiet = _client(
        pod, _job(**scheduled), _cronjob("*/15 * * * *", NOW - timedelta(minutes=20))
    )
    loud = _client(pod, _job(**scheduled), _cronjob("*/15 * * * *", None))
    dry = _client(pod, _job(**scheduled), _cronjob("*/15 * * * *", None))

    recovery.recover(quiet, ["nrp-thingsboard"], SIZES, NOW, evidence=None)
    recovery.recover(loud, ["nrp-thingsboard"], SIZES, NOW, evidence=None)
    recovery.recover(dry, ["nrp-thingsboard"], SIZES, NOW, evidence=None, dry_run=True)

    assert quiet.changes == [
        ("DELETE", "/apis/batch/v1/namespaces/nrp-thingsboard/jobs/check-1", None)
    ]
    assert loud.changes == [
        (
            "PATCH",
            "/apis/batch/v1/namespaces/nrp-thingsboard/jobs/check-1",
            {"spec": {"activeDeadlineSeconds": 1}},
        )
    ]
    assert dry.changes == []


def test_no_change_without_evidence() -> None:
    """When the evidence upload fails, the Pod stays, and the run counts an error."""

    pod = _pod(waiting={"reason": "ImagePullBackOff", "message": CANCELED})
    client = _client(pod, _job(), _cronjob("30 2 * * *", NOW))

    def broken(p: Mapping[str, Any], e: Sequence[Mapping[str, Any]], d: Decision) -> str:
        raise OSError("S3 down")

    decisions, errors = recovery.recover(
        client, ["nrp-thingsboard"], SIZES, NOW, evidence=broken
    )

    assert errors == 1 and client.changes == []
    assert decisions[0].action == "none"


def test_failed_evidence_blocks_only_its_own_pod() -> None:
    """Preserve the first Pod and continue recovery after a failed evidence upload."""
    waiting = {"reason": "ImagePullBackOff", "message": CANCELED}
    client = _client(_pod(waiting=waiting), _job(), _cronjob("30 2 * * *", NOW))
    client.objects["/api/v1/namespaces/nrp-thingsboard/pods"]["items"].append(
        _pod("second", waiting)
    )

    def save(pod, events, decision):
        """Fail the first upload, then let the second one pass."""
        if decision.stall.pod != "second":
            raise OSError("S3 down")
        return "prefix"

    decisions, errors = recovery.recover(
        client, ["nrp-thingsboard"], SIZES, NOW, evidence=save
    )
    assert errors == 1
    assert [(d.action, d.done) for d in decisions] == [("none", False), ("evict", True)]
    assert [path for method, path, _ in client.changes if method == "POST"] == [
        "/api/v1/namespaces/nrp-thingsboard/pods/second/eviction"
    ]


def _replaced_cronjobs() -> dict[str, dict[str, Any]]:
    """Return the Job spec of each running tracked CronJob whose stalls get a new Pod."""
    found: dict[str, dict[str, Any]] = {}
    for path in tracked_source_paths(ROOT, "*.yaml"):
        try:
            documents = list(yaml.safe_load_all(path.read_text(encoding="utf-8")))
        except yaml.YAMLError:
            continue
        for document in documents:
            if not isinstance(document, dict) or document.get("kind") != "CronJob":
                continue
            spec = document.get("spec") or {}
            job = (spec.get("jobTemplate") or {}).get("spec") or {}
            labels = ((job.get("template") or {}).get("metadata") or {}).get("labels") or {}
            if spec.get("suspend") is True or "template" not in job:
                continue
            outcome = labels.get(recovery.OUTCOME_LABEL)
            runs = recovery.runs_per_day(str(spec.get("schedule", "")))
            if outcome == "replace" or (
                outcome is None and runs < recovery.FREQUENT_RUNS_PER_DAY
            ):
                found[document["metadata"]["name"]] = job
    return found


def test_each_replaced_cronjob_keeps_its_run_after_an_eviction() -> None:
    """A Job of fewer than 24 runs a day ignores an eviction, or has a try left for it.

    Otherwise the recovery can only report its stall, and the run is lost.
    """

    replaced = _replaced_cronjobs()
    assert "ihv-image-parity" in replaced and "jhub-hub-restart" in replaced
    assert [
        name
        for name, job in replaced.items()
        if not recovery.eviction_keeps_the_run({"spec": job})
    ] == []


def test_each_change_reaches_a_local_api_server_through_the_real_client() -> None:
    """Send the evict, fail-job, and delete-job requests as a Pod sends them.

    The fake client of the other tests cannot see headers. With a fake client the eviction
    passed, and on January 2 the live API server refused it with HTTP 415.
    """

    jobs = "/apis/batch/v1/namespaces/ns/jobs"
    pods = "/api/v1/namespaces/ns/pods"

    def stall(pod: str) -> Stall:
        return Stall("ns", pod, "work", IMAGE, "node-a", "verdict", "ErrImagePull: dial tcp")

    with local_kubernetes_api() as (api, client):
        for name in ("evicted", "failed", "deleted"):
            api.put(f"{jobs}/{name}", {"kind": "Job", "metadata": {"name": name}, "spec": {}})
            api.put(f"{pods}/{name}-p", {"kind": "Pod", "metadata": {"name": f"{name}-p"}})
        owners = {
            name: Owners(job=api.objects[f"{jobs}/{name}"])
            for name in ("evicted", "failed", "deleted")
        }
        results = [
            recovery.act(
                client,
                Decision(stall(f"{name}-p"), outcome, action, "test"),
                owners[name],
            )
            for name, outcome, action in (
                ("evicted", "replace", "evict"),
                ("failed", "end-run", "fail-job"),
                ("deleted", "end-run", "delete-job"),
            )
        ]

    assert [(r.done, r.error) for r in results] == [(True, "")] * 3
    assert f"{pods}/evicted-p" not in api.objects
    annotations = api.objects[f"{jobs}/evicted"]["metadata"]["annotations"]
    assert annotations[recovery.REPLACEMENTS_ANNOTATION] == "1"
    assert api.objects[f"{jobs}/failed"]["spec"]["activeDeadlineSeconds"] == 1
    assert f"{jobs}/deleted" not in api.objects
