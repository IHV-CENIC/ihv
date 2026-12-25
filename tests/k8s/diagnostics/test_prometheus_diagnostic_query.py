"""Check diagnostic query selection and failure behavior without a live server."""

from io import BytesIO
import json
from pathlib import Path
import shutil
from string import Template
import subprocess
import sys
import tomllib
from urllib.parse import parse_qs, urlsplit

import pytest

from k8s.diagnostics import prometheus_query


@pytest.mark.parametrize("range_args", [[], ["--start", "100", "--end", "200", "--step", "5"]])
def test_query_saves_response(tmp_path: Path, monkeypatch, range_args: list[str]) -> None:
    """Preserve the expression and choose the requested API without fixed output paths."""
    payload = {"status": "success", "data": {"resultType": "vector", "result": []}}
    calls = []

    def request(url: str, *, timeout: int) -> BytesIO:
        calls.append((urlsplit(url), timeout))
        return BytesIO(json.dumps(payload).encode())

    monkeypatch.setattr(prometheus_query, "urlopen", request)
    output = tmp_path / "reports" / "query.json"
    expression = 'up{namespace="example"} + 1'
    assert (
        prometheus_query.main(
            ["--url", "http://localhost:9090/", "--query", expression, "--output", str(output)]
            + range_args
        )
        == 0
    )
    url, timeout = calls[0]
    assert url.netloc == "localhost:9090"
    assert url.path == ("/api/v1/query_range" if range_args else "/api/v1/query")
    parameters = {"query": [expression]}
    if range_args:
        parameters.update(start=["100"], end=["200"], step=["5"])
    assert parse_qs(url.query) == parameters
    assert timeout == 60
    assert json.loads(output.read_text()) == payload


@pytest.mark.parametrize(
    "extra",
    [["--start", "100"], ["--param", "selector=x"], ["--timeout", "0"]],
    ids=["start-only", "param", "zero-timeout"],
)
def test_invalid_query_options_send_no_request(tmp_path: Path, monkeypatch, extra) -> None:
    """Reject a partial range or a query-set value before any request or output change."""

    def unexpected_request(*args, **kwargs):
        pytest.fail("invalid options must not contact Prometheus")

    monkeypatch.setattr(prometheus_query, "urlopen", unexpected_request)
    output = tmp_path / "query.json"
    with pytest.raises(SystemExit) as error:
        prometheus_query.main(["--query", "up", "--output", str(output), *extra])
    assert error.value.code == 2
    assert not output.exists()


def test_since_with_one_query_reads_a_range(tmp_path: Path, monkeypatch) -> None:
    """``--since`` gives one expression a range that ends at the current second."""
    monkeypatch.setattr(prometheus_query.time, "time", lambda: 10_000.5)
    calls = _recording(monkeypatch, {"status": "success", "data": {"result": []}})
    output = tmp_path / "query.json"
    arguments = ["--query", "up", "--since", "1m30s", "--step", "0.5", "--output", str(output)]
    assert prometheus_query.main(arguments) == 0
    assert calls[0].path == "/api/v1/query_range"
    query = parse_qs(calls[0].query)
    assert (query["start"], query["end"], query["step"]) == (["9910"], ["10000"], ["0.5"])


@pytest.mark.parametrize(
    ("text", "expected"),
    [("300", 300), ("0.5", 0.5), ("5m", 300), ("1m30s", 90), ("1d2h", 93_600), ("500ms", 0.5)],
)
def test_seconds_reads_prometheus_steps_and_durations(text: str, expected: float) -> None:
    """Each form that Prometheus accepts as a step gives its length in seconds."""
    assert prometheus_query.seconds(text) == expected


@pytest.mark.parametrize("text", ["", "0", "0s", "-1", "5x", "1s1h", "inf", "nan"])
def test_seconds_rejects_empty_and_invalid_lengths(text: str) -> None:
    """A zero, negative, infinite, or malformed length is not a duration."""
    with pytest.raises(ValueError, match="invalid duration"):
        prometheus_query.seconds(text)


