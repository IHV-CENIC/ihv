"""Verify native build ownership and interruption without touching application Jobs."""

import json
from pathlib import Path
import subprocess

import pytest

from dev.images import image_build_lifecycle as lifecycle
from dev.images import image_push_pipeline as pipeline


@pytest.fixture
def build(monkeypatch):
    monkeypatch.setenv("CI_PROJECT_ID", "6066")
    monkeypatch.setenv("CI_JOB_ID", "123")
    monkeypatch.setenv("K8S_NAMESPACE", "ihv-cenic")
    monkeypatch.setattr(
        lifecycle, "_capture_logs", lambda ns, name, path: path.write_text("build log")
    )
    return lifecycle.NativeBuild.from_environment()


def job(build, *, state=None, uid="original"):
    return {
        "metadata": {"name": build.name, "uid": uid},
        "status": {"conditions": [] if state is None else [{"type": state, "status": "True"}]},
    }


def receipt(tmp_path, build):
    report = tmp_path / "review.json"
    report.write_text(json.dumps({"status": "pending", "native_job": build.identity()}))
    return report


@pytest.mark.parametrize("state", [None, "FailureTarget", "Suspended"])
def test_detached_build_blocks_a_new_publication(monkeypatch, tmp_path, build, state):
    """Block a new publication while an earlier build Job of this project is not terminal."""
    monkeypatch.setattr(pipeline, "registry_digest", lambda ref: None)
    monkeypatch.setattr(
        lifecycle, "_kubectl", lambda *args, **kwargs: {"items": [job(build, state=state)]}
    )
    monkeypatch.setattr(pipeline.subprocess, "run", lambda *a, **k: pytest.fail("New build"))
    report = tmp_path / "review.json"
    with pytest.raises(RuntimeError, match="require reconciliation"):
        pipeline.publish(
            Path.cwd(),
            pipeline.PreparedImage(
                pipeline.IMAGES["operations"], tmp_path / "context.tgz", "a" * 64
            ),
            report,
        )
    assert json.loads(report.read_text())["status"] == "pending"


def test_terminal_and_other_project_jobs_do_not_block(monkeypatch, build):
    """Let terminal Jobs and Jobs of other projects pass the idle check."""
    old = job(build)
    old["metadata"]["name"] = "ihv-review-999-123"
    monkeypatch.setattr(
        lifecycle,
        "_kubectl",
        lambda *args, **kwargs: {
            "items": [old, job(build, state="Complete"), job(build, state="Failed")]
        },
    )
    build.require_idle()


def test_terminal_job_with_a_running_owned_pod_still_blocks(monkeypatch, build):
    """Block on a terminal build Job while one of its Pods still runs."""

    def kubectl(namespace, *args, **kwargs):
        if args[1] == "jobs":
            return {"items": [job(build, state="Failed")]}
        return {
            "items": [
                {
                    "metadata": {
                        "name": "terminating-build",
                        "ownerReferences": [
                            {"kind": "Job", "name": build.name, "uid": "original"}
                        ],
                    },
                    "status": {"phase": "Running"},
                }
            ]
        }

    monkeypatch.setattr(lifecycle, "_kubectl", kubectl)
    with pytest.raises(RuntimeError, match="require reconciliation"):
        build.require_idle()


def test_idle_check_asks_the_server_for_unsucceeded_jobs_and_live_pods(monkeypatch, build):
    """Ask the API server to filter, so the reads stay small in a busy namespace."""
    requests = []

    def kubectl(namespace, *args, **kwargs):
        requests.append(args)
        return {"items": []}

    monkeypatch.setattr(lifecycle, "_kubectl", kubectl)
    build.require_idle()
    selectors = [
        next(a for a in request if a.startswith("--field-selector=")) for request in requests
    ]
    assert [request[1] for request in requests] == ["jobs", "pods"]
    assert selectors == [
        "--field-selector=status.successful!=1",
        "--field-selector=status.phase!=Succeeded,status.phase!=Failed",
    ]


def test_a_succeeded_job_with_a_live_pod_still_blocks(monkeypatch, build):
    """Block on a live build Pod even when the server left its succeeded Job out."""

    def kubectl(namespace, *args, **kwargs):
        if args[1] == "jobs":
            return {"items": []}
        return {
            "items": [
                {
                    "metadata": {
                        "name": "stuck-terminating-build",
                        "ownerReferences": [{"kind": "Job", "name": f"{build.prefix}122"}],
                    },
                    "status": {"phase": "Running"},
                },
                {
                    "metadata": {
                        "name": "other-project-build",
                        "ownerReferences": [{"kind": "Job", "name": "ihv-review-60661-5"}],
                    },
                    "status": {"phase": "Running"},
                },
            ]
        }

    monkeypatch.setattr(lifecycle, "_kubectl", kubectl)
    with pytest.raises(RuntimeError, match=r"\['ihv-review-6066-122'\]"):
        build.require_idle()


