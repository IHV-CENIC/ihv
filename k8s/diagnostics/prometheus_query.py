"""Save Prometheus query responses as historical JSON data.

Run one expression with ``--query``, or a named set of expressions with ``--query-set``. A
query set is a TOML file in ``k8s/diagnostics/query_sets/``. Its expressions use ``$name``
placeholders. Expressions can reuse named ``[fragments]`` before parameter substitution.
The file's ``[parameters]`` table gives defaults, and each ``--param
NAME=VALUE`` option sets or replaces one value. A placeholder without a value stops the
command before it contacts Prometheus.

Give ``--since`` or both ``--start`` and ``--end`` for a range query. Otherwise each query is
an instant query, at ``--time`` when it is given. A query set with ``episodes_above`` also
reports, for each range series, the runs of samples at or above that value.

``--output`` names the report file, or ``-`` for standard output. ``--format table`` writes one
line for each series in place of the JSON report: its name, labels, and value, or for a range
series its sample count, last value, and largest number. A query set gives a heading line for
each query. The table leaves out the runs of ``episodes_above``.

``--via-pod NAMESPACE/POD[:CONTAINER]`` sends each request from that Pod with ``kubectl exec``.
POD can also be a name that ``kubectl exec`` takes, such as ``deploy/NAME``. The Pod needs
``python3``, and runs ``FETCH_PROGRAM``, which uses the standard library only. Use it with an
in-cluster ``--url``, such as a single replica
``http://prometheus-k8s-0.prometheus-operated.monitoring.svc:9090``. The public URL can answer
from either replica.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import UTC, datetime
import json
import math
from pathlib import Path
import re
from string import Template
import sys
import time
import tomllib
from typing import Any
from urllib.parse import urlencode
from urllib.request import urlopen

from common.io import kubectl
from common.io.json_helpers import write_json

QUERY_SETS = Path(__file__).with_name("query_sets")
DEFAULT_URL = "https://prometheus.nrp-nautilus.io"
_UNIT_SECONDS = {
    "y": 31_536_000,
    "w": 604_800,
    "d": 86_400,
    "h": 3_600,
    "m": 60,
    "s": 1,
    "ms": 0.001,
}
# Prometheus durations put the units in this order, each at most once, such as ``1h30m``.
_DURATION = re.compile("".join(rf"(?:(?P<{unit}>\d+){unit})?" for unit in _UNIT_SECONDS))
# The output name for standard output.
STDOUT = Path("-")
# A Pod runs this program with ``python3 - URL TIMEOUT`` and prints the response body.
FETCH_PROGRAM = (
    "import sys, urllib.request\n"
    "with urllib.request.urlopen(sys.argv[1], timeout=float(sys.argv[2])) as response:\n"
    "    sys.stdout.write(response.read().decode())\n"
)
# Seconds that ``kubectl exec`` gets beyond the HTTP timeout to start and end.
EXEC_MARGIN_SECONDS = 30


def seconds(text: str) -> float:
    """Return the seconds in a Prometheus step or duration.

    Prometheus accepts a number of seconds, such as ``300`` or ``0.5``, or a duration, such as
    ``5m``, ``1m30s``, or ``24h``. This function accepts the same forms.

    Raises:
        ValueError: If the text is not a positive, finite number of seconds or a duration.
    """

    try:
        value = float(text)
    except ValueError:
        match = _DURATION.fullmatch(text)
        counts = match.groupdict() if match else {}
        value = float(
            sum(int(count) * _UNIT_SECONDS[unit] for unit, count in counts.items() if count)
        )
    if not (math.isfinite(value) and value > 0):
        raise ValueError(f"invalid duration: {text}")
    return value


@dataclass(frozen=True)
class PodTarget:
    """A Pod that sends each request from inside the cluster.

    Attributes:
        namespace: Namespace of the Pod.
        pod: Name of the Pod, or a name that ``kubectl exec`` takes, such as ``deploy/web``.
        container: Name of the container, or ``None`` for the default container.
    """

    namespace: str
    pod: str
    container: str | None


def pod_target(text: str) -> PodTarget:
    """Read a ``NAMESPACE/POD[:CONTAINER]`` option value.

    Raises:
        argparse.ArgumentTypeError: If the namespace or the Pod is empty, or the container name
            is empty or has a colon.
    """

    # Without a slash, ``rest`` and so ``pod`` are empty.
    namespace, _, rest = text.partition("/")
    pod, colon, container = rest.partition(":")
    if not (namespace and pod) or (colon and not container) or ":" in container:
        raise argparse.ArgumentTypeError(f"needs NAMESPACE/POD[:CONTAINER]: {text}")
    return PodTarget(namespace, pod, container or None)


def fetch_in_pod(target: PodTarget, address: str, timeout: int) -> str:
    """Return the body of ``address`` as the Pod reads it with ``FETCH_PROGRAM``.

    Args:
        target: Pod that runs the program.
        address: Full URL of the request.
        timeout: HTTP timeout in seconds. The exec gets ``EXEC_MARGIN_SECONDS`` more.

    Raises:
        kubectl.KubectlError: If the exec or the program fails.
        subprocess.TimeoutExpired: If the exec runs past the timeout and its margin.
    """

    container = () if target.container is None else ("-c", target.container)
    return kubectl.run(
        "exec",
        "-i",
        target.pod,
        *container,
        "--",
        "python3",
        "-",
        address,
        str(timeout),
        namespace=target.namespace,
        timeout=timeout + EXEC_MARGIN_SECONDS,
        input_text=FETCH_PROGRAM,
    )


def request(
    url: str,
    endpoint: str,
    parameters: dict[str, str],
    timeout: int,
    via: PodTarget | None = None,
) -> dict[str, Any]:
    """Return one successful Prometheus API response.

    Args:
        url: Prometheus base URL.
        endpoint: API path below ``/api/v1/``, such as ``query``.
        parameters: Query string values.
        timeout: HTTP timeout in seconds.
        via: Pod that sends the request, or ``None`` to send it from this host.

    Raises:
        ValueError: If the response status is not ``success``.
        kubectl.KubectlError: If ``via`` is given and the exec or its program fails.
        subprocess.TimeoutExpired: If ``via`` is given and the exec runs too long.
    """

    address = f"{url.rstrip('/')}/api/v1/{endpoint}?{urlencode(parameters)}"
    if via is None:
        with urlopen(address, timeout=timeout) as response:
            payload = json.load(response)
    else:
        payload = json.loads(fetch_in_pod(via, address, timeout))
    if not isinstance(payload, dict) or payload.get("status") != "success":
        raise ValueError("Prometheus API did not return success")
    return payload


def run_query(
    url: str,
    expression: str,
    window: dict[str, str],
    timeout: int,
    via: PodTarget | None = None,
) -> dict[str, Any]:
    """Return the Prometheus response for one expression.

    A window with ``step`` uses the range endpoint. Any other window is an instant query.
    """

    endpoint = "query_range" if "step" in window else "query"
    return request(url, endpoint, {"query": expression, **window}, timeout, via)


def _positive_int(text: str) -> int:
    value = int(text)
    if value <= 0:
        raise argparse.ArgumentTypeError(f"must be positive: {text}")
    return value


def add_common_options(parser: argparse.ArgumentParser) -> None:
    """Add the output, URL, timeout, and Pod options of each Prometheus tool."""

    parser.add_argument(
        "--output", required=True, type=Path, help="report file, or - for standard output"
    )
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument(
        "--timeout", type=_positive_int, default=60, help="HTTP timeout in seconds"
    )
    parser.add_argument(
        "--via-pod",
        type=pod_target,
        metavar="NAMESPACE/POD[:CONTAINER]",
        help="send each request from this Pod with kubectl exec",
    )


def write_report(output: Path, report: dict[str, Any], form: str = "json") -> None:
    """Write a report to a file, or to standard output for ``-``.

    Args:
        output: Report file, or ``STDOUT``.
        report: Prometheus response or query-set report.
        form: ``json`` for the JSON report, or ``table`` for ``table_text``.

    Raises:
        OSError: If the file or its folder cannot be written.
    """

    if form == "json" and output != STDOUT:
        write_json(output, report, create_parents=True)
        return
    # Standard output gets the JSON text in the format of ``write_json``.
    text = table_text(report) if form == "table" else json.dumps(report, indent=2) + "\n"
    if output == STDOUT:
        sys.stdout.write(text)
    else:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text, encoding="utf-8")


def series_lines(data: dict[str, Any]) -> list[str]:
    """Return one table line for each series of a Prometheus ``data`` object.

    A line gives the metric name and the sorted labels, then the value. A range series gives
    its sample count, its last value, and its largest number in place of the value.
    """

    kind, result = data["resultType"], data["result"]
    if kind in {"scalar", "string"}:
        return [str(result[1])]
    lines = []
    for series in result:
        metric = dict(series["metric"])
        labels = ",".join(
            f"{key}={json.dumps(value, ensure_ascii=False)}"
            for key, value in sorted(metric.items())
            if key != "__name__"
        )
        head = f"{metric.get('__name__', '')}{{{labels}}}"
        if kind == "matrix":
            values = [value for _, value in series["values"]]
            numbers = [value for value in values if not math.isnan(float(value))]
            largest = max(numbers, key=float) if numbers else "NaN"
            lines.append(f"{head} samples={len(values)} last={values[-1]} max={largest}")
        else:
            lines.append(f"{head} {series['value'][1]}")
    return lines


def table_text(report: dict[str, Any]) -> str:
    """Return the table of a query response or of a query-set report."""

    if "results" not in report:
        lines = series_lines(report["data"])
    else:
        lines = [
            line
            for name, data in report["results"].items()
            for line in [f"# {name}", *series_lines(data)]
        ]
    return "".join(f"{line}\n" for line in lines)


def query_set_path(name: str) -> Path:
    """Return a query-set path from a name in ``query_sets/`` or from a ``.toml`` path."""

    return Path(name) if name.endswith(".toml") else QUERY_SETS / f"{name}.toml"


@dataclass(frozen=True)
class QuerySet:
    """Named PromQL expressions with every placeholder filled.

    Attributes:
        name: File name without ``.toml``.
        description: What the set measures.
        parameters: Defaults from the file, replaced by command-line values.
        queries: Each expression after substitution.
        episodes_above: Run threshold for range results, or ``None`` for no runs.
    """

    name: str
    description: str
    parameters: dict[str, str]
    queries: dict[str, str]
    episodes_above: float | None


def load_query_set(name: str, items: list[str]) -> QuerySet:
    """Read a query set and fill its placeholders from ``NAME=VALUE`` items.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the TOML is invalid, the file has no ``[queries]`` table of strings, an
            expression fragment is invalid, an item is not ``NAME=VALUE``, a value names no
            placeholder, a placeholder has no value, or a namespace name is invalid.
    """

    path = query_set_path(name)
    spec = tomllib.loads(path.read_text(encoding="utf-8"))
    queries = spec.get("queries")
    if not isinstance(queries, dict) or not queries:
        raise ValueError(f"query set {path.stem} needs a [queries] table")
    if not all(isinstance(text, str) for text in queries.values()):
        raise ValueError(f"query set {path.stem} has a query that is not a string")
    values = {}
    for item in items:
        key, separator, value = item.partition("=")
        if not separator or not key:
            raise ValueError(f"--param needs NAME=VALUE: {item}")
        values[key] = value
    # Expand named PromQL fragments once, before resolving their input parameters.
    fragments = spec.get("fragments", {})
    if not isinstance(fragments, dict) or not all(
        isinstance(fragment, str) for fragment in fragments.values()
    ):
        raise ValueError(f"query set {path.stem} needs a table of string fragments")
    if fragments:
        queries = {
            key: Template(text).safe_substitute(fragments) for key, text in queries.items()
        }
    templates = {key: Template(text) for key, text in queries.items()}
    names = {key for template in templates.values() for key in template.get_identifiers()}
    if unknown := sorted(set(values) - names):
        raise ValueError(f"query set {path.stem} has no parameter: {', '.join(unknown)}")
    parameters = {**spec.get("parameters", {}), **values}
    if missing := sorted(names - set(parameters)):
        raise ValueError(f"query set {path.stem} needs --param {', '.join(missing)}")
    if "namespace" in names and not re.fullmatch(
        r"[a-z0-9](?:[-a-z0-9]{0,61}[a-z0-9])?", parameters["namespace"]
    ):
        raise ValueError("--param namespace needs one Kubernetes namespace name")
    return QuerySet(
        name=path.stem,
        description=spec.get("description", ""),
        parameters=parameters,
        queries={key: template.substitute(parameters) for key, template in templates.items()},
        episodes_above=spec.get("episodes_above"),
    )


def episodes(values: list[list[Any]], threshold: float, step: float) -> list[dict[str, Any]]:
    """Group range samples at or above ``threshold`` into runs without a gap over ``step``.

    Args:
        values: Prometheus ``[timestamp, "value"]`` pairs in time order.
        threshold: Lowest value that a run includes.
        step: Range resolution in seconds. A larger gap starts a new run.

    Returns:
        The first and last UTC sample time, the approximate minutes, and the peak of each run.
    """

    runs: list[list[tuple[float, float]]] = []
    for stamp, text in values:
        sample = (float(stamp), float(text))
        # Prometheus can return "NaN". NaN compares false with every number,
        # so "not >=" skips it.
        if not sample[1] >= threshold:
            continue
        if not runs or sample[0] - runs[-1][-1][0] > step:
            runs.append([])
        runs[-1].append(sample)
    return [
        {
            "first": datetime.fromtimestamp(run[0][0], UTC).isoformat(),
            "last": datetime.fromtimestamp(run[-1][0], UTC).isoformat(),
            "minutes": len(run) * step / 60,
            "peak": max(value for _, value in run),
        }
        for run in runs
    ]


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--query", help="PromQL expression")
    selection.add_argument("--query-set", help="Name in query_sets/ or path to a TOML file")
    parser.add_argument(
        "--param", action="append", default=[], help="Query-set value as NAME=VALUE"
    )
    add_common_options(parser)
    parser.add_argument(
        "--format", choices=("json", "table"), default="json", help="report format"
    )
    parser.add_argument("--since", help="Range from this duration ago until now, such as 24h")
    parser.add_argument("--start", help="Range start: Unix timestamp or RFC 3339")
    parser.add_argument("--end", help="Range end: Unix timestamp or RFC 3339")
    parser.add_argument("--step", default="60", help="Range resolution in seconds or duration")
    parser.add_argument("--time", help="Instant evaluation time: Unix timestamp or RFC 3339")
    return parser


def query_set_report(
    query_set: QuerySet,
    *,
    url: str,
    window: dict[str, str],
    timeout: int,
    via: PodTarget | None = None,
) -> dict[str, Any]:
    """Run each expression of a query set and return one report.

    Args:
        query_set: Expressions with every placeholder filled.
        url: Prometheus base URL.
        window: ``start``, ``end``, and ``step`` for a range, ``time`` for one instant, or
            nothing for the current instant.
        timeout: HTTP timeout in seconds for each request.
        via: Pod that sends each request, or ``None`` to send them from this host.

    Raises:
        ValueError: If one response is not a success. No report is returned.
        kubectl.KubectlError: If ``via`` is given and an exec or its program fails.
        subprocess.TimeoutExpired: If ``via`` is given and an exec runs too long.
    """

    results = {
        name: run_query(url, expression, window, timeout, via)["data"]
        for name, expression in query_set.queries.items()
    }
    report: dict[str, Any] = {
        "query_set": query_set.name,
        "description": query_set.description,
        "parameters": query_set.parameters,
        "window": window,
        "queries": query_set.queries,
        "results": results,
    }
    if "step" in window and query_set.episodes_above is not None:
        step = seconds(window["step"])
        report["episodes"] = {
            name: [
                {
                    "metric": series["metric"],
                    "episodes": episodes(series["values"], query_set.episodes_above, step),
                }
                for series in data["result"]
            ]
            for name, data in results.items()
        }
    return report


def main(argv: list[str] | None = None) -> int:
    """Validate every option and expression before reading Prometheus or writing a report."""

    parser = _parser()
    args = parser.parse_args(argv)
    if (args.start is None) != (args.end is None):
        parser.error("--start and --end must be supplied together")
    if args.since is not None and args.start is not None:
        parser.error("--since cannot be combined with --start and --end")
    ranged = args.since is not None or args.start is not None
    if ranged and args.time is not None:
        parser.error("--time applies only to an instant query")
    if args.param and args.query_set is None:
        parser.error("--param applies only to --query-set")
    try:
        seconds(args.step)
        query_set = (
            None if args.query is not None else load_query_set(args.query_set, args.param)
        )
        if args.since is not None:
            end = int(time.time())
            # Write a whole-second start as 6400, not 6400.0.
            start = end - seconds(args.since)
            window = {
                "start": str(int(start)) if start.is_integer() else str(start),
                "end": str(end),
                "step": args.step,
            }
        elif ranged:
            window = {"start": args.start, "end": args.end, "step": args.step}
        else:
            window = {} if args.time is None else {"time": args.time}
    except (OSError, ValueError) as error:
        parser.error(str(error))

    if query_set is None:
        report = run_query(args.url, args.query, window, args.timeout, args.via_pod)
    else:
        report = query_set_report(
            query_set, url=args.url, window=window, timeout=args.timeout, via=args.via_pod
        )
    write_report(args.output, report, args.format)
    if args.output != STDOUT:
        print(f"Saved Prometheus response to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
