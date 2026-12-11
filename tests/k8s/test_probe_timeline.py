"""Exercise bounded diagnostic capture without application requests or state changes."""

import json
from pathlib import Path

import pytest

from k8s.diagnostics import probe_timeline as m


def install_reader(monkeypatch, *, failed=None, empty=None):
    calls = []

    def read(argv):
        args = dict(zip(argv[::2], argv[1::2]))
        name = Path(args["--output"]).stem
        calls.append(args)
        if name == failed:
            raise TimeoutError("private server detail must not enter manifest")
        result = (
            []
            if name == empty
            else [
                {
                    "metric": {
                        "namespace": "ihv-cenic",
                        "pod": "cvat-backend-server-old",
                        "container": "cvat-nginx",
                    },
                    "values": [[1000, "0"], [1030, "1"]],
                }
            ]
        )
        Path(args["--output"]).write_text(
            json.dumps(
                {"status": "success", "data": {"resultType": "matrix", "result": result}}
            )
        )
        return 0

    monkeypatch.setattr(m.prometheus_query, "main", read)
    return calls


def test_capture_keeps_shared_time_window_and_query_provenance(tmp_path, monkeypatch):
    """Run every query over one shared window and record each query text in the manifest."""
    calls = install_reader(monkeypatch)
    output = tmp_path / "capture"
    assert m.main(["--output", str(output), "--end", "2000", "--minutes", "10"]) == 0
    report = json.loads((output / "manifest.json").read_text())
    assert report["collection_complete"] is True
    assert report["cause"] == "undetermined"
    assert report["workload_changes"] is False
    assert len(calls) == len(report["queries"]) >= 6
    assert all(
        c["--start"] == "1400"
        and c["--end"] == "2000"
        and c["--step"] == "30"
        and c["--timeout"] == "20"
        for c in calls
    )
    assert all(q["coverage"] == "present" for q in report["queries"].values())
    assert any("pod_uid" in c["--query"] for c in calls)
    assert all(
        c["--query"] == report["queries"][Path(c["--output"]).stem]["query"] for c in calls
    )


def test_missing_database_metrics_are_not_reported_as_healthy(tmp_path, monkeypatch):
    """Record absent database metrics as a telemetry gap, not as a healthy database."""
    install_reader(monkeypatch, empty="database_errors")
    output = tmp_path / "capture"
    assert m.main(["--output", str(output), "--end", "2000", "--minutes", "10"]) == 0
    report = json.loads((output / "manifest.json").read_text())
    assert report["queries"]["database_errors"]["coverage"] == "absent"
    assert "database_errors" in report["telemetry_gaps"]
    assert report["cause"] == "undetermined"


def test_one_failed_query_keeps_other_evidence_and_returns_failure(tmp_path, monkeypatch):
    """Keep the other query results after one fails, exit 1, and omit the error text."""
    calls = install_reader(monkeypatch, failed="cpu_usage")
    output = tmp_path / "capture"
    assert m.main(["--output", str(output), "--end", "2000", "--minutes", "10"]) == 1
    raw = (output / "manifest.json").read_text()
    report = json.loads(raw)
    assert report["collection_complete"] is False
    assert report["queries"]["cpu_usage"]["error_type"] == "TimeoutError"
    assert len(calls) == len(report["queries"])
    assert "private server detail" not in raw
    assert (output / "probe_failures.json").exists()


@pytest.mark.parametrize("minutes", ["0", "121", "-1"])
def test_invalid_window_performs_no_request_or_write(tmp_path, monkeypatch, minutes):
    """Reject a window outside 1 to 120 minutes before any query or write."""
    calls = install_reader(monkeypatch)
    output = tmp_path / "capture"
    with pytest.raises(SystemExit):
        m.main(["--output", str(output), "--minutes", minutes])
    assert not calls and not output.exists()


def test_existing_capture_cannot_be_overwritten(tmp_path, monkeypatch):
    """Refuse to write over an existing capture and make no query."""
    calls = install_reader(monkeypatch)
    output = tmp_path / "capture"
    output.mkdir()
    (output / "manifest.json").write_text("original evidence")
    with pytest.raises(FileExistsError):
        m.main(["--output", str(output)])
    assert not calls
    assert (output / "manifest.json").read_text() == "original evidence"


@pytest.mark.parametrize(
    "values,coverage", [(["NaN"], "nonfinite"), (["0", "NaN"], "partial")]
)
def test_nonfinite_samples_remain_explicit_telemetry_gaps(
    tmp_path, monkeypatch, values, coverage
):
    """Record NaN samples as nonfinite or partial coverage and list them as gaps."""
    reader = install_reader(monkeypatch)
    original = m.prometheus_query.main

    def read(argv):
        result = original(argv)
        path = Path(argv[argv.index("--output") + 1])
        body = json.loads(path.read_text())
        body["data"]["result"][0]["values"] = [
            [1400 + i * 30, value] for i, value in enumerate(values)
        ]
        path.write_text(json.dumps(body))
        return result

    monkeypatch.setattr(m.prometheus_query, "main", read)
    output = tmp_path / "capture"
    assert m.main(["--output", str(output), "--end", "2000", "--minutes", "10"]) == 0
    report = json.loads((output / "manifest.json").read_text())
    assert all(row["coverage"] == coverage for row in report["queries"].values())
    assert len(report["telemetry_gaps"]) == len(reader)


