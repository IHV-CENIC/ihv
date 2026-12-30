"""Exercise bounded scheduler evidence without retaining private native input."""

import copy
import json
import subprocess

import pytest

from k8s.waggle.waggle_scheduler_diagnostics import collect
from tests.support.http_server_support import serving


PRIVATE = "PRIVATE_PAYLOAD_OR_TOKEN"


def test_reader_diagnostic_retains_fixed_fields_without_private_log_text():
    """Keep only the fixed fields of a reader diagnostic, and reject one with free text."""
    line = (
        "2026-11-15T18:00:00Z ERROR: 2026/11/15 18:00:00 "
        "ihv_stream_diagnostics.go:49: [IHV_STREAM_DIAGNOSTIC] phase=read "
        "error_class=scanner_token_limit error_type=*errors.errorString "
        "elapsed_ms=41 headers_ms=20 events=0 bytes=65536\n"
    )
    result = collect(Native(logs=line))
    assert result["reader_diagnostics"] == [
        {
            "timestamp": "2026-11-15T18:00:00Z",
            "error_class": "scanner_token_limit",
            "error_type": "*errors.errorString",
            "elapsed_ms": 41,
            "headers_ms": 20,
            "events": 0,
            "bytes": 65536,
        }
    ]
    assert result["reader_diagnostics_rejected"] == 0
    invalid = line.replace("*errors.errorString", PRIVATE + "/path?token=" + PRIVATE)
    rejected = collect(Native(logs=invalid))
    assert rejected["reader_diagnostics"] == []
    assert rejected["reader_diagnostics_rejected"] == 1
    assert PRIVATE not in json.dumps(rejected)


def test_reader_diagnostic_rejects_embedded_payload_that_looks_like_a_diagnostic():
    """Reject diagnostic text that appears inside an event payload line."""
    diagnostic = (
        "ihv_stream_diagnostics.go:49: [IHV_STREAM_DIAGNOSTIC] phase=read "
        f"error_class=other error_type={PRIVATE} "
        "elapsed_ms=1 headers_ms=0 events=0 bytes=0"
    )
    raw = (
        "2026-11-15T18:00:00Z DEBUG: 2026/11/15 18:00:00 "
        "http.go:160: received event payload " + diagnostic + "\n"
    )
    result = collect(Native(logs=raw))
    assert result["reader_diagnostics"] == []
    assert result["reader_diagnostics_rejected"] == 1
    assert PRIVATE not in json.dumps(result)


@pytest.mark.parametrize("separator", ["\v", "\f", "\x85", "\u2028", "\u2029", "\r"])
def test_reader_diagnostic_rejects_payload_line_separators(separator):
    """Reject a diagnostic forged after any line separator inside a payload line."""
    forged = (
        "2026-11-15T18:00:00Z ERROR: 2026/11/15 18:00:00 "
        "ihv_stream_diagnostics.go:49: [IHV_STREAM_DIAGNOSTIC] phase=read "
        f"error_class=other error_type={PRIVATE} "
        "elapsed_ms=1 headers_ms=0 events=0 bytes=0"
    )
    raw = (
        "2026-11-15T18:00:00Z DEBUG: 2026/11/15 18:00:00 "
        "http.go:160: received event payload " + separator + forged + "\n"
    )
    result = collect(Native(logs=raw))
    assert result["reader_diagnostics"] == []
    assert result["reader_diagnostics_rejected"] == 1
    assert PRIVATE not in json.dumps(result)


def test_reader_diagnostic_rejects_unrecognized_classes_and_impossible_timing():
    """Reject a diagnostic with an unknown error class or headers time over elapsed time."""
    prefix = (
        "2026-11-15T18:00:00Z ERROR: 2026/11/15 18:00:00 "
        "ihv_stream_diagnostics.go:49: "
        "[IHV_STREAM_DIAGNOSTIC] phase=read "
    )
    raw = (
        prefix + f"error_class={PRIVATE} error_type=custom.Error "
        "elapsed_ms=1 headers_ms=0 events=0 bytes=0\n"
        + prefix
        + "error_class=other error_type=custom.Error "
        "elapsed_ms=1 headers_ms=2 events=0 bytes=0\n"
    )
    result = collect(Native(logs=raw))
    assert result["reader_diagnostics"] == []
    assert result["reader_diagnostics_rejected"] == 2
    assert PRIVATE not in json.dumps(result)


