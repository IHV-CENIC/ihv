"""Check the telemetry proof that follows a collector token rotation."""

import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = (
    Path(__file__).resolve().parents[4]
    / "security/operations/credential_containment/collector-proof.py"
)
SELECTOR = "app.kubernetes.io/name=ihv-purpleair-sync"
REPORT = {"thingsboardWritten": 1, "influxdbWritten": 1, "dryRun": False, "token": "hidden"}


def _cycle_log(*, result="success", noise=""):
    """Return a service log with a startup line, one wrapped sync report, and later cycles."""
    report = json.dumps(REPORT, indent=2)
    lines = [
        json.dumps({"event": "started", "intervalSeconds": 600}),
        json.dumps({"event": "cycle_started", "scheduledAt": 100.0, "startedAt": 100.5}),
        noise,
        report,
        json.dumps(
            {"event": "cycle", "result": result, "startedAt": 100.5, "durationSeconds": 2.5}
        ),
        json.dumps({"event": "cycle_started", "scheduledAt": 700.0, "startedAt": 700.0}),
        json.dumps({**REPORT, "thingsboardWritten": 9}, indent=2),
        json.dumps({"event": "cycle", "result": "failure", "startedAt": 700.0}),
    ]
    return "\n".join(line for line in lines if line) + "\n"


@pytest.fixture
def proof(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("collector_proof", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    cluster = {
        ("get", "job", "weather-gov-observation-sync-credential-abc"): json.dumps(
            {"status": {"succeeded": 1, "completionTime": "2026-12-04T02:00:00Z"}}
        ),
        ("logs", "job/weather-gov-observation-sync-credential-abc"): json.dumps(
            {"station": "KSTS", "observations": 3, "extra": "dropped"}
        ),
        ("get", "pods", "-l", SELECTOR): json.dumps(
            {
                "items": [
                    {"metadata": {"name": "evicted"}, "status": {"phase": "Failed"}},
                    {
                        "metadata": {"name": "ihv-purpleair-sync-abc"},
                        "status": {"phase": "Running"},
                    },
                ]
            }
        ),
        ("logs", "pod/ihv-purpleair-sync-abc"): _cycle_log(),
    }

    def kubectl(*args):
        return cluster[tuple(a for a in args if a not in {"-o", "json"})]

    monkeypatch.setattr(module, "kubectl", kubectl)
    results = [
        {"name": "weather", "verification_job": "weather-gov-observation-sync-credential-abc"},
        {
            "name": "purpleair",
            "deployment": "ihv-purpleair-sync",
            "replicas": 1,
            "pod_selector": SELECTOR,
        },
    ]
    (tmp_path / "collector-token-results.json").write_text(json.dumps(results))
    return module, cluster, tmp_path


def test_proof_reads_the_job_and_the_first_cycle_of_the_restored_pod(proof):
    """Prove a Job by its report and the live Pod by its first cycle, as exact records."""
    module, _, root = proof
    module.main(root)
    job, pod = json.loads((root / "collector-proof.json").read_text())
    assert job == {
        "job": "weather-gov-observation-sync-credential-abc",
        "completed_at": "2026-12-04T02:00:00Z",
        "report": {"station": "KSTS", "observations": 3},
    }
    assert pod == {
        "pod": "ihv-purpleair-sync-abc",
        "completed_at": "1970-01-01T00:01:43+00:00",
        "report": {"thingsboardWritten": 1, "influxdbWritten": 1, "dryRun": False},
    }


def test_proof_skips_lines_that_are_not_json(proof):
    """Skip Pod log lines that are not JSON and still find the first cycle report."""
    module, cluster, root = proof
    cluster["logs", "pod/ihv-purpleair-sync-abc"] = _cycle_log(noise="warning: slow DNS {x")
    module.main(root)
    _, pod = json.loads((root / "collector-proof.json").read_text())
    assert pod["report"]["thingsboardWritten"] == 1


@pytest.mark.parametrize(
    "case,message",
    [
        ("failed-cycle", "first cycle"),
        ("no-cycle", "no finished cycle"),
        ("two-pods", "one collector Pod"),
        ("dry-run", "write to ThingsBoard"),
        ("no-write", "write to ThingsBoard"),
        ("no-replicas", "0 replicas"),
    ],
)
def test_proof_rejects_a_pod_without_one_successful_first_cycle(proof, case, message):
    """Write no proof unless one live Pod ran a first cycle that wrote to ThingsBoard."""
    module, cluster, root = proof
    if case == "failed-cycle":
        cluster["logs", "pod/ihv-purpleair-sync-abc"] = _cycle_log(result="failure")
    elif case == "no-cycle":
        cluster["logs", "pod/ihv-purpleair-sync-abc"] = json.dumps({"event": "started"})
    elif case in {"dry-run", "no-write"}:
        log = _cycle_log()
        old = '"dryRun": false' if case == "dry-run" else '"thingsboardWritten": 1'
        new = '"dryRun": true' if case == "dry-run" else '"thingsboardWritten": 0'
        cluster["logs", "pod/ihv-purpleair-sync-abc"] = log.replace(old, new, 1)
    elif case == "no-replicas":
        results = json.loads((root / "collector-token-results.json").read_text())
        results[1]["replicas"] = 0
        (root / "collector-token-results.json").write_text(json.dumps(results))
    else:
        pods = [{"metadata": {"name": name}} for name in ("a", "b")]
        cluster["get", "pods", "-l", SELECTOR] = json.dumps({"items": pods})
    with pytest.raises(RuntimeError, match=message):
        module.main(root)
    assert not (root / "collector-proof.json").exists()


def test_import_reads_no_results(tmp_path, monkeypatch):
    """Import the script without reading results or writing files."""
    monkeypatch.chdir(tmp_path)
    spec = importlib.util.spec_from_file_location("collector_proof_no_effects", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert not list(tmp_path.iterdir())
