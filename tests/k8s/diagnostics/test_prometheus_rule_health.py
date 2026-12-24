"""Check rule-group health reports without a live Prometheus server."""

from io import BytesIO
import json
from pathlib import Path

import pytest

from k8s.diagnostics import prometheus_query, prometheus_rule_health


def _rule(name: str, health: str = "ok", error: str = "") -> dict:
    return {"name": name, "health": health, "lastError": error, "state": "inactive"}


GROUPS = [
    {"name": "resources", "file": "a.yaml", "rules": [_rule("Memory"), _rule("CPU")]},
    {"name": "other", "file": "b.yaml", "rules": [_rule("Unrelated", "err", "bad")]},
]


def _serve(monkeypatch, groups: list[dict]) -> None:
    payload = {"status": "success", "data": {"groups": groups}}
    monkeypatch.setattr(
        prometheus_query, "urlopen", lambda *a, **k: BytesIO(json.dumps(payload).encode())
    )


def test_healthy_groups_pass_and_ignore_other_groups(tmp_path: Path, monkeypatch) -> None:
    """Only the named groups count, so an error in another group does not fail the check."""
    _serve(monkeypatch, GROUPS)
    output = tmp_path / "rules.json"
    assert prometheus_rule_health.main(["--group", "resources", "--output", str(output)]) == 0
    report = json.loads(output.read_text())
    assert [group["group"] for group in report["groups"]] == ["resources"]
    assert (report["missing"], report["failing"]) == ([], [])


@pytest.mark.parametrize(
    ("groups", "names", "missing", "failing"),
    [
        (GROUPS, ["resources", "absent"], ["absent"], []),
        (
            [{"name": "resources", "rules": [_rule("Memory", "err", "bad expr")]}],
            ["resources"],
            [],
            [["resources", "Memory"]],
        ),
        (
            [{"name": "resources", "rules": [_rule("Memory", "ok", "timeout")]}],
            ["resources"],
            [],
            [["resources", "Memory"]],
        ),
    ],
    ids=["missing-group", "bad-health", "last-error"],
)
def test_missing_group_or_bad_rule_exits_one(
    tmp_path: Path, monkeypatch, groups, names, missing, failing
) -> None:
    """A named group that is absent, or a rule with an error, makes the check fail."""
    _serve(monkeypatch, groups)
    output = tmp_path / "rules.json"
    arguments = [option for name in names for option in ("--group", name)]
    assert prometheus_rule_health.main([*arguments, "--output", str(output)]) == 1
    report = json.loads(output.read_text())
    assert (report["missing"], report["failing"]) == (missing, failing)


def test_api_error_preserves_existing_report(tmp_path: Path, monkeypatch) -> None:
    """An unsuccessful rules response must not replace an earlier report."""
    monkeypatch.setattr(
        prometheus_query, "urlopen", lambda *a, **k: BytesIO(b'{"status":"error"}')
    )
    output = tmp_path / "rules.json"
    output.write_text("previous report")
    with pytest.raises(ValueError, match="did not return success"):
        prometheus_rule_health.main(["--group", "resources", "--output", str(output)])
    assert output.read_text() == "previous report"


def test_rule_health_reads_through_a_pod_to_standard_output(monkeypatch, capsys) -> None:
    """The Pod sends the rules request, and standard output holds only the JSON report."""
    calls: list = []

    def run(*args: str, **options) -> str:
        calls.append(args)
        return json.dumps({"status": "success", "data": {"groups": GROUPS}})

    monkeypatch.setattr(prometheus_query.kubectl, "run", run)
    monkeypatch.setattr(prometheus_query, "urlopen", lambda *a, **k: pytest.fail("no request"))
    arguments = ["--group", "resources", "--via-pod", "ns/web-0:api", "--output", "-"]
    assert prometheus_rule_health.main(arguments) == 0
    out, err = capsys.readouterr()
    assert json.loads(out)["groups"][0]["group"] == "resources"
    assert "1 groups, 0 missing, 0 failing rules" in err
    assert calls[0][:5] == ("exec", "-i", "web-0", "-c", "api")
    assert calls[0][8].endswith("/api/v1/rules?")
