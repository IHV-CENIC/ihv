"""Exercise containment health diagnostics without SSH or private file reads."""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import runpy
from types import SimpleNamespace

import pytest


ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = {
    "assurance": "security/operations/credential_containment/assurance/check-health.py",
    "final": "security/operations/credential_containment/final-health.py",
}
CASES = ["success", "ssh", "unhealthy", "missing", "malformed"] + [
    f"{location}-{index}" for location in ("diff", "error") for index in range(6)
]


def _run_health(monkeypatch, name, case):
    """Capture command, file, output, and failure order with synthetic credentials."""
    trace = []
    tokens = [f"synthetic-token-{i}" for i in range(6)]
    plan = {
        "api_key": tokens[0],
        "devices": [{"before": {"credentialsId": tokens[4]}, "new_token": tokens[5]}],
    }
    prefix = "tmp/task-credential-containment/"
    files = {
        prefix + "device-token-plan.secret.json": json.dumps(plan),
        prefix + "replacement-password.secret": tokens[1],
        prefix + "replacement-key.secret": tokens[2],
        "tmp/task-packet-permanent/verification-key.secret": tokens[3],
        prefix + "archive-rotation-error.secret.txt": (
            tokens[int(case.split("-")[1])] if case.startswith("error-") else "clean error"
        ),
    }
    services = [
        {"Service": service, "State": "running", "Health": "healthy", "Ignored": "field"}
        for service in (
            "postgres",
            "chirpstack-local-replay",
            "unrelated",
            "chirpstack-local-archive",
        )
    ]
    if case == "unhealthy":
        services[-1]["Health"] = "unhealthy"
    elif case == "missing":
        services = [s for s in services if s["Service"] != "chirpstack-local-replay"]

    def run(command, **kwargs):
        trace.append(("ssh", command, kwargs))
        return SimpleNamespace(
            returncode=1 if case == "ssh" else 0,
            stdout="invalid json"
            if case == "malformed"
            else "\n".join(map(json.dumps, services)),
        )

    def diff(command, **kwargs):
        trace.append(("diff", command, kwargs))
        return tokens[int(case.split("-")[1])] if case.startswith("diff-") else "clean diff"

    def read(path, *args, **kwargs):
        trace.append(("read", str(path)))
        return files[str(path)]

    def write(path, text, *args, **kwargs):
        trace.append(("write", str(path), text))
        return len(text)

    monkeypatch.setattr("subprocess.run", run)
    monkeypatch.setattr("subprocess.check_output", diff)
    monkeypatch.setattr(Path, "read_text", read)
    monkeypatch.setattr(Path, "write_text", write)
    output = StringIO()
    error = None
    with redirect_stdout(output):
        try:
            runpy.run_path(str(ROOT / SCRIPTS[name]), run_name="__main__")
        except (AssertionError, json.JSONDecodeError) as exc:
            error = (type(exc).__name__, str(exc))
    return trace, output.getvalue(), error


@pytest.mark.parametrize("name", SCRIPTS)
@pytest.mark.parametrize("case", CASES)
def test_health_assurance_keeps_proof_and_credential_check_order(monkeypatch, name, case):
    """Keep early health failures distinct from failures after the health report is emitted."""
    trace, output, error = _run_health(monkeypatch, name, case)
    assert (error is None) == (case == "success")
    early = case in {"ssh", "unhealthy", "missing", "malformed"}
    writes = [item for item in trace if item[0] == "write"]
    assert bool(output) == (not early)
    assert len(writes) == (0 if early else 1)
    assert trace[0][2] == {"capture_output": True, "text": True, "timeout": 30}
    if not early:
        destination = "assurance/health.json" if name == "assurance" else "final-health.json"
        assert writes[0][1] == "tmp/task-credential-containment/" + destination
        proof = json.loads(writes[0][2])
        assert [item["Service"] for item in proof] == [
            "postgres",
            "chirpstack-local-replay",
            "chirpstack-local-archive",
        ]
        assert all(set(item) == {"Service", "State", "Health"} for item in proof)
        assert output.startswith(writes[0][2])
        assert (
            "no matched credential values" in output
            if case == "success"
            else "no matched" not in output
        )
    error_reads = [
        item for item in trace if item[0] == "read" and item[1].endswith("error.secret.txt")
    ]
    assert bool(error_reads) == (case == "success" or case.startswith("error-"))
