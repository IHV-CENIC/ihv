"""Capture bounded, read-only Waggle scheduler context without private log content."""

from __future__ import annotations

import argparse
from collections import Counter
from collections.abc import Callable
from datetime import datetime, timezone
import hashlib
import json
import math
import re
import shlex
import subprocess
import time
from typing import Any


Run = Callable[[list[str], float], str]
ROLE_PREFIXES = {
    "scheduler": "wes-plugin-scheduler-",
    "checker": "wes-sciencerule-checker-",
    "database": "wes-node-influxdb-",
    "loader": "wes-node-influxdb-loader-",
    "broker": "wes-rabbitmq-",
}
MAX_BYTES = 2 * 1024**2
QUERY_CODE = """import csv,io,json,os,signal,urllib.request,urllib.error
signal.alarm(12)
url=os.environ['NODE_INFLUXDB_URL'].rstrip('/')
token=os.environ['NODE_INFLUXDB_QUERY_TOKEN']
flux=('from(bucket:"waggle") |> range(start:-5m) '
      '|> filter(fn:(r)=>r.task=="ihv-cenic-chirpstack-devices" '
      'and r._field=="value") |> group() |> limit(n:1)')
checks=[('health','/health',None),
        ('query','/api/v2/query?org=waggle',
         json.dumps({'query':flux,'type':'flux'}).encode())]
result={}
for name,path,body in checks:
 try:
  headers={'Authorization':'Token '+token,'Content-Type':'application/json',
           'Accept':'application/csv'}
  request=urllib.request.Request(url+path,data=body,headers=headers)
  with urllib.request.urlopen(request,timeout=5) as response:
   raw=response.read(65537)
   length=response.headers.get('Content-Length')
   if len(raw)>65536 or (length is not None and len(raw)!=int(length)):
    raise ValueError('Response is incomplete or exceeds bound')
   result[name+'_status']=response.status
   if name=='query':
    rows=[r for r in csv.reader(io.StringIO(raw.decode()))
          if r and any(r) and not r[0].startswith('#')]
    result.update(query_bytes=len(raw),query_has_data=len(rows)>1)
 except urllib.error.HTTPError as error:
  result[name+'_status']=error.code
  error.close()
 except Exception:
  result[name+'_status']=None
print(json.dumps(result))
"""


