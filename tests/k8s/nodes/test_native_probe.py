"""Exercise pinned copies of live CronJob templates for node exclusion reviews."""

from __future__ import annotations

from copy import deepcopy
from datetime import UTC, datetime
import json
from pathlib import Path

import pytest

from common.io.kubectl import KubectlError
from k8s.nodes import native_probe
from k8s.nodes.native_probe import PROBE_LABELS, Probe, creation_delay, pinned_job, run
from tests.support.k8s_manifest_support import pod_spec_of

CRONJOB = {
    "apiVersion": "batch/v1",
    "kind": "CronJob",
    "metadata": {"name": "health", "namespace": "ihv-cenic", "resourceVersion": "7"},
    "spec": {
        "schedule": "* * * * *",
        "jobTemplate": {
            "spec": {
                "activeDeadlineSeconds": 180,
                "template": {
                    "metadata": {"labels": {"app.kubernetes.io/name": "health"}},
                    "spec": {
                        "serviceAccountName": "health",
                        "affinity": {
                            "nodeAffinity": {
                                "requiredDuringSchedulingIgnoredDuringExecution": {
                                    "nodeSelectorTerms": [
                                        {
                                            "matchExpressions": [
                                                {
                                                    "key": "kubernetes.io/hostname",
                                                    "operator": "NotIn",
                                                    "values": ["held.example"],
                                                }
                                            ]
                                        }
                                    ]
                                }
                            },
                            "podAntiAffinity": {"preferred": "kept"},
                        },
                        "initContainers": [{"name": "install", "command": ["cp"]}],
                        "containers": [
                            {"name": "check", "command": ["python3", "-m", "check"]},
                            {"name": "sidecar", "command": ["sleep"]},
                        ],
                    },
                },
            }
        },
    },
    "status": {"lastScheduleTime": "2026-12-03T03:00:00Z"},
}


def test_pinned_job_changes_only_node_affinity_and_the_named_command():
    """Copy the CronJob template, pin it to one node, and change only the named command."""
    source = deepcopy(CRONJOB)
    job = pinned_job(
        source, "held.example", "health-probe-x-0", container="check", command=["true"]
    )

    assert source == CRONJOB
    assert job["metadata"]["name"] == "health-probe-x-0"
    assert job["metadata"]["namespace"] == "ihv-cenic"
    assert job["metadata"]["annotations"]["ihv-cenic.org/probe-node"] == "held.example"
    assert job["metadata"]["annotations"]["ihv-cenic.org/probe-source"] == "cronjob/health"
    spec = job["spec"]
    assert spec["activeDeadlineSeconds"] == 180
    pod = spec["template"]["spec"]
    assert spec["template"]["metadata"]["labels"] == {"app.kubernetes.io/name": "health"}
    assert pod["serviceAccountName"] == "health"
    assert pod["affinity"]["podAntiAffinity"] == {"preferred": "kept"}
    assert pod["affinity"]["nodeAffinity"] == {
        "requiredDuringSchedulingIgnoredDuringExecution": {
            "nodeSelectorTerms": [
                {
                    "matchExpressions": [
                        {
                            "key": "kubernetes.io/hostname",
                            "operator": "In",
                            "values": ["held.example"],
                        }
                    ]
                }
            ]
        }
    }
    assert [c["command"] for c in pod["containers"]] == [["true"], ["sleep"]]
    assert [{k: v for k, v in c.items() if k != "env"} for c in pod["initContainers"]] == [
        {"name": "install", "command": ["cp"]}
    ]


QUIET = {
    "SLACK_WEBHOOK_URL": "",
    "FAILURE_ALERT_WEBHOOK_URL": "",
    "FAILURE_ALERT_NOTIFICATIONS_ENABLED": "0",
    "SEND_FAILURE_ALERTS": "0",
    "FAILURE_ALERT_STATE_BACKEND": "file",
}