def test_retrospective_capture_distinguishes_masked_reader_errors_and_goal_streams():
    """Read the requested lookback and classify goal streams, masked errors, and deadlines."""
    native = Native(
        logs=(
            "2026-11-15T17:55:08Z ERROR: http.go:185: Failed to subscribe "
            f'"api/v1/goals/{PRIVATE}/stream?token={PRIVATE}": '
            "Streaming encountered EOF or an error and considered as closed\n"
            "2026-11-15T17:55:13Z INFO: Retrying to connect to "
            f'"{PRIVATE}" in 5 seconds...\n'
            "2026-11-15T17:56:08Z ERROR: http.go:185: Failed to subscribe "
            f'"{PRIVATE}": context deadline exceeded\n'
        )
    )
    result = collect(native, since_minutes=1440)
    assert result["capture_complete"]
    assert result["log_scope"]["since_minutes"] == 1440
    log_call = next(args for args, _ in native.calls if args[0] == "logs")
    assert "--since=1440m" in log_call
    assert "--tail=1000" in log_call
    assert result["error_counts"]["subscription_error"] == 2
    assert result["stream_events"][0]["target_class"] == "goals_stream"
    assert result["stream_events"][0]["failure_class"] == "stream_read_error_masked"
    assert result["stream_events"][1]["failure_class"] == "deadline"
    assert result["retry_notice_count"] == 1
    assert PRIVATE not in json.dumps(result)


@pytest.mark.parametrize("since_minutes", [0, -1, 1441, True, 1.5])
def test_invalid_retrospective_window_fails_before_native_access(since_minutes):
    """Reject a lookback that is not 1 to 1440 whole minutes before any native call."""
    native = Native()
    with pytest.raises(ValueError, match="lookback"):
        collect(native, since_minutes=since_minutes)
    assert native.calls == []


def test_connect_failure_retains_only_a_fixed_class_and_line_hash():
    """Keep a dial failure as fixed connect and target classes with no private text."""
    native = Native(
        logs="2026-11-15T17:56:08Z ERROR: http.go:185: Failed to subscribe "
        f'"api/v1/goals/{PRIVATE}/stream": Get "https://{PRIVATE}": '
        f"dial tcp {PRIVATE}: network is unreachable\n"
    )
    result = collect(native)
    event = result["stream_events"][0]
    assert event["failure_class"] == "connect"
    assert event["target_class"] == "goals_stream"
    assert result["error_counts"]["subscription_error"] == 1
    assert "subscription_eof" not in result["error_counts"]
    assert PRIVATE not in json.dumps(result)


def test_dns_failure_is_more_specific_than_its_dial_tcp_wrapper():
    """Classify a host lookup failure as dns even when dial tcp wraps it."""
    result = collect(
        Native(
            logs="2026-11-15T17:56:08Z ERROR: http.go:185: Failed to subscribe "
            f'"{PRIVATE}": dial tcp: lookup {PRIVATE}: no such host\n'
        )
    )
    assert result["stream_events"][0]["failure_class"] == "dns"
    assert PRIVATE not in json.dumps(result)


def pod(name, uid):
    return {
        "metadata": {"name": name, "uid": uid},
        "spec": {
            "nodeName": "synthetic-node",
            "containers": [{"env": [{"name": "TOKEN", "value": PRIVATE}]}],
        },
        "status": {
            "containerStatuses": [
                {
                    "containerID": "containerd://" + uid,
                    "imageID": "registry/synthetic@sha256:" + "a" * 64,
                    "ready": True,
                    "restartCount": 0,
                }
            ]
        },
    }