def test_publication_records_identity_before_the_builder(monkeypatch, tmp_path, build):
    """Save the build identity in the receipt before the builder runs with that Job name."""
    responses = iter([None, "sha256:" + "b" * 64])
    monkeypatch.setattr(pipeline, "registry_digest", lambda ref: next(responses))
    monkeypatch.setattr(lifecycle, "_kubectl", lambda *args, **kwargs: {"items": []})
    report = tmp_path / "review.json"

    def run(*args, **kwargs):
        assert json.loads(report.read_text())["native_job"] == build.identity()
        assert kwargs["env"]["IHV_IMAGE_BUILD_JOB_NAME"] == build.name

    monkeypatch.setattr(pipeline.subprocess, "run", run)
    result = pipeline.publish(
        Path.cwd(),
        pipeline.PreparedImage(
            pipeline.IMAGES["operations"], tmp_path / "context.tgz", "a" * 64
        ),
        report,
    )
    assert result["status"] == "published"


def test_interrupted_build_is_deadlined_and_retained(monkeypatch, tmp_path, build):
    """End an unfinished build by a UID-guarded deadline, and keep its Job and receipt."""
    report = receipt(tmp_path, build)
    calls = []
    observations = iter([job(build), job(build, state="Failed")])

    def kubectl(namespace, *args):
        calls.append(args)
        assert namespace == build.namespace
        if args[0] == "patch":
            patch = json.loads(args[args.index("-p") + 1])
            assert patch == [
                {"op": "test", "path": "/metadata/uid", "value": "original"},
                {"op": "add", "path": "/spec/activeDeadlineSeconds", "value": 1},
            ]
            return job(build)
        if args[1] == "pods":
            return {"items": []}
        return next(observations)

    monkeypatch.setattr(lifecycle, "_kubectl", kubectl)
    assert pipeline.main(["--reconcile", "--report", str(report)]) == 0
    result = json.loads(report.read_text())
    assert result["status"] == "pending"
    assert result["native_job_state"] == "terminal"
    assert result["native_job_uid"] == "original"
    assert not any("delete" in args for args in calls)


@pytest.mark.parametrize("state", ["Complete", "Failed"])
def test_terminal_build_needs_no_patch(monkeypatch, tmp_path, build, state):
    """Leave a terminal build Job unpatched during reconciliation."""

    def kubectl(namespace, *args):
        assert args[0] == "get"
        return {"items": []} if args[1] == "pods" else job(build, state=state)

    monkeypatch.setattr(lifecycle, "_kubectl", kubectl)
    lifecycle.reconcile(receipt(tmp_path, build))


def test_missing_job_keeps_pending_receipt_without_mutation(monkeypatch, tmp_path, build):
    """Record the native Job state as absent when the build Job is gone."""
    monkeypatch.setattr(lifecycle, "_kubectl", lambda *args: None)
    report = receipt(tmp_path, build)
    lifecycle.reconcile(report)
    assert json.loads(report.read_text())["native_job_state"] == "absent"


def test_receipt_cannot_target_another_ci_job(monkeypatch, tmp_path, build):
    """Reject a receipt from another CI job before any cluster call."""
    report = receipt(tmp_path, build)
    monkeypatch.setenv("CI_JOB_ID", "124")
    monkeypatch.setattr(lifecycle, "_kubectl", lambda *args: pytest.fail("Wrong identity"))
    with pytest.raises(ValueError, match="does not match"):
        lifecycle.reconcile(report)


def test_reused_name_cannot_target_a_different_uid(monkeypatch, tmp_path, build):
    """Reject a build Job whose UID differs from the UID in the receipt."""
    report = receipt(tmp_path, build)
    data = json.loads(report.read_text())
    data["native_job_uid"] = "old"
    report.write_text(json.dumps(data))
    monkeypatch.setattr(lifecycle, "_kubectl", lambda *args: job(build, uid="new"))
    with pytest.raises(RuntimeError, match="differs"):
        lifecycle.reconcile(report)


