"""Exercise diagnostic previews and credential cleanup without cluster access."""

import json
from pathlib import Path
import runpy
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]


def tool(name):
    """Load a command without executing its entry point."""
    return runpy.run_path(str(ROOT / "k8s/diagnostics/cron_alerts" / name))["main"]


def cronjob():
    """Return a minimal CronJob with a runtime and a read-only data volume."""
    return {
        "metadata": {"name": "mirror", "uid": "test", "namespace": "testing"},
        "spec": {
            "jobTemplate": {
                "spec": {
                    "template": {
                        "spec": {
                            "serviceAccountName": "mirror",
                            "initContainers": [
                                {"name": "install-runtime-scripts", "image": "runtime"}
                            ],
                            "containers": [{"name": "sync"}],
                            "volumes": [
                                {
                                    "name": "data",
                                    "persistentVolumeClaim": {"claimName": "data"},
                                }
                            ],
                        }
                    }
                }
            }
        },
    }


def test_probe_and_smoke_preview(tmp_path, monkeypatch):
    """Both previews produce runnable manifests without contacting kubectl."""

    def forbidden(*args, **kwargs):
        pytest.fail("Preview contacted kubectl")

    monkeypatch.setattr(subprocess, "run", forbidden)
    snapshot = tmp_path / "cronjob.json"
    snapshot.write_text(json.dumps(cronjob()))
    assert (
        tool("probe.py")(
            [
                "--cronjobs",
                str(snapshot),
                "--cronjob",
                "mirror",
                "--namespace",
                "testing",
                "--node",
                "worker",
                "--image",
                "python",
                "--job",
                "probe-one",
                "--output-dir",
                str(tmp_path),
            ]
        )
        == 0
    )
    probe = json.loads((tmp_path / "probe.json").read_text())
    pod = probe["spec"]["template"]["spec"]
    compile(pod["containers"][0]["command"][-1], "probe", "exec")
    assert pod["containers"][0]["volumeMounts"][0]["readOnly"] is True
    assert (
        tool("runtime-smoke.py")(
            [
                "--probe",
                str(tmp_path / "probe.json"),
                "--job",
                "smoke-one",
                "--image",
                "new-runtime",
                "--output-dir",
                str(tmp_path),
            ]
        )
        == 0
    )
    smoke = json.loads((tmp_path / "runtime-smoke.json").read_text())
    pod = smoke["spec"]["template"]["spec"]
    assert smoke["metadata"]["name"] == "smoke-one"
    assert pod["initContainers"][0]["args"] == ["cp -R /opt/ihv-runtime/. /runtime/"]
    assert (
        pod["containers"][0]["command"][0]
        == "/scripts/k8s/failure_logging/run_with_rclone_failure_logging.sh"
    )


@pytest.mark.parametrize("failure", ["active", "image", "lease", None])
def test_retry_checks_before_create(tmp_path, monkeypatch, failure):
    """An active job, wrong runtime or unexpired lease blocks job creation."""
    current = cronjob()
    if failure == "active":
        current["status"] = {"active": [{"name": "running"}]}
    calls = []

    def kubectl(command, **kwargs):
        calls.append(command)
        if "lease" in command:
            return json.dumps(
                {
                    "spec": {
                        "renewTime": "2999-01-01T00:00:00Z",
                        "leaseDurationSeconds": 60,
                    }
                }
            )
        assert "create" not in command
        return json.dumps(current)

    monkeypatch.setattr(subprocess, "check_output", kubectl)
    args = [
        "--cronjob",
        "mirror",
        "--job",
        "retry-one",
        "--namespace",
        "testing",
        "--expected-image",
        "wrong" if failure == "image" else "runtime",
        "--node",
        "worker",
        "--output-dir",
        str(tmp_path),
    ]
    if failure == "lease":
        args += ["--lease", "mirror-lock"]
    if failure:
        with pytest.raises(ValueError):
            tool("retry.py")(args + ["--apply"])
        assert not (tmp_path / "mirror-retry.json").exists()
    else:
        assert tool("retry.py")(args) == 0
        assert (
            json.loads((tmp_path / "mirror-retry.json").read_text())["metadata"]["name"]
            == "retry-one"
        )
    assert not any("create" in command for command in calls)