def test_api_error_preserves_existing_report(tmp_path: Path, monkeypatch) -> None:
    """An unsuccessful API response must not replace historical evidence."""
    monkeypatch.setattr(
        prometheus_query,
        "urlopen",
        lambda *args, **kwargs: BytesIO(b'{"status":"error","error":"bad query"}'),
    )
    output = tmp_path / "query.json"
    output.write_text("previous report")
    with pytest.raises(ValueError, match="did not return success"):
        prometheus_query.main(["--query", "up", "--output", str(output)])
    assert output.read_text() == "previous report"


def _recording(monkeypatch, payload: dict) -> list:
    calls: list = []

    def request(url: str, *, timeout: int) -> BytesIO:
        calls.append(urlsplit(url))
        return BytesIO(json.dumps(payload).encode())

    monkeypatch.setattr(prometheus_query, "urlopen", request)
    return calls


QUERY_SET = """
description = "Example set."
episodes_above = 0.5

[parameters]
window = "1h"

[queries]
usage = 'max(usage{$selector}[$window])'
limit = 'max(limit{$selector})'
"""


def test_query_set_fills_placeholders_and_saves_one_report(
    tmp_path: Path, monkeypatch
) -> None:
    """A query-set report names each filled expression with its own result."""
    query_set = tmp_path / "example.toml"
    query_set.write_text(QUERY_SET)
    data = {"resultType": "vector", "result": []}
    calls = _recording(monkeypatch, {"status": "success", "data": data})
    output = tmp_path / "report.json"
    arguments = ["--query-set", str(query_set), "--param", 'selector=pod="a"']
    arguments += ["--param", "window=6h", "--time", "100", "--output", str(output)]
    assert prometheus_query.main(arguments) == 0

    sent = {parse_qs(url.query)["query"][0]: parse_qs(url.query) for url in calls}
    assert set(sent) == {'max(usage{pod="a"}[6h])', 'max(limit{pod="a"})'}
    assert all(url.path == "/api/v1/query" for url in calls)
    assert all(query["time"] == ["100"] for query in sent.values())
    report = json.loads(output.read_text())
    assert report["query_set"] == "example"
    assert report["parameters"] == {"window": "6h", "selector": 'pod="a"'}
    assert report["results"] == {"usage": data, "limit": data}
    assert "episodes" not in report


@pytest.mark.parametrize(
    "extra",
    [
        [],
        ["--param", 'selector=pod="a"', "--param", "windw=6h"],
        ["--param", "selector"],
        ["--param", 'selector=pod="a"', "--since", "1h", "--start", "1", "--end", "2"],
        ["--param", 'selector=pod="a"', "--since", "1h", "--time", "100"],
        ["--param", 'selector=pod="a"', "--since", "0h"],
    ],
    ids=["missing", "unknown", "malformed", "since-and-start", "range-and-time", "zero-since"],
)
def test_invalid_query_set_options_send_no_request(tmp_path: Path, monkeypatch, extra) -> None:
    """Each option or placeholder error stops the command before Prometheus or the report."""

    def unexpected_request(*args, **kwargs):
        pytest.fail("invalid options must not contact Prometheus")

    monkeypatch.setattr(prometheus_query, "urlopen", unexpected_request)
    query_set = tmp_path / "example.toml"
    query_set.write_text(QUERY_SET)
    output = tmp_path / "report.json"
    with pytest.raises(SystemExit) as error:
        prometheus_query.main(["--query-set", str(query_set), "--output", str(output), *extra])
    assert error.value.code == 2
    assert not output.exists()


@pytest.mark.parametrize(
    "text",
    [
        'description = "No queries."',
        "[queries]",
        "[queries]\nusage = 1",
        '[fragments]\nusage = 1\n[queries]\nratio = "$usage"',
    ],
    ids=["no-table", "empty-table", "not-a-string", "bad-fragment"],
)
def test_query_set_without_string_queries_sends_no_request(
    tmp_path: Path, monkeypatch, text: str
) -> None:
    """Require a table of string queries and validate any fragments before use."""
    monkeypatch.setattr(prometheus_query, "urlopen", lambda *a, **k: pytest.fail("no request"))
    query_set = tmp_path / "example.toml"
    query_set.write_text(text)
    output = tmp_path / "report.json"
    with pytest.raises(SystemExit) as error:
        prometheus_query.main(["--query-set", str(query_set), "--output", str(output)])
    assert error.value.code == 2
    assert not output.exists()