def test_pinned_job_turns_off_every_alert_route_in_every_container():
    """Set every alert route off with literal env values in every container of the copy."""
    source = deepcopy(CRONJOB)
    pod = pod_spec_of(source)
    check = pod["containers"][0]
    # Live senders load the Slack webhook from a Secret and turn alerts on in env.
    check["envFrom"] = [{"secretRef": {"name": "ihv-failure-slack"}}]
    check["env"] = [
        {"name": "SEND_FAILURE_ALERTS", "value": "1"},
        {"name": "FAILURE_ALERT_STATE_BACKEND", "value": "kubernetes"},
        {"name": "CHECK_TIMEOUT_SECONDS", "value": "30"},
        {
            "name": "SLACK_WEBHOOK_URL",
            "valueFrom": {"secretKeyRef": {"name": "s", "key": "k"}},
        },
    ]

    job = pinned_job(source, "held.example", "health-probe-x-0")

    copied = pod_spec_of(job)
    for container in copied["initContainers"] + copied["containers"]:
        names = [entry["name"] for entry in container["env"]]
        assert len(names) == len(set(names)), container["name"]
        values = {entry["name"]: entry.get("value") for entry in container["env"]}
        assert {name: values.get(name) for name in QUIET} == QUIET, container["name"]
        assert not any("valueFrom" in e for e in container["env"] if e["name"] in QUIET)
    check = copied["containers"][0]
    # Env takes precedence over envFrom, so the Secret stays but cannot route an alert.
    assert check["envFrom"] == [{"secretRef": {"name": "ihv-failure-slack"}}]
    assert {"name": "CHECK_TIMEOUT_SECONDS", "value": "30"} in check["env"]


RUNTIME = "registry.test/ihv/ihv-failure-runtime"
NEW_RUNTIME = f"{RUNTIME}@sha256:{'b' * 64}"


def with_images() -> dict:
    """Return the CronJob with the old runtime in its init container."""
    source = deepcopy(CRONJOB)
    pod = pod_spec_of(source)
    pod["initContainers"][0]["image"] = f"{RUNTIME}@sha256:{'a' * 64}"
    pod["containers"][0]["image"] = "registry.test/ihv/check:1"
    pod["containers"][1]["image"] = "busybox:1"
    return source


def test_pinned_job_without_a_node_keeps_the_affinity_and_swaps_the_runtime_image():
    """A copy without a node tries the new image in the live template, where it would run."""
    source = with_images()

    job = pinned_job(source, None, "health-probe-x-0", image=NEW_RUNTIME)

    pod = job["spec"]["template"]["spec"]
    assert pod["affinity"] == pod_spec_of(source)["affinity"]
    assert [c["image"] for c in pod["initContainers"] + pod["containers"]] == [
        NEW_RUNTIME,
        "registry.test/ihv/check:1",
        "busybox:1",
    ]
    assert job["metadata"]["labels"] == PROBE_LABELS
    assert job["metadata"]["annotations"] == {
        "ihv-cenic.org/probe-source": "cronjob/health",
        "ihv-cenic.org/probe-image": NEW_RUNTIME,
    }
    # The copy keeps the deadlines of the live template: a Job deadline and no Pod deadline.
    assert job["spec"]["activeDeadlineSeconds"] == 180
    assert "activeDeadlineSeconds" not in pod


def test_pinned_job_keeps_a_pod_deadline_of_the_live_template():
    """A live Pod deadline stays as it is, so the probe ends when a scheduled run ends."""
    source = with_images()
    pod_spec_of(source)["activeDeadlineSeconds"] = 170

    job = pinned_job(source, "held.example", "health-probe-x-0")

    assert job["spec"]["template"]["spec"]["activeDeadlineSeconds"] == 170


def test_pinned_job_refuses_an_image_that_no_container_can_take():
    """A wrong repository must fail before any Job exists."""
    with pytest.raises(ValueError, match="No container of the Pod has an image of other/x"):
        pinned_job(with_images(), None, "health-probe-x-0", image="other/x:1")