def test_cached_login_removes_private_config_on_error(tmp_path, monkeypatch):
    """A failed request leaves no kubeconfig or credential output behind."""
    config = {
        "users": [
            {
                "user": {
                    "exec": {
                        "command": "kubectl",
                        "args": ["oidc-login", "get-token"],
                    }
                }
            }
        ]
    }
    monkeypatch.setattr(subprocess, "check_output", lambda *a, **kw: json.dumps(config))
    seen = []

    def fail(command, *, env, **kwargs):
        path = Path(env["KUBECONFIG"])
        seen.append(path)
        assert path.stat().st_mode & 0o777 == 0o600
        assert "--skip-open-browser" in path.read_text()
        raise OSError("request failed")

    monkeypatch.setattr(subprocess, "run", fail)
    with pytest.raises(OSError, match="request failed"):
        tool("check-cached-login.py")(
            [
                "--namespace",
                "testing",
                "--job",
                "test",
                "--output",
                str(tmp_path / "job.json"),
            ]
        )
    assert seen and not seen[0].exists()
    assert not (tmp_path / "job.json").exists()


def test_probe_selects_exact_namespace(tmp_path):
    """Duplicate names in another namespace cannot supply the probe identity."""
    wrong = cronjob()
    wrong["metadata"]["namespace"] = "other"
    wrong["spec"]["jobTemplate"]["spec"]["template"]["spec"]["serviceAccountName"] = "wrong"
    snapshot = tmp_path / "snapshot.json"
    snapshot.write_text(json.dumps({"items": [wrong, cronjob()]}))
    args = [
        "--cronjobs",
        str(snapshot),
        "--cronjob",
        "mirror",
        "--namespace",
        "testing",
        "--node",
        "worker",
        "--image",
        "python",
        "--job",
        "probe-one",
        "--output-dir",
        str(tmp_path),
    ]
    tool("probe.py")(args)
    job = json.loads((tmp_path / "probe.json").read_text())
    assert job["spec"]["template"]["spec"]["serviceAccountName"] == "mirror"
    snapshot.write_text(json.dumps({"items": [cronjob(), cronjob()]}))
    with pytest.raises(SystemExit):
        tool("probe.py")(args)


@pytest.mark.parametrize(
    "namespace,name",
    [
        ("testing", "Alert[cronjob=mirror]"),
        ("other", "Alert[cronjob=mirror]"),
        ("testing", "Alert[cronjob=mirror-backup]"),
    ],
)
def test_recovery_requires_exact_alert_identity(tmp_path, monkeypatch, namespace, name):
    """A similar name or another namespace cannot satisfy recovery."""
    record = {
        "namespace": namespace,
        "resource_type": "prometheus-alert",
        "resource_name": name,
        "status": "ok",
        "last_seen_at": "now",
    }
    key = json.dumps([namespace, "prometheus-alert", name], separators=(",", ":"))
    bridge = {
        "metadata": {
            "annotations": {
                "ihv-cenic.org/failure-alert-state": json.dumps(
                    {"slack": {"resources": {key: record}}}
                )
            }
        }
    }

    def kubectl(command, **kwargs):
        if "logs" in command:
            return "complete"
        if "lease" in command:
            return ""
        if "job" in command:
            return json.dumps({"status": {"succeeded": 1}})
        if "bridge" in command:
            return json.dumps(bridge)
        return json.dumps({"metadata": {"name": "mirror"}, "status": {}})

    monkeypatch.setattr(subprocess, "check_output", kubectl)
    args = [
        "--namespace",
        "testing",
        "--job",
        "mirror-job",
        "--lease",
        "lock",
        "--cronjob",
        "mirror",
        "--bridge-namespace",
        "alerts",
        "--bridge-cronjob",
        "bridge",
        "--alert-resource",
        "Alert[cronjob=mirror]",
        "--output-dir",
        str(tmp_path),
    ]
    if namespace == "testing" and name == "Alert[cronjob=mirror]":
        assert tool("verify-recovery.py")(args) == 0
    else:
        with pytest.raises(ValueError, match="absent or pending"):
            tool("verify-recovery.py")(args)