def test_since_reads_a_range_that_ends_now(tmp_path: Path, monkeypatch) -> None:
    """``--since`` asks for the given duration up to the current second, with episodes."""
    query_set = tmp_path / "example.toml"
    query_set.write_text(QUERY_SET)
    monkeypatch.setattr(prometheus_query.time, "time", lambda: 10_000.5)
    series = {"metric": {"pod": "a"}, "values": [[9_400, "0.6"], [9_700, "0.2"]]}
    data = {"resultType": "matrix", "result": [series]}
    calls = _recording(monkeypatch, {"status": "success", "data": data})
    output = tmp_path / "report.json"
    arguments = ["--query-set", str(query_set), "--param", 'selector=pod="a"']
    arguments += ["--since", "1h", "--step", "5m", "--output", str(output)]
    assert prometheus_query.main(arguments) == 0

    assert all(url.path == "/api/v1/query_range" for url in calls)
    query = parse_qs(calls[0].query)
    assert (query["start"], query["end"], query["step"]) == (["6400"], ["10000"], ["5m"])
    report = json.loads(output.read_text())
    assert report["episodes"]["usage"] == [
        {
            "metric": {"pod": "a"},
            "episodes": [
                {
                    "first": "1970-01-01T02:36:40+00:00",
                    "last": "1970-01-01T02:36:40+00:00",
                    "minutes": 5.0,
                    "peak": 0.6,
                }
            ],
        }
    ]


def test_episodes_split_on_low_samples_and_gaps() -> None:
    """A run ends at a sample below the threshold or at a gap longer than one step."""
    values = [[0, "0.8"], [60, "0.9"], [120, "0.1"], [180, "0.7"], [360, "0.75"], [420, "NaN"]]
    runs = prometheus_query.episodes(values, 0.7, 60)
    assert [(run["first"][11:19], run["minutes"], run["peak"]) for run in runs] == [
        ("00:00:00", 2.0, 0.9),
        ("00:03:00", 1.0, 0.7),
        ("00:06:00", 1.0, 0.75),
    ]


def test_failed_query_in_a_set_preserves_existing_report(tmp_path: Path, monkeypatch) -> None:
    """One failed expression leaves the earlier report in place."""
    query_set = tmp_path / "example.toml"
    query_set.write_text(QUERY_SET)
    responses = iter([b'{"status":"success","data":{"result":[]}}', b'{"status":"error"}'])
    monkeypatch.setattr(prometheus_query, "urlopen", lambda *a, **k: BytesIO(next(responses)))
    output = tmp_path / "report.json"
    output.write_text("previous report")
    with pytest.raises(ValueError, match="did not return success"):
        prometheus_query.main(
            ["--query-set", str(query_set), "--param", "selector=x", "--output", str(output)]
        )
    assert output.read_text() == "previous report"