PODS = [
    pod("wes-plugin-scheduler-a", "scheduler"),
    pod("wes-sciencerule-checker-a", "checker"),
    pod("wes-node-influxdb-0", "database"),
    pod("wes-node-influxdb-loader-a", "loader"),
    pod("wes-rabbitmq-0", "broker"),
]


class Native:
    """Supply synthetic responses at the same command interface as the SSH adapter."""

    def __init__(self, *, failed=None, drift=False, logs=None):
        self.calls = []
        self.failed = failed
        self.drift = drift
        self.pod_reads = 0
        self.logs = logs or (
            "2026-11-14T18:23:23.202348242Z ERROR: http.go:185: Failed to subscribe "
            f'"https://user:{PRIVATE}@example.test/stream?token={PRIVATE}": '
            f"Streaming encountered EOF or an error and considered as closed {PRIVATE}\n"
            "2026-11-14T18:23:24Z ERROR: Failed to evaluate a rule\n"
        )

    def __call__(self, args, timeout):
        self.calls.append((args, timeout))
        assert timeout > 0
        assert args[0] in {"get", "logs", "exec"}
        if args[0] == self.failed:
            raise subprocess.TimeoutExpired(PRIVATE, timeout, output=PRIVATE)
        if args[:2] == ["get", "pods"]:
            self.pod_reads += 1
            pods = copy.deepcopy(PODS)
            if self.drift and self.pod_reads == 2:
                pods[0]["metadata"]["uid"] = "replacement"
            return json.dumps({"items": pods})
        if args[:2] == ["get", "--raw"]:
            return json.dumps({"items": PODS})
        if args[0] == "logs":
            return self.logs
        if "rabbitmqctl" in args:
            return json.dumps(
                [
                    {
                        "name": "influx-messages",
                        "messages_ready": 0,
                        "messages_unacknowledged": 7,
                        "consumers": 1,
                        "private": PRIVATE,
                    }
                ]
            )
        if "cat" in args:
            return "100\n200\n4294967296\nlow 0\nhigh 0\nmax 0\noom 0\noom_kill 0\n"
        if "python3" in args:
            return json.dumps(
                {
                    "health_status": 200,
                    "query_status": 200,
                    "query_bytes": 1000,
                    "query_has_data": True,
                }
            )
        raise AssertionError(args)


def test_complete_capture_retains_context_but_no_payloads_or_credentials():
    """Keep runtime, stream, queue, and memory context but no payload, URL, or secret."""
    native = Native()
    result = collect(native)
    assert result["capture_complete"]
    assert result["identities_stable"]
    assert result["roles"]["scheduler"]["instances"][0]["uid"] == "scheduler"
    assert result["roles"]["scheduler"]["runtime_uids"] == ["scheduler"]
    assert result["stream_events"][0]["timestamp"] == "2026-11-14T18:23:23.202348242Z"
    assert result["stream_events"][0]["target_class"] == "https_stream"
    assert result["stream_events"][0]["source_location"] == "http.go:185"
    assert result["error_counts"]["subscription_eof"] == 1
    assert result["error_counts"]["rule_evaluation"] == 1
    assert result["queue"]["messages_unacknowledged"] == 7
    assert result["database_memory"]["peak_bytes"] == 200
    assert result["configured_query"]["query_has_data"]
    serialized = json.dumps(result)
    assert PRIVATE not in serialized
    assert "example.test" not in serialized
    assert "Failed to subscribe" not in serialized
    assert all(call[1] <= 45 for call in native.calls)


def test_failed_log_read_is_explicit_partial_capture_not_healthy():
    """Mark a failed log read as a partial capture with no error counts, not as healthy."""
    result = collect(Native(failed="logs"))
    assert not result["capture_complete"]
    assert result["failures"] == [{"check": "scheduler_logs", "reason": "deadline"}]
    assert result["configured_query"]["query_status"] == 200
    assert result["error_counts"] is None
    assert PRIVATE not in json.dumps(result)