def test_cleanup_does_not_claim_success_with_active_owned_pods(monkeypatch, tmp_path, build):
    """Record the build as unsettled and fail while an owned Pod still runs."""

    def kubectl(namespace, *args):
        if args[1] == "pods":
            return {
                "items": [
                    {
                        "metadata": {
                            "name": "worker",
                            "ownerReferences": [{"uid": "original"}],
                        },
                        "status": {"phase": "Running"},
                    }
                ]
            }
        return job(build, state="Failed")

    monkeypatch.setattr(lifecycle, "_kubectl", kubectl)
    report = receipt(tmp_path, build)
    with pytest.raises(RuntimeError, match="not terminal"):
        lifecycle.reconcile(report, timeout=0)
    assert json.loads(report.read_text())["native_job_state"] == "unsettled"


def test_absent_receipt_is_a_noop(tmp_path):
    """Do nothing when no build receipt exists."""
    lifecycle.reconcile(tmp_path / "missing.json")


@pytest.mark.parametrize(
    "project,ci_job,namespace",
    [
        ("0", "1", "valid"),
        ("1", "x", "valid"),
        ("1", "", "valid"),
        ("1", "1", "Invalid"),
        ("1", "1", ""),
        ("1" * 60, "1" * 60, "valid"),
    ],
)
def test_invalid_ci_identity_fails_before_transport(monkeypatch, project, ci_job, namespace):
    """Reject bad CI IDs, namespaces, or Job names before any cluster call."""
    monkeypatch.setenv("CI_PROJECT_ID", project)
    monkeypatch.setenv("CI_JOB_ID", ci_job)
    monkeypatch.setenv("K8S_NAMESPACE", namespace)
    with pytest.raises(ValueError):
        lifecycle.NativeBuild.from_environment()


def test_reuse_does_not_touch_an_unfinished_build(monkeypatch, tmp_path, build):
    """Reuse a published image with no cluster calls in publish or reconcile."""
    monkeypatch.setattr(pipeline, "registry_digest", lambda ref: "sha256:" + "a" * 64)
    monkeypatch.setattr(
        lifecycle, "_kubectl", lambda *a: pytest.fail("Reused image needs no build")
    )
    report = tmp_path / "review.json"
    assert (
        pipeline.publish(
            Path.cwd(),
            pipeline.PreparedImage(
                pipeline.IMAGES["operations"], tmp_path / "context.tgz", "b" * 64
            ),
            report,
        )["status"]
        == "reused"
    )
    lifecycle.reconcile(report)


def test_transport_is_bounded_and_rejects_non_object_json(monkeypatch):
    """Bound each kubectl call with timeouts and reject a reply that is not a JSON object."""
    calls = []

    def run(arguments, **options):
        calls.append((arguments, options))
        return subprocess.CompletedProcess(arguments, 0, stdout="[]")

    monkeypatch.setattr(lifecycle.subprocess, "run", run)
    with pytest.raises(ValueError, match="must be an object"):
        lifecycle._kubectl("tenant", "get", "jobs", "-o", "json")
    assert calls[0][0][:4] == ["kubectl", "--request-timeout=15s", "-n", "tenant"]
    assert calls[0][1]["timeout"] == 20


def test_changed_uid_during_cleanup_stops_observation(monkeypatch, tmp_path, build):
    """Stop reconciliation when the build Job UID changes while we watch it."""
    observations = iter([job(build, state="Failed"), job(build, state="Failed", uid="new")])
    monkeypatch.setattr(lifecycle, "_kubectl", lambda *a: next(observations))
    with pytest.raises(RuntimeError, match="identity changed"):
        lifecycle.reconcile(receipt(tmp_path, build))


def test_transport_failure_does_not_become_an_idle_inventory(monkeypatch, build):
    """Raise a kubectl timeout in the idle check instead of treating it as no builds."""

    def fail(*args, **kwargs):
        raise subprocess.TimeoutExpired("kubectl", 20)

    monkeypatch.setattr(lifecycle.subprocess, "run", fail)
    with pytest.raises(subprocess.TimeoutExpired):
        build.require_idle()


def test_native_log_capture_redacts_credentials_and_bounds_unavailable_logs(
    monkeypatch, tmp_path
):
    """Redact credentials in saved build logs and write a note when logs are unavailable."""
    target = tmp_path / "native.log"
    monkeypatch.setattr(
        lifecycle.kubectl,
        "run",
        lambda *a, **k: "https://user:password@host/x glpat-example-token",
    )
    lifecycle._capture_logs("tenant", "build", target)
    assert target.read_text() == "https://[REDACTED]@host/x [REDACTED]"

    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("kubectl", 20)

    monkeypatch.setattr(lifecycle.kubectl, "run", timeout)
    lifecycle._capture_logs("tenant", "build", target)
    assert "unavailable: TimeoutExpired" in target.read_text()