@pytest.mark.parametrize(
    "path", sorted(prometheus_query.QUERY_SETS.glob("*.toml")), ids=lambda path: path.stem
)
def test_each_shipped_query_set_is_valid_promql(path: Path, tmp_path: Path) -> None:
    """Every shipped set describes itself, fills each placeholder, and parses in promtool."""
    promtool = shutil.which("promtool")
    assert promtool is not None, "promtool is required to parse the shipped query sets"
    loaded = prometheus_query.load_query_set(str(path), _sample_values(path))
    assert loaded.description
    # promtool parses a rule expression only inside a rules file.
    rules = [
        {"record": f"ihv_query_set:{name}", "expr": expression}
        for name, expression in loaded.queries.items()
    ]
    rules_file = tmp_path / "rules.yaml"
    rules_file.write_text(json.dumps({"groups": [{"name": path.stem, "rules": rules}]}))
    result = subprocess.run(
        [promtool, "check", "rules", str(rules_file)],
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def _sample_values(path: Path) -> list[str]:
    """Return a ``NAME=VALUE`` item for each placeholder that the set gives no default."""
    spec = tomllib.loads(path.read_text())
    fragments = spec.get("fragments", {})
    names = {
        name
        for text in [*spec["queries"].values(), *fragments.values()]
        for name in Template(text).get_identifiers()
    } - fragments.keys()
    samples = {"selector": 'namespace="example"'}
    return [
        f"{name}={samples.get(name, 'example')}"
        for name in sorted(names - set(spec.get("parameters", {})))
    ]


VECTOR = {
    "status": "success",
    "data": {
        "resultType": "vector",
        "result": [
            {
                "metric": {"__name__": "ALERTS", "namespace": "ihv-cenic", "alertname": "X"},
                "value": [1.5, "1"],
            },
            {"metric": {}, "value": [1.5, "3"]},
        ],
    },
}
REPLICA = "http://prometheus-k8s-0.prometheus-operated.monitoring.svc:9090"


def test_output_dash_prints_the_report_and_writes_no_file(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    """A dash as the output prints only the JSON report, so a pipe can read it."""
    _recording(monkeypatch, VECTOR)
    monkeypatch.chdir(tmp_path)
    assert prometheus_query.main(["--query", "ALERTS", "--output", "-"]) == 0
    assert json.loads(capsys.readouterr().out) == VECTOR
    assert list(tmp_path.iterdir()) == []


def test_table_prints_one_line_for_each_series(monkeypatch, capsys) -> None:
    """The table gives the name, the sorted labels, and the value of each series."""
    _recording(monkeypatch, VECTOR)
    assert (
        prometheus_query.main(["--query", "ALERTS", "--output", "-", "--format", "table"]) == 0
    )
    assert capsys.readouterr().out.splitlines() == [
        'ALERTS{alertname="X",namespace="ihv-cenic"} 1',
        "{} 3",
    ]


def test_table_sums_up_each_range_series(monkeypatch, capsys) -> None:
    """A range series gives its sample count, its last value, and its largest number."""
    # NaN comes first: max() keeps a first NaN, because no number compares greater.
    values = [[1, "NaN"], [2, "2"], [3, "5"], [4, "4"]]
    matrix = {
        "status": "success",
        "data": {
            "resultType": "matrix",
            "result": [{"metric": {"pod": "a"}, "values": values}],
        },
    }
    _recording(monkeypatch, matrix)
    arguments = ["--query", "up", "--since", "1h", "--output", "-", "--format", "table"]
    assert prometheus_query.main(arguments) == 0
    assert capsys.readouterr().out.splitlines() == ['{pod="a"} samples=4 last=4 max=5']


def test_table_of_a_scalar_prints_its_value(monkeypatch, capsys) -> None:
    """A scalar result prints its value only."""
    _recording(
        monkeypatch,
        {"status": "success", "data": {"resultType": "scalar", "result": [1, "7"]}},
    )
    assert prometheus_query.main(["--query", "7", "--output", "-", "--format", "table"]) == 0
    assert capsys.readouterr().out == "7\n"


def test_table_of_a_query_set_heads_each_query(tmp_path: Path, monkeypatch) -> None:
    """A query set gives a heading for each query, and a file gets the same text."""
    query_set = tmp_path / "example.toml"
    query_set.write_text(QUERY_SET)
    _recording(monkeypatch, VECTOR)
    output = tmp_path / "reports" / "table.txt"
    arguments = ["--query-set", str(query_set), "--param", "selector=x", "--format", "table"]
    assert prometheus_query.main([*arguments, "--output", str(output)]) == 0
    body = ['ALERTS{alertname="X",namespace="ihv-cenic"} 1', "{} 3"]
    assert output.read_text().splitlines() == ["# usage", *body, "# limit", *body]


def _exec_calls(monkeypatch, payload: dict) -> list:
    calls: list = []

    def run(*args: str, **options) -> str:
        calls.append((args, options))
        return json.dumps(payload)

    monkeypatch.setattr(prometheus_query.kubectl, "run", run)
    monkeypatch.setattr(
        prometheus_query, "urlopen", lambda *a, **k: pytest.fail("no direct request")
    )
    return calls


def test_via_pod_sends_the_request_from_the_pod(monkeypatch, capsys) -> None:
    """The Pod runs the fetch program with the full URL, and the report keeps its answer."""
    calls = _exec_calls(monkeypatch, VECTOR)
    target = "ihv-cenic/deploy/map-sensor-ingestion:api"
    arguments = ["--query", "up", "--url", REPLICA, "--via-pod", target, "--output", "-"]
    assert prometheus_query.main([*arguments, "--timeout", "20"]) == 0
    assert json.loads(capsys.readouterr().out) == VECTOR
    ((args, options),) = calls
    assert args[:8] == (
        "exec",
        "-i",
        "deploy/map-sensor-ingestion",
        "-c",
        "api",
        "--",
        "python3",
        "-",
    )
    address = urlsplit(args[8])
    assert (address.netloc, address.path) == (urlsplit(REPLICA).netloc, "/api/v1/query")
    assert parse_qs(address.query) == {"query": ["up"]}
    assert args[9:] == ("20",)
    assert options == {
        "namespace": "ihv-cenic",
        "timeout": 20 + prometheus_query.EXEC_MARGIN_SECONDS,
        "input_text": prometheus_query.FETCH_PROGRAM,
    }


def test_via_pod_sends_each_query_of_a_set_from_the_pod(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    """Each expression of a query set goes through the Pod, and none goes to the URL."""
    query_set = tmp_path / "example.toml"
    query_set.write_text(QUERY_SET)
    calls = _exec_calls(monkeypatch, VECTOR)
    arguments = ["--query-set", str(query_set), "--param", "selector=x"]
    assert prometheus_query.main([*arguments, "--via-pod", "ns/web-0", "--output", "-"]) == 0
    assert set(json.loads(capsys.readouterr().out)["results"]) == {"usage", "limit"}
    assert [parse_qs(urlsplit(args[6]).query)["query"] for args, _ in calls] == [
        ["max(usage{x}[1h])"],
        ["max(limit{x})"],
    ]


def test_via_pod_without_a_container_uses_the_default_container(monkeypatch) -> None:
    """A target without a container gives ``kubectl exec`` no ``-c`` option."""
    calls = _exec_calls(monkeypatch, VECTOR)
    output = ["--output", "-"]
    assert prometheus_query.main(["--query", "up", "--via-pod", "ns/web-0", *output]) == 0
    assert calls[0][0][:4] == ("exec", "-i", "web-0", "--")


def test_via_pod_checks_the_answer_of_the_pod(monkeypatch) -> None:
    """An answer from the Pod that is not a success stops the command, as a direct one does."""
    _exec_calls(monkeypatch, {"status": "error"})
    with pytest.raises(ValueError, match="did not return success"):
        prometheus_query.main(["--query", "up", "--via-pod", "ns/web-0", "--output", "-"])


@pytest.mark.parametrize("target", ["web-0", "/web-0", "ns/", "ns/web-0:", "ns/web-0:a:b"])
def test_invalid_pod_target_sends_no_request(target: str, monkeypatch) -> None:
    """A target without a namespace, a Pod, or a whole container name is a usage error."""
    calls = _exec_calls(monkeypatch, VECTOR)
    with pytest.raises(SystemExit) as stopped:
        prometheus_query.main(["--query", "up", "--via-pod", target, "--output", "-"])
    assert stopped.value.code == 2
    assert calls == []


def test_fetch_program_prints_the_body_of_the_url(tmp_path: Path) -> None:
    """The program that the Pod runs prints the body of its URL with the standard library."""
    body = tmp_path / "answer.json"
    body.write_text(json.dumps(VECTOR))
    result = subprocess.run(
        [sys.executable, "-I", "-", body.as_uri(), "5"],
        input=prometheus_query.FETCH_PROGRAM,
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    assert json.loads(result.stdout) == VECTOR


@pytest.mark.parametrize(
    ("name", "items", "query", "text"),
    [
        ("ihv_firing_alerts", [], "firing", 'namespace=~"(ihv-cenic|nrp-thingsboard)"'),
        ("container_restarts", [], "restarts", "[24h]"),
        ("job_pods", ["jobs=backup-[0-9]+"], "failed", 'job_name=~"backup-[0-9]+"'),
        ("node_state", ["node=fiona8.ucsc.edu"], "ready", 'node="fiona8.ucsc.edu"'),
    ],
)
def test_read_query_sets_fill_from_defaults_and_values(
    name: str, items: list[str], query: str, text: str
) -> None:
    """The alert and restart sets need no value, and the Job and node sets take theirs."""
    assert text in prometheus_query.load_query_set(name, items).queries[query]


@pytest.mark.parametrize(("name", "missing"), [("job_pods", "jobs"), ("node_state", "node")])
def test_job_and_node_sets_need_their_value(name: str, missing: str) -> None:
    """The Job and node sets stop without the value that selects their objects."""
    with pytest.raises(ValueError, match=f"needs --param {missing}"):
        prometheus_query.load_query_set(name, [])