def _pods_by_role(items: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    groups = {
        role: [
            p
            for p in items
            if p["metadata"]["name"].startswith(prefix)
            and (
                role != "database"
                or not p["metadata"]["name"].startswith(ROLE_PREFIXES["loader"])
            )
        ]
        for role, prefix in ROLE_PREFIXES.items()
    }
    for items in groups.values():
        for pod in items:
            if not isinstance(pod["metadata"]["uid"], str):
                raise ValueError("Invalid Pod identity")
    return groups


def _identity(pod: dict[str, Any]) -> dict[str, Any]:
    statuses = pod["status"].get("containerStatuses", [])
    for status in statuses:
        if not all(isinstance(status.get(k), str) for k in ["containerID", "imageID"]):
            raise ValueError("Invalid container identity")
        if (
            type(status.get("ready")) is not bool
            or type(status.get("restartCount")) is not int
        ):
            raise ValueError("Invalid container status")
    return {
        "uid": pod["metadata"]["uid"],
        "containers": [
            {k: s.get(k) for k in ("containerID", "imageID", "ready", "restartCount")}
            for s in statuses
        ],
    }


def _logs(raw: str) -> dict[str, Any]:
    counts: Counter[str] = Counter()
    events = []
    retries = 0
    reader_diagnostics = []
    rejected_diagnostics = 0
    for line in raw.split("\n"):
        if "[IHV_STREAM_DIAGNOSTIC]" in line:
            diagnostic = re.fullmatch(
                r"\d{4}-\d\d-\d\dT[0-9:.]+Z ERROR: "
                r"\d{4}/\d\d/\d\d \d\d:\d\d:\d\d "
                r"ihv_stream_diagnostics\.go:\d+: "
                r"\[IHV_STREAM_DIAGNOSTIC\] phase=read "
                r"error_class=(scanner_token_limit|unexpected_eof|deadline|canceled|"
                r"connection_reset|timeout|other) "
                r"error_type=(\*?[A-Za-z_][A-Za-z0-9_.]{0,63}) "
                r"elapsed_ms=(\d{1,19}) headers_ms=(\d{1,19}) "
                r"events=(\d{1,19}) bytes=(\d{1,19})$",
                line,
            )
            if diagnostic and int(diagnostic[4]) <= int(diagnostic[3]):
                timestamp = re.match(r"\d{4}-\d\d-\d\dT[0-9:.]+Z(?=\s)", line)
                reader_diagnostics.append(
                    {
                        "timestamp": timestamp[0] if timestamp else None,
                        "error_class": diagnostic[1],
                        "error_type": diagnostic[2],
                        **dict(
                            zip(
                                ("elapsed_ms", "headers_ms", "events", "bytes"),
                                map(int, diagnostic.group(3, 4, 5, 6)),
                                strict=True,
                            )
                        ),
                    }
                )
            else:
                rejected_diagnostics += 1
        if "Retrying to connect to" in line and "in 5 seconds" in line:
            retries += 1
        kinds = []
        subscription = "Failed to subscribe" in line
        if subscription:
            kinds.append("subscription_error")
            if "EOF" in line:
                kinds.append("subscription_eof")
        if "Failed to evaluate" in line:
            kinds.append("rule_evaluation")
        if re.search(r"ERROR|CRITICAL|Traceback", line):
            kinds.append("general_error")
        if not kinds:
            continue
        counts.update(kinds)
        timestamp = re.match(r"\d{4}-\d\d-\d\dT[0-9:.]+Z(?=\s)", line)
        location = re.search(r"\bhttp\.go:\d+\b", line)
        events.append(
            {
                "timestamp": timestamp[0] if timestamp else None,
                "classes": kinds,
                "line_sha256": hashlib.sha256(line.encode()).hexdigest(),
                "failure_class": next(
                    (
                        category
                        for marker, category in (
                            (
                                "Streaming encountered EOF or an error "
                                "and considered as closed",
                                "stream_read_error_masked",
                            ),
                            ("context deadline exceeded", "deadline"),
                            ("no such host", "dns"),
                            ("x509:", "tls_certificate"),
                            ("connection refused", "connection_refused"),
                            ("dial tcp", "connect"),
                        )
                        if marker in line
                    ),
                    "unclassified",
                )
                if subscription
                else None,
                "target_class": "goals_stream"
                if subscription
                and re.search(r"""/goals/[^/\s"'?]+/stream(?:[?"'\s:]|$)""", line)
                else "https_stream"
                if re.search(r'["\x27]https://', line)
                else "http_stream"
                if re.search(r'["\x27]http://', line)
                else "opaque_subscription"
                if subscription
                else None,
                "source_location": location[0] if location else None,
            }
        )
    return {
        "error_counts": dict(counts),
        "stream_events": events,
        "retry_notice_count": retries,
        "reader_diagnostics": reader_diagnostics,
        "reader_diagnostics_rejected": rejected_diagnostics,
    }


def collect(
    run: Run, timeout_seconds: float = 45, *, since_minutes: int = 10
) -> dict[str, Any]:
    """Collect one coherent diagnostic sample through a read-only command adapter.

    The adapter must enforce each supplied timeout. Missing, failed or replaced
    dependencies make the capture incomplete. Observed errors do not imply a cause.
    """
    if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
        raise ValueError("The capture deadline must be finite and positive.")
    if type(since_minutes) is not int or not 1 <= since_minutes <= 1440:
        raise ValueError("The log lookback must be 1 to 1440 whole minutes.")
    started = time.monotonic()
    failures: list[dict[str, str]] = []
    report: dict[str, Any] = {
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "capture_complete": False,
        "identities_stable": False,
        "error_counts": None,
        "stream_events": [],
        "retry_notice_count": None,
        "reader_diagnostics": [],
        "reader_diagnostics_rejected": None,
        "failures": failures,
        "log_scope": {
            "since_minutes": since_minutes,
            "tail_lines": 1000,
            "limit_bytes": 1048576,
            "continuous_observation": False,
        },
    }

    def sample(name: str, args: list[str], parse: Callable[[str], Any]) -> Any:
        try:
            remaining = timeout_seconds - (time.monotonic() - started)
            if remaining <= 0:
                raise subprocess.TimeoutExpired("capture", timeout_seconds)
            raw = run(args, remaining)
            if len(raw.encode()) > MAX_BYTES:
                raise ValueError("Response exceeds bound")
            return parse(raw)
        except subprocess.TimeoutExpired:
            reason = "deadline"
        except (subprocess.CalledProcessError, OSError):
            reason = "request_failed"
        except (ValueError, KeyError, TypeError, IndexError, AttributeError, StopIteration):
            reason = "invalid_response"
        failures.append({"check": name, "reason": reason})
        return None

    def api_pods(raw: str) -> dict[str, list[dict[str, Any]]]:
        groups = _pods_by_role(json.loads(raw)["items"])
        for items in groups.values():
            for pod in items:
                _identity(pod)
        return groups

    pods = sample(
        "pods",
        ["get", "pods", "-n", "default", "-o", "json"],
        api_pods,
    )
    if pods is None:
        return report
    report["roles"] = {
        role: {"instances": [_identity(p) for p in items]} for role, items in pods.items()
    }
    for role, items in pods.items():
        if len(items) != 1:
            failures.append({"check": role, "reason": "missing_or_ambiguous_role"})

    def exec_args(role: str, command: list[str]) -> list[str]:
        if len(pods[role]) != 1:
            raise ValueError("Role is not uniquely identified")
        return ["exec", "-n", "default", pods[role][0]["metadata"]["name"], "--", *command]

    if len(pods["scheduler"]) == 1:
        scheduler = pods["scheduler"][0]
        log_result = sample(
            "scheduler_logs",
            [
                "logs",
                "-n",
                "default",
                scheduler["metadata"]["name"],
                f"--since={since_minutes}m",
                "--tail=1000",
                "--timestamps=true",
                "--limit-bytes=1048576",
            ],
            _logs,
        )
        if log_result is not None:
            report.update(log_result)
        node = scheduler.get("spec", {}).get("nodeName")
        if not isinstance(node, str) or not node:
            failures.append({"check": "runtime", "reason": "scheduler_unscheduled"})
        else:
            runtime = sample(
                "runtime",
                ["get", "--raw", "/api/v1/nodes/" + node + "/proxy/runningpods/"],
                lambda raw: _pods_by_role(json.loads(raw)["items"]),
            )
            if runtime is not None:
                for role, items in pods.items():
                    actual = sorted(p["metadata"]["uid"] for p in runtime[role])
                    report["roles"][role]["runtime_uids"] = actual
                    if actual != sorted(p["metadata"]["uid"] for p in items):
                        failures.append({"check": "runtime_presence", "reason": role})

    def queue_counters(raw: str) -> dict[str, int]:
        row = next(
            q for q in json.loads(raw[raw.index("[") :]) if q["name"] == "influx-messages"
        )
        fields = ["messages_ready", "messages_unacknowledged", "consumers"]
        if any(type(row[k]) is not int or row[k] < 0 for k in fields):
            raise ValueError("Invalid queue counters")
        return {k: row[k] for k in fields}

    if len(pods["broker"]) == 1:
        report["queue"] = sample(
            "queue",
            exec_args(
                "broker",
                [
                    "rabbitmqctl",
                    "list_queues",
                    "name",
                    "messages_ready",
                    "messages_unacknowledged",
                    "consumers",
                    "--formatter=json",
                ],
            ),
            queue_counters,
        )
    if len(pods["database"]) == 1:

        def memory(raw: str) -> dict[str, Any]:
            lines = raw.splitlines()
            return {
                "current_bytes": int(lines[0]),
                "peak_bytes": int(lines[1]),
                "max_bytes": int(lines[2]),
                "events": {k: int(v) for k, v in (s.split() for s in lines[3:])},
            }

        report["database_memory"] = sample(
            "database_memory",
            exec_args(
                "database",
                [
                    "cat",
                    "/sys/fs/cgroup/memory.current",
                    "/sys/fs/cgroup/memory.peak",
                    "/sys/fs/cgroup/memory.max",
                    "/sys/fs/cgroup/memory.events",
                ],
            ),
            memory,
        )
    if len(pods["checker"]) == 1:

        def query(raw: str) -> dict[str, Any]:
            value = json.loads(raw)
            for field in ["health_status", "query_status"]:
                if value.get(field) is not None and type(value[field]) is not int:
                    raise ValueError("Invalid status type")
            if value.get("query_bytes") is not None and (
                type(value["query_bytes"]) is not int or not 0 <= value["query_bytes"] <= 65536
            ):
                raise ValueError("Invalid response length")
            if (
                value.get("query_has_data") is not None
                and type(value["query_has_data"]) is not bool
            ):
                raise ValueError("Invalid query result type")
            if value.get("query_status") == 200 and any(
                value.get(k) is None for k in ["query_bytes", "query_has_data"]
            ):
                raise ValueError("Missing query evidence")
            return {
                k: value.get(k)
                for k in ("health_status", "query_status", "query_bytes", "query_has_data")
            }

        report["configured_query"] = sample(
            "configured_query", exec_args("checker", ["python3", "-c", QUERY_CODE]), query
        )
        if report["configured_query"] is not None and any(
            report["configured_query"][key] is None
            for key in ["health_status", "query_status"]
        ):
            failures.append({"check": "configured_query", "reason": "dependency_unreachable"})
    after = sample(
        "pods_after",
        ["get", "pods", "-n", "default", "-o", "json"],
        api_pods,
    )
    if after is not None:
        report["identities_stable"] = all(
            [_identity(p) for p in after[role]] == [_identity(p) for p in items]
            for role, items in pods.items()
        )
        if not report["identities_stable"]:
            failures.append({"check": "identities", "reason": "changed_during_capture"})
    report["duration_seconds"] = round(time.monotonic() - started, 3)
    report["capture_complete"] = not failures
    return report


def main(argv: list[str] | None = None) -> int:
    """Print one bounded diagnostic report using local kubectl or an SSH host alias."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", help="SSH alias for a node with approved kubectl access.")
    parser.add_argument("--timeout-seconds", type=float, default=45)
    parser.add_argument("--since-minutes", type=int, default=10)
    args = parser.parse_args(argv)
    if not math.isfinite(args.timeout_seconds) or not 0 < args.timeout_seconds <= 60:
        parser.error("--timeout-seconds must be positive and at most 60")
    if not 1 <= args.since_minutes <= 1440:
        parser.error("--since-minutes must be 1 to 1440")
    if args.host and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", args.host):
        parser.error("--host must be a plain SSH alias")

    def run(command: list[str], timeout: float) -> str:
        kubectl = ["kubectl", "--request-timeout=10s", *command]
        cmd = (
            [
                "ssh",
                "-o",
                "BatchMode=yes",
                "-o",
                "ConnectTimeout=10",
                "-o",
                "StrictHostKeyChecking=yes",
                args.host,
                shlex.join(["sudo", "-n", *kubectl]),
            ]
            if args.host
            else kubectl
        )
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout, check=True
        )
        return result.stdout

    report = collect(run, args.timeout_seconds, since_minutes=args.since_minutes)
    print(json.dumps(report, indent=2))
    return 0 if report["capture_complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