def test_prometheus_replay_preserves_probe_identity_and_deduplicates_scrapes(tmp_path):
    """Keep probe series per Pod UID, merge duplicate scrapes, and ignore unrelated targets."""
    import shutil
    import subprocess
    import yaml

    promtool = shutil.which("promtool")
    assert promtool is not None, "promtool is required for probe timeline alert replay"
    rules = tmp_path / "rules.yaml"
    rules.write_text(
        yaml.safe_dump(
            {
                "groups": [
                    {
                        "name": "diagnostic",
                        "rules": [
                            {"record": "diag_" + name, "expr": expr}
                            for name, expr in m.queries().items()
                        ],
                    }
                ]
            }
        )
    )
    labels = (
        'namespace="ihv-cenic",pod="cvat-backend-server-old",pod_uid="original",'
        'container="cvat-nginx",probe_type="Readiness"'
    )
    inputs = []
    for instance in ["a", "b"]:
        for result, step in [("failed", 1), ("successful", 2)]:
            inputs.append(
                {
                    "series": (
                        f'prober_probe_total{{{labels},instance="{instance}",'
                        f'result="{result}"}}'
                    ),
                    "values": f"0+{step}x5",
                }
            )
    replacement = labels.replace("original", "replacement")
    unrelated = labels.replace("ihv-cenic", "unrelated")
    inputs.append(
        {
            "series": f'prober_probe_total{{{replacement},result="failed"}}',
            "values": "0+3x5",
        }
    )
    inputs.append(
        {
            "series": f'prober_probe_total{{{unrelated},result="failed"}}',
            "values": "0+99x5",
        }
    )
    checks = []
    for metric, expected in [("diag_probe_failures", 5), ("diag_probe_attempts", 15)]:
        checks.append(
            {
                "expr": metric + '{pod_uid="original"}',
                "eval_time": "150s",
                "exp_samples": [{"labels": metric + "{" + labels + "}", "value": expected}],
            }
        )
    checks.append(
        {
            "expr": 'diag_probe_failures{pod_uid="replacement"}',
            "eval_time": "150s",
            "exp_samples": [
                {
                    "labels": "diag_probe_failures{"
                    + labels.replace("original", "replacement")
                    + "}",
                    "value": 15,
                }
            ],
        }
    )
    inputs.append(
        {
            "series": 'container_cpu_usage_seconds_total{namespace="nrp-thingsboard",'
            'pod="thingsboard-native-kafka-2",container="kafka",image="test"}',
            "values": "0 _ _ _ 120 _ _ _ 240 _ _ _ 360",
        }
    )
    checks.append(
        {
            "expr": 'diag_cpu_usage{pod="thingsboard-native-kafka-2"}',
            "eval_time": "360s",
            "exp_samples": [
                {
                    "labels": 'diag_cpu_usage{namespace="nrp-thingsboard",'
                    'pod="thingsboard-native-kafka-2",container="kafka"}',
                    "value": 1,
                }
            ],
        }
    )
    for metric, value in [("cnpg_last_error", 0), ("cnpg_pg_replication_in_recovery", 1)]:
        inputs.append(
            {
                "series": metric + '{namespace="ihv-cenic",pod="cvat-postgres18-east-1",'
                'service="cvat-postgres-east-metrics"}',
                "values": f"{value}+0x12",
            }
        )
        inputs.append(
            {
                "series": metric + '{namespace="ihv-cenic",pod="cvat-postgres-east-1",'
                'service="unrelated-database"}',
                "values": "99+0x12",
            }
        )
    for name, value in [("database_errors", 0), ("database_recovery", 1)]:
        checks.append(
            {
                "expr": "diag_" + name,
                "eval_time": "150s",
                "exp_samples": [
                    {
                        "labels": "diag_" + name + '{namespace="ihv-cenic",'
                        'pod="cvat-postgres18-east-1"}',
                        "value": value,
                    }
                ],
            }
        )
    fixture = tmp_path / "replay.yaml"
    fixture.write_text(
        yaml.safe_dump(
            {
                "rule_files": [str(rules)],
                "evaluation_interval": "30s",
                "tests": [
                    {"interval": "30s", "input_series": inputs, "promql_expr_test": checks}
                ],
            }
        )
    )
    result = subprocess.run(
        [promtool, "test", "rules", str(fixture)], text=True, capture_output=True, timeout=30
    )
    assert result.returncode == 0, result.stdout + result.stderr
