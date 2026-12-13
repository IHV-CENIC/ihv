"""Check that each WAL archive in S3 holds the newest segment that its primary reports.

PostgreSQL sets ``last_archived_time`` on the primary after each successful archive command,
and CloudNativePG exports it to Prometheus. If the archive command stops storing objects while
it still succeeds, that time keeps moving and the newest object in the archive path stays old.
The WAL archive failure alerts cannot see that case, because no attempt fails. A quiet database
archives nothing, so both times stay old together and the check passes without an age limit.

The CronJob gives the archives in ``WAL_ARCHIVES`` as a JSON list. Each entry names the
cluster, the ``destinationPath`` and ``endpointURL`` of its ``barmanObjectStore``, and the
namespace and metrics Service of its pods. The run prints one JSON line for each archive and
exits 1 when an archive has a problem. The Job deadline deletes the Pod and its log, so the run
stops itself after ``RUN_SECONDS`` with one more line and exits 1.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping, Sequence
import contextlib
from dataclasses import dataclass, fields
from datetime import UTC, datetime
import functools
import http.client
import json
import math
import os
import re
import signal
import sys
import time
from typing import Any, TextIO
import urllib.request
from urllib.parse import urlencode

import boto3
from botocore.config import Config

PROMETHEUS_QUERY_URL = "https://prometheus.nrp-nautilus.io/api/v1/query"
_DNS_LABEL = re.compile(r"[a-z0-9]([-a-z0-9]*[a-z0-9])?")
_ATTEMPTS = 3
_RETRY_SECONDS = 10.0
# A switchover or restart can hide the primary from Prometheus for about one scrape.
_RECHECK_SECONDS = 60.0
_TIMEOUT_SECONDS = 30.0
# Longest run. The Job deadline is 5 minutes longer, so a Pod that starts slowly keeps its log.
RUN_SECONDS = 240
# One S3 request ends in about 70 seconds, so its error line comes before the run limit.
_S3_CONFIG = Config(
    connect_timeout=5, read_timeout=30, retries={"total_max_attempts": 2, "mode": "standard"}
)

PrometheusQuery = Callable[[str], list[float]]


@dataclass(frozen=True)
class WalArchive:
    """One archived CloudNativePG cluster and the metrics Service of its pods.

    Attributes:
        cluster: Cluster name. Barman uses it as the server name in the archive path.
        destination_path: ``destinationPath`` of the cluster, such as ``s3://bucket/prefix``.
        endpoint_url: ``endpointURL`` of the S3 service that holds the archive.
        namespace: Namespace of the cluster pods.
        service: Metrics Service that Prometheus scrapes for the cluster pods.
    """

    cluster: str
    destination_path: str
    endpoint_url: str
    namespace: str
    service: str

    @property
    def bucket(self) -> str:
        """Return the bucket name from the destination path."""
        return self.destination_path.removeprefix("s3://").split("/", 1)[0]

    @property
    def wal_prefix(self) -> str:
        """Return the key prefix of the archived WAL, ``<path>/<cluster>/wals/``."""
        path = self.destination_path.removeprefix("s3://").split("/", 1)[1].strip("/")
        return f"{path}/{self.cluster}/wals/"


@dataclass(frozen=True)
class Receipt:
    """The result for one archive.

    Attributes:
        archive: Cluster name of the archive.
        primary_archived_at: ``last_archived_time`` of the primary, or None without a primary.
        newest_key: Key of the newest WAL object, or None for an empty archive path.
        newest_at: Last-modified time of that object, or None for an empty archive path.
        problem: Why the archive fails the check, or None when it passes.
    """

    archive: str
    primary_archived_at: float | None
    newest_key: str | None
    newest_at: float | None
    problem: str | None

    def as_json(self) -> str:
        """Return the result as one JSON line for the Job log."""
        return json.dumps(
            {
                "archive": self.archive,
                "primary_archived_at": _iso(self.primary_archived_at),
                "newest_object": self.newest_key,
                "newest_object_at": _iso(self.newest_at),
                "problem": self.problem,
            },
            sort_keys=True,
        )


def parse_archives(text: str) -> list[WalArchive]:
    """Read and validate the ``WAL_ARCHIVES`` setting.

    Args:
        text: A JSON list with one object for each archive.

    Returns:
        The archives in the order of the setting.

    Raises:
        ValueError: If the setting is not a list of complete and distinct archive entries.
    """
    names = sorted(field.name for field in fields(WalArchive))
    entries = json.loads(text)
    if not isinstance(entries, list) or not entries:
        raise ValueError("WAL_ARCHIVES must be a JSON list with at least one archive")
    archives = []
    for entry in entries:
        if (
            not isinstance(entry, dict)
            or sorted(entry) != names
            or not all(isinstance(value, str) for value in entry.values())
        ):
            raise ValueError("Each WAL archive needs exactly these text fields: %s" % names)
        archive = WalArchive(**entry)
        labels = (archive.cluster, archive.namespace, archive.service, archive.bucket)
        if (
            not all(_DNS_LABEL.fullmatch(label) for label in labels)
            or not archive.destination_path.startswith("s3://")
            or "/" not in archive.destination_path.removeprefix("s3://").strip("/")
            or not archive.endpoint_url.startswith("https://")
        ):
            raise ValueError("WAL archive %r is invalid" % archive.cluster)
        archives.append(archive)
    if len({archive.cluster for archive in archives}) != len(archives):
        raise ValueError("WAL_ARCHIVES names one cluster twice")
    return archives


def primary_archive_query(archive: WalArchive) -> str:
    """Return the PromQL for ``last_archived_time`` of the archive's primary.

    A standby keeps the archiver statistics from its time as primary, so the query keeps
    only the pod that is not in recovery. The pod names limit the query to the cluster, also
    when one metrics Service selects the pods of two clusters.

    Args:
        archive: The archive. Its namespace, metrics Service, and cluster select the series.

    Returns:
        An instant query with one sample when exactly one primary reports.
    """
    selector = '{namespace="%s",service="%s",pod=~"%s-[0-9]+"}' % (
        archive.namespace,
        archive.service,
        archive.cluster,
    )
    return (
        "max(cnpg_pg_stat_archiver_last_archived_time%s and on (pod) "
        "(cnpg_pg_replication_in_recovery%s == 0))" % (selector, selector)
    )


def prometheus_query(
    url: str, *, sleep: Callable[[float], None] = time.sleep
) -> PrometheusQuery:
    """Return a function that reads one instant vector from the Prometheus query API.

    A request error gets two more tries, because one failed run pages.

    Args:
        url: The ``/api/v1/query`` endpoint.
        sleep: Wait function, replaced in tests.

    Returns:
        A function from PromQL to the sample values.
    """

    def query(promql: str) -> list[float]:
        request = urllib.request.Request(
            url + "?" + urlencode({"query": promql, "partial_response": "false"}),
            headers={
                "Accept": "application/json",
                "User-Agent": "ihv-wal-archive-receipt-check/1",
            },
        )
        for attempt in range(1, _ATTEMPTS + 1):
            try:
                with urllib.request.urlopen(request, timeout=_TIMEOUT_SECONDS) as response:
                    answer = json.loads(response.read().decode("utf-8"))
                break
            except (OSError, ValueError, http.client.HTTPException):
                if attempt == _ATTEMPTS:
                    raise
                sleep(_RETRY_SECONDS)
        data = answer.get("data") if isinstance(answer, dict) else None
        if (
            not isinstance(data, dict)
            or answer.get("status") != "success"
            or data.get("resultType") != "vector"
            or not isinstance(data.get("result"), list)
        ):
            raise ValueError("Prometheus did not return an instant vector")
        return [float(sample["value"][1]) for sample in data["result"]]

    return query


def check_archive(
    archive: WalArchive,
    *,
    prometheus: PrometheusQuery,
    s3: Any,
    tolerance_seconds: float,
) -> Receipt:
    """Compare the primary's newest archive time with the newest object in the archive.

    Args:
        archive: The archive to check.
        prometheus: Function from PromQL to instant vector values.
        s3: S3 client for the archive endpoint.
        tolerance_seconds: Largest allowed time from the newest object to the primary's
            newest archive time.

    Returns:
        The result, with a problem when the check cannot prove that the archive holds the
        newest segment.
    """
    values = prometheus(primary_archive_query(archive))
    archived_at = max((value for value in values if math.isfinite(value)), default=None)
    newest = _newest_wal_object(s3, archive)
    newest_key, newest_at = newest if newest is not None else (None, None)
    problem = None
    if archived_at is None:
        problem = "no primary reports archiver statistics"
    elif archived_at <= 0:
        problem = "the primary has not archived a segment"
    elif newest_at is None:
        problem = "the archive path has no WAL object"
    elif archived_at - newest_at > tolerance_seconds:
        problem = (
            "the primary archived WAL at %s, but the newest object in the archive is from %s"
            % (
                _iso(archived_at),
                _iso(newest_at),
            )
        )
    return Receipt(archive.cluster, archived_at, newest_key, newest_at, problem)


def run(
    archives: Sequence[WalArchive],
    *,
    prometheus: PrometheusQuery,
    s3_for: Callable[[str], Any],
    tolerance_seconds: float,
    out: TextIO = sys.stdout,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    """Check each archive, check each failed archive again, and return the exit status.

    The second check stops a short switchover or restart from paging. Each check prints
    one JSON line, so the Job log also shows a problem that the second check cleared. An
    error in one check becomes the problem of its archive, and the other archives still
    get their checks.

    Args:
        archives: The archives to check.
        prometheus: Function from PromQL to instant vector values.
        s3_for: Function from an S3 endpoint URL to its client.
        tolerance_seconds: Largest allowed time from the newest object to the primary's
            newest archive time.
        out: Stream for the result lines.
        sleep: Wait function before the second check, replaced in tests.

    Returns:
        0 when each archive passes its first or second check, else 1.
    """

    def check(archive: WalArchive) -> Receipt:
        try:
            result = check_archive(
                archive,
                prometheus=prometheus,
                s3=s3_for(archive.endpoint_url),
                tolerance_seconds=tolerance_seconds,
            )
        except Exception as error:  # noqa: BLE001 - each archive must get a result line.
            result = Receipt(
                archive.cluster,
                None,
                None,
                None,
                "the check failed with %s: %s" % (type(error).__name__, error),
            )
        print(result.as_json(), file=out, flush=True)
        return result

    failed = [archive for archive in archives if check(archive).problem is not None]
    if failed:
        sleep(_RECHECK_SECONDS)
        failed = [archive for archive in failed if check(archive).problem is not None]
    return 1 if failed else 0


@contextlib.contextmanager
def time_limit(seconds: float, out: TextIO = sys.stdout) -> Iterator[None]:
    """Stop the run with status 1 when the block takes longer than ``seconds``.

    Kubernetes deletes the Pod and its log at the Job deadline. This limit comes first, so the
    log keeps the result lines and one line that names the limit.

    Args:
        seconds: Longest time for the block.
        out: Stream for the line of the limit.

    Yields:
        None, while the timer runs.
    """

    def stop(signum: int, frame: object) -> None:
        problem = "the run did not end in %g seconds" % seconds
        print(json.dumps({"archive": None, "problem": problem}), file=out, flush=True)
        raise SystemExit(1)

    previous = signal.signal(signal.SIGALRM, stop)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


def _newest_wal_object(s3: Any, archive: WalArchive) -> tuple[str, float] | None:
    """Return the key and time of the newest WAL object, or None for an empty path.

    Barman keeps each segment in a folder named for its timeline and log, and each history
    file at the top. The names are fixed-width hex, so the last folder holds the newest
    segments. The check reads that folder and the top only.
    """
    pages = s3.get_paginator("list_objects_v2")
    folders: list[str] = []
    objects: list[Mapping[str, Any]] = []
    for page in pages.paginate(
        Bucket=archive.bucket, Prefix=archive.wal_prefix, Delimiter="/"
    ):
        folders.extend(item["Prefix"] for item in page.get("CommonPrefixes", []))
        objects.extend(page.get("Contents", []))
    if folders:
        for page in pages.paginate(Bucket=archive.bucket, Prefix=max(folders)):
            objects.extend(page.get("Contents", []))
    if not objects:
        return None
    newest = max(objects, key=lambda item: item["LastModified"])
    return newest["Key"], newest["LastModified"].timestamp()


def _iso(value: float | None) -> str | None:
    """Return a positive epoch time as UTC text to the second, else None."""
    if value is None or value <= 0:
        return None
    return datetime.fromtimestamp(value, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def main() -> int:
    """Run the check with the CronJob settings.

    Returns:
        0 when each archive passes, else 1.

    Raises:
        ValueError: If a setting is invalid.
    """
    tolerance_seconds = float(os.environ.get("WAL_RECEIPT_TOLERANCE_SECONDS", "600"))
    if not math.isfinite(tolerance_seconds) or tolerance_seconds < 0:
        raise ValueError("WAL_RECEIPT_TOLERANCE_SECONDS must be a finite number of seconds")
    archives = parse_archives(os.environ["WAL_ARCHIVES"])
    clients = functools.cache(
        lambda endpoint_url: boto3.client("s3", endpoint_url=endpoint_url, config=_S3_CONFIG)
    )
    with time_limit(RUN_SECONDS):
        return run(
            archives,
            prometheus=prometheus_query(
                os.environ.get("PROMETHEUS_QUERY_URL", PROMETHEUS_QUERY_URL)
            ),
            s3_for=clients,
            tolerance_seconds=tolerance_seconds,
        )


__all__ = [
    "PROMETHEUS_QUERY_URL",
    "RUN_SECONDS",
    "Receipt",
    "WalArchive",
    "check_archive",
    "parse_archives",
    "primary_archive_query",
    "prometheus_query",
    "run",
    "time_limit",
]


if __name__ == "__main__":
    raise SystemExit(main())