def test_runtime_identity_drift_invalidates_complete_capture():
    """Mark a capture incomplete when a Pod UID changes during the capture."""
    result = collect(Native(drift=True))
    assert not result["capture_complete"]
    assert not result["identities_stable"]


def test_empty_runtime_cannot_qualify_presence():
    """Fail runtime presence when the node's running Pod list is empty."""
    native = Native()

    def run(args, timeout):
        if args[:2] == ["get", "--raw"]:
            return '{"items":[]}'
        return native(args, timeout)

    result = collect(run)
    assert not result["capture_complete"]
    assert any(f["check"] == "runtime_presence" for f in result["failures"])


def test_malformed_native_response_returns_value_free_partial_evidence():
    """Mark an unreadable memory response invalid and keep none of its text."""
    native = Native()

    def run(args, timeout):
        if "cat" in args:
            return PRIVATE
        return native(args, timeout)

    result = collect(run)
    assert not result["capture_complete"]
    assert {"check": "database_memory", "reason": "invalid_response"} in result["failures"]
    assert PRIVATE not in json.dumps(result)


def test_no_event_does_not_claim_continuous_health():
    """Report a quiet log tail as a bounded sample, never as continuous health."""
    result = collect(Native(logs="2026-11-14T18:23:24Z INFO: normal operation\n"))
    assert result["capture_complete"]
    assert result["stream_events"] == []
    assert result["log_scope"]["tail_lines"] == 1000
    assert result["log_scope"]["continuous_observation"] is False


def test_missing_queue_is_partial_evidence_not_an_uncaught_failure():
    """Record a missing queue as an invalid queue response, not an uncaught error."""
    native = Native()

    def run(args, timeout):
        if "rabbitmqctl" in args:
            return "[]"
        return native(args, timeout)

    result = collect(run)
    assert not result["capture_complete"]
    assert {"check": "queue", "reason": "invalid_response"} in result["failures"]


def test_invalid_query_status_cannot_leak_unexpected_text():
    """Mark non-integer query statuses incomplete and keep none of their text."""
    native = Native()

    def run(args, timeout):
        if "python3" in args:
            return json.dumps({"health_status": PRIVATE, "query_status": PRIVATE})
        return native(args, timeout)

    result = collect(run)
    assert not result["capture_complete"]
    assert PRIVATE not in json.dumps(result)


def test_unreachable_dependency_is_explicitly_incomplete():
    """Record null query statuses as an unreachable dependency and an incomplete capture."""
    native = Native()

    def run(args, timeout):
        if "python3" in args:
            return '{"health_status":null,"query_status":null}'
        return native(args, timeout)

    result = collect(run)
    assert not result["capture_complete"]
    assert {"check": "configured_query", "reason": "dependency_unreachable"} in result[
        "failures"
    ]


def test_malformed_initial_pods_produce_incomplete_capture():
    """Stop with an invalid pods failure when the first Pod listing is malformed."""

    def run(args, timeout):
        return '{"items":[{"metadata":{"name":"wes-plugin-scheduler-a","uid":"a"}}]}'

    result = collect(run)
    assert not result["capture_complete"]
    assert result["failures"] == [{"check": "pods", "reason": "invalid_response"}]


def test_adapter_process_failure_does_not_retain_private_stderr():
    """Record an adapter error as a failed pods request and keep none of its output."""

    def run(args, timeout):
        raise subprocess.CalledProcessError(1, PRIVATE, output=PRIVATE, stderr=PRIVATE)

    result = collect(run)
    assert not result["capture_complete"]
    assert result["failures"] == [{"check": "pods", "reason": "request_failed"}]
    assert PRIVATE not in json.dumps(result)