def test_main_without_a_node_runs_one_copy_with_the_image(monkeypatch, tmp_path):
    """``--node`` is optional, and ``--command-json`` gives a list of strings."""
    seen: list[Probe] = []

    def fake_run(probe: Probe) -> dict:
        """Record the probe batch, and give a complete probe."""
        seen.append(probe)
        return {"source_stalled": False, "probes": [{"result": "Complete"}]}

    monkeypatch.setattr(native_probe, "run", fake_run)
    argv = ["--namespace", "ihv-cenic", "--cronjob", "health", "--prefix", "p", "--out"]
    argv += [str(tmp_path), "--image", NEW_RUNTIME, "--container", "check"]
    argv += ["--command-json", '["true"]']

    assert native_probe.main(argv) == 0
    (probe,) = seen
    assert (probe.nodes, probe.image, probe.command) == ((None,), NEW_RUNTIME, ["true"])


def test_an_empty_command_is_a_usage_error(tmp_path):
    """An empty command would run the work of the image, so the parser refuses it."""
    argv = ["--namespace", "n", "--cronjob", "c", "--prefix", "p", "--out", str(tmp_path)]
    with pytest.raises(SystemExit) as stopped:
        native_probe.main([*argv, "--container", "check", "--command-json", "[]"])
    assert stopped.value.code == 2


def test_creation_delay_moves_creation_off_the_minute_boundary():
    """Wait until 15 to 45 seconds past the minute before a probe Job is created."""

    def at(second: int) -> datetime:
        return datetime(2026, 12, 3, 3, 10, second, tzinfo=UTC)

    assert creation_delay(at(5)) == 10
    assert creation_delay(at(15)) == 0
    assert creation_delay(at(45)) == 0
    assert creation_delay(at(50)) == 25


class FakeKubectl:
    """Serve one probe Job that fails at its deadline after its Pod is gone."""

    def __init__(self, source_after: str):
        self.calls: list[list[str]] = []
        self.created: list[dict] = []
        self.job_polls = 0
        self.source_after = source_after

    def __call__(self, args, stdin=None):
        self.calls.append(list(args))
        if args[:2] == ["create", "-f"]:
            self.created.append(json.loads(stdin))
            return ""
        verb, kind = args[2], args[3]
        if (verb, kind) == ("get", "cronjob"):
            live = deepcopy(CRONJOB)
            if any(c[:2] == ["create", "-f"] for c in self.calls):
                live["status"]["lastScheduleTime"] = self.source_after
            return json.dumps(live)
        if (verb, kind) == ("get", "job"):
            self.job_polls += 1
            failed = self.job_polls > 1
            conditions = (
                [{"type": "Failed", "status": "True", "reason": "DeadlineExceeded"}]
                if failed
                else []
            )
            return json.dumps(
                {"metadata": {"name": args[4]}, "status": {"conditions": conditions}}
            )
        if (verb, kind) == ("get", "pods"):
            items = [] if self.job_polls > 1 else [self._pod()]
            return json.dumps({"items": items})
        if (verb, kind) == ("get", "events"):
            reason = "Pulling" if self.job_polls == 1 else "Missing"
            return json.dumps({"items": [{"reason": reason}]})
        raise AssertionError(args)

    @staticmethod
    def _pod():
        return {
            "metadata": {"name": "pod-a", "creationTimestamp": "2026-12-03T03:10:20Z"},
            "status": {"containerStatuses": []},
        }


def _probe(tmp_path: Path) -> Probe:
    return Probe(
        namespace="ihv-cenic",
        cronjob="health",
        prefix="health-probe-x",
        nodes=("held.example",),
        out=tmp_path,
        timeout=60,
        poll=1,
        settle=0,
    )