def test_native_query_worker_uses_configured_credential_without_returning_values():
    """Send the set query token, and report only statuses and a data flag, no values."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    import os
    import sys
    from k8s.waggle.waggle_scheduler_diagnostics import QUERY_CODE

    calls = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            calls.append((self.path, self.headers.get("Authorization"), None))
            raw = b'{"status":"pass"}'
            self.send_response(200)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_POST(self):
            query = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            calls.append((self.path, self.headers.get("Authorization"), query))
            raw = ("result,table,_value\n,result," + PRIVATE + "\n").encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    with serving(ThreadingHTTPServer(("127.0.0.1", 0), Handler)) as server:
        result = subprocess.run(
            [sys.executable, "-c", QUERY_CODE],
            capture_output=True,
            text=True,
            timeout=3,
            env={
                **os.environ,
                "NODE_INFLUXDB_URL": f"http://127.0.0.1:{server.server_port}",
                "NODE_INFLUXDB_QUERY_TOKEN": PRIVATE,
            },
        )
        assert result.returncode == 0
        output = json.loads(result.stdout)
        assert output["health_status"] == output["query_status"] == 200
        assert output["query_has_data"]
        assert PRIVATE not in result.stdout + result.stderr
        assert all(c[1] == "Token " + PRIVATE for c in calls)
        assert calls[1][2]["query"].endswith("|> group() |> limit(n:1)")


def test_unscheduled_scheduler_returns_partial_context():
    """Mark an unscheduled scheduler Pod as a runtime failure and keep the other context."""
    native = Native()

    def run(args, timeout):
        if args[:2] == ["get", "pods"]:
            items = copy.deepcopy(PODS)
            items[0]["spec"].pop("nodeName")
            return json.dumps({"items": items})
        return native(args, timeout)

    result = collect(run)
    assert not result["capture_complete"]
    assert {"check": "runtime", "reason": "scheduler_unscheduled"} in result["failures"]
    assert result["configured_query"]["query_status"] == 200


def test_missing_queue_counters_cannot_qualify_capture():
    """Treat a queue without message and consumer counters as an invalid response."""
    native = Native()

    def run(args, timeout):
        if "rabbitmqctl" in args:
            return '[{"name":"influx-messages"}]'
        return native(args, timeout)

    result = collect(run)
    assert not result["capture_complete"]
    assert {"check": "queue", "reason": "invalid_response"} in result["failures"]


def test_http_200_without_query_data_evidence_cannot_qualify_capture():
    """Treat a 200 query with no data evidence as an invalid response."""
    native = Native()

    def run(args, timeout):
        if "python3" in args:
            return '{"health_status":200,"query_status":200}'
        return native(args, timeout)

    result = collect(run)
    assert not result["capture_complete"]
    assert {"check": "configured_query", "reason": "invalid_response"} in result["failures"]


def test_native_worker_hard_deadline_stops_a_blocked_response_body():
    """Kill the query worker by alarm when a response body blocks, and print no token."""
    import os
    import signal
    import sys
    import time
    from k8s.waggle.waggle_scheduler_diagnostics import QUERY_CODE

    prelude = """import urllib.request,time
class SlowResponse:
 status=200
 def __enter__(self):return self
 def __exit__(self,*args):pass
 def read(self,*args):time.sleep(60)
urllib.request.urlopen=lambda *args,**kwargs:SlowResponse()
"""
    # The worker's 12 s alarm is not under test. A 1 s alarm stops the same blocked read.
    assert QUERY_CODE.count("signal.alarm(12)\n") == 1
    code = QUERY_CODE.replace("signal.alarm(12)\n", "signal.alarm(1)\n")
    start = time.monotonic()
    result = subprocess.run(
        [sys.executable, "-c", prelude + code],
        capture_output=True,
        timeout=15,
        env={
            **os.environ,
            "NODE_INFLUXDB_URL": "http://synthetic",
            "NODE_INFLUXDB_QUERY_TOKEN": PRIVATE,
        },
    )
    assert result.returncode == -signal.SIGALRM
    assert time.monotonic() - start < 15
    assert PRIVATE.encode() not in result.stdout + result.stderr