def test_run_keeps_pod_events_after_the_pod_is_gone_and_never_deletes(tmp_path):
    """Keep Pod events seen before the Pod is gone, record the result, and delete nothing."""
    kubectl = FakeKubectl(source_after="2026-12-03T03:12:00Z")
    clock = iter(range(0, 1000, 5))
    summary = run(
        _probe(tmp_path),
        kubectl,
        now=lambda: datetime(2026, 12, 3, 3, 10, 20, tzinfo=UTC),
        sleep=lambda seconds: None,
        monotonic=lambda: next(clock),
    )

    assert [job["metadata"]["name"] for job in kubectl.created] == ["health-probe-x-0"]
    assert not any("delete" in call for call in kubectl.calls)
    assert summary["probes"] == [
        {
            "job": "health-probe-x-0",
            "node": "held.example",
            "result": "DeadlineExceeded",
            "exit_codes": [],
            "startup_seconds": None,
        }
    ]
    events = json.loads((tmp_path / "pod-a-events.json").read_text())
    assert events["items"] == [{"reason": "Pulling"}]
    assert json.loads((tmp_path / "health-probe-x-0-pods.json").read_text())["items"]
    assert summary["source_stalled"] is False
    assert json.loads((tmp_path / "results.json").read_text()) == summary


class RefusingKubectl(FakeKubectl):
    """Refuse the create of the second probe Job, as the NRP utilization webhook does."""

    def __call__(self, args, stdin=None):
        """Raise the error of the webhook for the second create, else answer as the fake."""
        if args[:2] == ["create", "-f"] and json.loads(stdin)["metadata"]["name"].endswith(
            "-1"
        ):
            self.calls.append(list(args))
            raise KubectlError(
                1,
                ["kubectl", *args],
                "",
                'admission webhook "job.nrp-nautilus.io" denied password=x1',
            )
        return super().__call__(args, stdin)


def test_a_refused_create_is_a_result_and_the_other_copy_is_followed(tmp_path):
    """The copy that exists keeps its evidence, and the refused one has the redacted error."""
    kubectl = RefusingKubectl(source_after="2026-12-03T03:12:00Z")
    clock = iter(range(0, 1000, 5))
    probe = Probe(
        namespace="ihv-cenic",
        cronjob="health",
        prefix="health-probe-x",
        nodes=("held.example", "other.example"),
        out=tmp_path,
        timeout=60,
        poll=1,
        settle=0,
    )

    summary = run(
        probe,
        kubectl,
        now=lambda: datetime(2026, 12, 3, 3, 10, 20, tzinfo=UTC),
        sleep=lambda seconds: None,
        monotonic=lambda: next(clock),
    )

    assert [job["metadata"]["name"] for job in kubectl.created] == ["health-probe-x-0"]
    first, second = summary["probes"]
    assert (first["job"], first["result"]) == ("health-probe-x-0", "DeadlineExceeded")
    assert second == {
        "job": "health-probe-x-1",
        "node": "other.example",
        "result": "Refused",
        "exit_codes": [],
        "startup_seconds": None,
        "error": 'admission webhook "job.nrp-nautilus.io" denied password=[REDACTED]',
    }
    assert ["get", "job"] not in [
        call[2:4] for call in kubectl.calls if "health-probe-x-1" in call
    ]


def test_run_reports_a_minute_schedule_that_stopped(tmp_path):
    """Report a stall when a minute CronJob does not schedule again during the probe."""
    kubectl = FakeKubectl(source_after="2026-12-03T03:00:00Z")
    clock = iter(range(0, 1000, 5))
    summary = run(
        _probe(tmp_path),
        kubectl,
        now=lambda: datetime(2026, 12, 3, 3, 10, 20, tzinfo=UTC),
        sleep=lambda seconds: None,
        monotonic=lambda: next(clock),
    )

    assert summary["last_schedule_before"] == "2026-12-03T03:00:00Z"
    assert summary["last_schedule_after"] == "2026-12-03T03:00:00Z"
    assert summary["source_stalled"] is True
