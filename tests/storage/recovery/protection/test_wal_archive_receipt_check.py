"""Check that each WAL archive in S3 holds the newest segment that its primary reports."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
import http.client
import io
import json
from pathlib import Path
import signal
import time
from typing import Any
import urllib.error

import pytest
from common.io import prometheus
from storage.recovery.protection import wal_archive_receipt_check as receipt
from tests.support.prometheus_alert_test_support import promtool_series, replay_promql

ROOT = Path(__file__).resolve().parents[4]
NOW = datetime(2026, 12, 7, 20, 45, tzinfo=UTC)
MAP = receipt.WalArchive(
    cluster="map-postgis-west-recovery-20261002",
    destination_path="s3://ihv-cenic/IHV/BACKUPS/cnpg-wal/map-postgis-west-recovery-20261002",
    endpoint_url="https://s3-east.nrp-nautilus.io",
    namespace="ihv-cenic",
    service="map-postgis-west-metrics",
)
WALS = (
    "IHV/BACKUPS/cnpg-wal/map-postgis-west-recovery-20261002/"
    "map-postgis-west-recovery-20261002/wals/"
)
ENTRY = {
    "cluster": MAP.cluster,
    "destination_path": MAP.destination_path,
    "endpoint_url": MAP.endpoint_url,
    "namespace": MAP.namespace,
    "service": MAP.service,
}


class FakeS3:
    """List stored keys with the S3 prefix and delimiter rules, over two pages."""

    def __init__(self, objects: dict[str, datetime]) -> None:
        self.objects = objects
        self.listed: list[str] = []

    def get_paginator(self, name: str) -> FakeS3:
        assert name == "list_objects_v2"
        return self

    def paginate(
        self, *, Bucket: str, Prefix: str, Delimiter: str | None = None
    ) -> Iterator[dict[str, Any]]:
        assert Bucket == "ihv-cenic"
        self.listed.append(Prefix)
        prefixes: set[str] = set()
        contents = []
        for key, modified in sorted(self.objects.items()):
            if not key.startswith(Prefix):
                continue
            rest = key[len(Prefix) :]
            if Delimiter and Delimiter in rest:
                prefixes.add(Prefix + rest.split(Delimiter, 1)[0] + Delimiter)
            else:
                contents.append({"Key": key, "LastModified": modified})
        common = [{"Prefix": prefix} for prefix in sorted(prefixes)]
        # A second page makes the check read past the first one.
        yield {"CommonPrefixes": common[:1], "Contents": contents[:1]}
        yield {"CommonPrefixes": common[1:], "Contents": contents[1:]}


def _prometheus(value: float | None, queries: list[str] | None = None) -> Any:
    """Answer each query with one primary value, or with no series."""

    def query(promql: str) -> list[float]:
        if queries is not None:
            queries.append(promql)
        return [] if value is None else [value]

    return query


def _check(value: float | None, objects: dict[str, datetime]) -> receipt.Receipt:
    return receipt.check_archive(
        MAP, prometheus=_prometheus(value), s3=FakeS3(objects), tolerance_seconds=600
    )


def _answer(monkeypatch: pytest.MonkeyPatch, *answers: Any) -> list[str]:
    """Serve the given Prometheus answers in order, and return the requested URLs."""
    urls: list[str] = []

    def urlopen(request: Any, timeout: float) -> Any:
        urls.append(request.full_url)
        answer = answers[len(urls) - 1]
        if isinstance(answer, Exception):
            raise answer
        return io.BytesIO(json.dumps(answer).encode())

    monkeypatch.setattr(prometheus.urllib.request, "urlopen", urlopen)
    return urls


def _vector(*values: str) -> dict[str, Any]:
    result = [{"metric": {}, "value": [NOW.timestamp(), value]} for value in values]
    return {"status": "success", "data": {"resultType": "vector", "result": result}}


def test_query_reads_the_primary_of_its_own_cluster(tmp_path):
    """A standby keeps the archiver statistics of its time as primary, so it does not count."""
    own = {"namespace": "ihv-cenic", "service": "map-postgis-west-metrics"}
    other = {**own, "service": "map-postgis-east-metrics"}
    pods = [
        ({**own, "pod": MAP.cluster + "-1"}, "0+0x5", "1000+0x5"),
        ({**own, "pod": MAP.cluster + "-3"}, "1+0x5", "2000+0x5"),
        ({**own, "pod": "map-postgis-west-drill-1"}, "0+0x5", "4000+0x5"),
        ({**other, "pod": "map-postgis-east-1"}, "0+0x5", "3000+0x5"),
    ]
    inputs = [
        {"series": promtool_series(name, labels), "values": values}
        for labels, in_recovery, archived in pods
        for name, values in (
            ("cnpg_pg_replication_in_recovery", in_recovery),
            ("cnpg_pg_stat_archiver_last_archived_time", archived),
        )
    ]
    replay_promql(
        tmp_path,
        receipt.primary_archive_query(MAP),
        inputs,
        [{"labels": "{}", "value": 1000}],
        "2m",
    )


def test_newest_segment_near_the_primary_report_passes():
    """The check reads the newest timeline directory and the history files beside it."""
    archived = NOW - timedelta(seconds=40)
    objects = {
        WALS + "0000000B.history.gz": NOW - timedelta(days=30),
        WALS + "0000000C00000063/0000000C00000063000000FF.gz": NOW - timedelta(hours=3),
        WALS + "0000000C00000064/0000000C0000006400000001.gz": NOW - timedelta(minutes=5),
        WALS + "0000000C00000064/0000000C0000006400000002.gz": archived - timedelta(seconds=1),
    }
    s3 = FakeS3(objects)
    queries: list[str] = []
    result = receipt.check_archive(
        MAP,
        prometheus=_prometheus(archived.timestamp(), queries),
        s3=s3,
        tolerance_seconds=600,
    )
    assert queries == [receipt.primary_archive_query(MAP)]
    assert result.problem is None
    assert result.newest_key == WALS + "0000000C00000064/0000000C0000006400000002.gz"
    assert result.newest_at == (archived - timedelta(seconds=1)).timestamp()
    # One listing finds the directories, and one reads the newest. Old segments stay unread.
    assert s3.listed == [WALS, WALS + "0000000C00000064/"]


def test_newest_timeline_wins_after_a_promotion():
    """A promotion starts a new timeline with a lower log number and writes a history file."""
    promoted = NOW - timedelta(minutes=2)
    objects = {
        WALS + "0000000C00000065/0000000C00000065000000A0.gz": NOW - timedelta(minutes=9),
        WALS + "0000000D.history.gz": promoted - timedelta(seconds=30),
        WALS + "0000000D00000064/0000000D00000064000000A1.gz": promoted,
    }
    s3 = FakeS3(objects)
    result = receipt.check_archive(
        MAP, prometheus=_prometheus(promoted.timestamp()), s3=s3, tolerance_seconds=600
    )
    assert result.problem is None
    assert result.newest_key == WALS + "0000000D00000064/0000000D00000064000000A1.gz"
    assert s3.listed == [WALS, WALS + "0000000D00000064/"]


def test_quiet_database_passes():
    """A primary that wrote no WAL for hours archived nothing, so its newest object is old."""
    archived = NOW - timedelta(hours=5)
    result = _check(
        archived.timestamp(),
        {
            WALS + "0000000C00000064/0000000C000000640000006A.gz": archived
            - timedelta(seconds=1)
        },
    )
    assert result.problem is None


def test_archive_command_that_stores_nothing_fails():
    """The primary reports archiving after the newest object, so its segments went nowhere."""
    newest = NOW - timedelta(minutes=30)
    result = _check(
        (NOW - timedelta(minutes=5)).timestamp(),
        {WALS + "0000000C00000064/0000000C00000064000000EA.gz": newest},
    )
    assert result.problem == (
        "the primary archived WAL at 2026-12-07T20:40:00Z, but the newest object in the "
        "archive is from 2026-12-07T20:15:00Z"
    )


@pytest.mark.parametrize(
    ("value", "objects", "problem"),
    [
        pytest.param(
            None,
            {WALS + "0000000C00000064/0000000C00000064000000EA.gz": NOW},
            "no primary reports archiver statistics",
            id="no-primary-metric",
        ),
        pytest.param(
            -1.0,
            {WALS + "0000000C00000064/0000000C00000064000000EA.gz": NOW},
            "the primary has not archived a segment",
            id="never-archived",
        ),
        pytest.param(
            NOW.timestamp(), {}, "the archive path has no WAL object", id="empty-path"
        ),
    ],
)
def test_missing_evidence_fails(value, objects, problem):
    """The check fails when it cannot prove a receipt, so a blind spot pages too."""
    assert _check(value, objects).problem == problem


def test_run_prints_each_archive_and_exits_one_when_one_fails():
    """Each archive gets one JSON line. One problem fails the run."""
    quiet = receipt.WalArchive(
        cluster="ihv-alert-audit-postgres",
        destination_path="s3://ihv-cenic/IHV/BACKUPS/cnpg-wal-trial/ihv-alert-audit-postgres",
        endpoint_url="https://s3-east.nrp-nautilus.io",
        namespace="ihv-cenic",
        service="ihv-alert-audit-postgres-metrics",
    )
    audit_wals = (
        "IHV/BACKUPS/cnpg-wal-trial/ihv-alert-audit-postgres/ihv-alert-audit-postgres/wals/"
    )
    s3 = FakeS3(
        {
            audit_wals + "0000000500000013/00000005000000130000006A.gz": NOW,
            WALS + "0000000C00000064/0000000C00000064000000EA.gz": NOW - timedelta(hours=1),
        }
    )
    endpoints: list[str] = []

    def s3_for(endpoint_url: str) -> FakeS3:
        endpoints.append(endpoint_url)
        return s3

    out = io.StringIO()
    waits: list[float] = []
    status = receipt.run(
        [quiet, MAP],
        prometheus=_prometheus(NOW.timestamp()),
        s3_for=s3_for,
        tolerance_seconds=600,
        out=out,
        sleep=waits.append,
    )
    lines = [json.loads(line) for line in out.getvalue().splitlines()]
    assert status == 1
    # Only the failed archive gets a second check, after one wait.
    assert [(line["archive"], line["problem"] is None) for line in lines] == [
        ("ihv-alert-audit-postgres", True),
        ("map-postgis-west-recovery-20261002", False),
        ("map-postgis-west-recovery-20261002", False),
    ]
    assert waits == [60.0]
    assert lines[0]["primary_archived_at"] == "2026-12-07T20:45:00Z"
    assert endpoints == ["https://s3-east.nrp-nautilus.io"] * 3


def test_second_check_clears_a_short_switchover():
    """No primary reports during a switchover. The second check finds the new primary."""
    answers = [[], [NOW.timestamp()]]
    out = io.StringIO()
    status = receipt.run(
        [MAP],
        prometheus=lambda promql: answers.pop(0),
        s3_for=lambda endpoint_url: FakeS3({WALS + "0000000C00000064/x.gz": NOW}),
        tolerance_seconds=600,
        out=out,
        sleep=lambda seconds: None,
    )
    problems = [json.loads(line)["problem"] for line in out.getvalue().splitlines()]
    assert status == 0
    assert problems == ["no primary reports archiver statistics", None]


def test_an_error_in_one_check_still_checks_the_other_archives():
    """A listing error becomes the problem of its archive. The run still fails."""

    def s3_for(endpoint_url: str) -> Any:
        if endpoint_url == "https://s3-west.example":
            raise OSError("connection refused")
        return FakeS3({WALS + "0000000C00000064/x.gz": NOW})

    west = receipt.WalArchive(
        **{**ENTRY, "cluster": "west", "endpoint_url": "https://s3-west.example"}
    )
    out = io.StringIO()
    status = receipt.run(
        [west, MAP],
        prometheus=_prometheus(NOW.timestamp()),
        s3_for=s3_for,
        tolerance_seconds=600,
        out=out,
        sleep=lambda seconds: None,
    )
    lines = [json.loads(line) for line in out.getvalue().splitlines()]
    assert status == 1
    assert [(line["archive"], line["problem"]) for line in lines] == [
        ("west", "the check failed with OSError: connection refused"),
        ("map-postgis-west-recovery-20261002", None),
        ("west", "the check failed with OSError: connection refused"),
    ]


def test_run_exits_zero_when_every_archive_holds_its_newest_segment():
    """The run exits 0 with no wait when every archive holds its newest reported segment."""
    out = io.StringIO()
    status = receipt.run(
        [MAP],
        prometheus=_prometheus(NOW.timestamp()),
        s3_for=lambda endpoint_url: FakeS3({WALS + "0000000C00000064/x.gz": NOW}),
        tolerance_seconds=600,
        out=out,
        sleep=lambda seconds: pytest.fail("a passing run must not wait"),
    )
    assert status == 0
    assert json.loads(out.getvalue())["problem"] is None


def test_archive_settings_are_read_in_order():
    """Each archive settings entry becomes a ``WalArchive``."""
    assert receipt.parse_archives(json.dumps([ENTRY])) == [MAP]


@pytest.mark.parametrize(
    "entries",
    [
        pytest.param([], id="empty-list"),
        pytest.param({}, id="not-a-list"),
        pytest.param(["map"], id="entry-not-an-object"),
        pytest.param([{**ENTRY, "extra": "x"}], id="extra-field"),
        pytest.param([{k: v for k, v in ENTRY.items() if k != "service"}], id="missing-field"),
        pytest.param([{**ENTRY, "namespace": 7}], id="field-not-text"),
        pytest.param([{**ENTRY, "destination_path": "ihv-cenic/IHV/BACKUPS"}], id="not-s3"),
        pytest.param([{**ENTRY, "destination_path": "s3://ihv-cenic"}], id="bucket-only"),
        pytest.param([{**ENTRY, "endpoint_url": "http://s3-east.example"}], id="not-https"),
        pytest.param([{**ENTRY, "service": 'x"} or vector(1)'}], id="promql-injection"),
        pytest.param([ENTRY, ENTRY], id="same-cluster-twice"),
    ],
)
def test_archive_settings_are_validated(entries):
    """The CronJob names each archive, so a typo fails the run instead of a silent skip."""
    with pytest.raises(ValueError):
        receipt.parse_archives(json.dumps(entries))


def test_tolerance_must_be_a_finite_number_of_seconds(monkeypatch):
    """A comparison with NaN is always false, so a NaN tolerance would pass every archive."""
    monkeypatch.setenv("WAL_ARCHIVES", json.dumps([ENTRY]))
    monkeypatch.setenv("WAL_RECEIPT_TOLERANCE_SECONDS", "nan")
    with pytest.raises(ValueError, match="WAL_RECEIPT_TOLERANCE_SECONDS"):
        receipt.main()


def test_time_limit_ends_a_slow_run_with_a_result_line():
    """The Job deadline deletes the Pod and its log, so the run must stop itself first."""
    out = io.StringIO()
    with pytest.raises(SystemExit) as stopped, receipt.time_limit(0.05, out):
        time.sleep(5)
    assert stopped.value.code == 1
    assert json.loads(out.getvalue()) == {
        "archive": None,
        "problem": "the run did not end in 0.05 seconds",
    }


def test_time_limit_clears_its_timer_after_a_fast_run():
    """A run that ends in time clears the timer and restores the old alarm handler."""
    handler = signal.getsignal(signal.SIGALRM)
    out = io.StringIO()
    with receipt.time_limit(5, out):
        pass
    assert signal.getitimer(signal.ITIMER_REAL) == (0.0, 0.0)
    assert signal.getsignal(signal.SIGALRM) is handler
    assert out.getvalue() == ""


def test_main_limits_the_run_and_each_s3_request(monkeypatch):
    """A slow S3 request gets its own error line before the run limit stops the run."""
    monkeypatch.setenv("WAL_ARCHIVES", json.dumps([ENTRY]))
    configs: list[Any] = []
    monkeypatch.setattr(
        receipt.boto3, "client", lambda name, **kwargs: configs.append(kwargs["config"])
    )

    def run(archives: Any, *, s3_for: Any, **kwargs: Any) -> int:
        s3_for(MAP.endpoint_url)
        assert 0 < signal.getitimer(signal.ITIMER_REAL)[0] <= receipt.RUN_SECONDS
        return 0

    monkeypatch.setattr(receipt, "run", run)
    assert receipt.main() == 0
    (config,) = configs
    attempts = config.retries["total_max_attempts"]
    s3_seconds = attempts * (config.connect_timeout + config.read_timeout)
    prometheus_seconds = (
        receipt._ATTEMPTS * receipt._TIMEOUT_SECONDS
        + (receipt._ATTEMPTS - 1) * receipt._RETRY_SECONDS
    )
    assert prometheus_seconds + s3_seconds < receipt.RUN_SECONDS


def _query() -> receipt.PrometheusQuery:
    return receipt.prometheus_query(
        "https://prometheus.example/api/v1/query", sleep=lambda seconds: None
    )


@pytest.mark.parametrize(
    "fault",
    [
        pytest.param(urllib.error.URLError("temporary failure in name resolution"), id="dns"),
        pytest.param(http.client.IncompleteRead(b"{"), id="short-read"),
    ],
)
def test_prometheus_query_retries_one_transient_error(monkeypatch, fault):
    """A short network fault must not page, because the CronJob alert pages on one failure."""
    urls = _answer(monkeypatch, fault, _vector("1765140000.5"))
    assert _query()("up") == [1765140000.5]
    assert len(urls) == 2
    assert "partial_response=false" in urls[0]


@pytest.mark.parametrize(
    "answer",
    [
        pytest.param(None, id="null"),
        pytest.param([], id="list"),
        pytest.param({"status": "error", "data": {}}, id="error"),
        pytest.param(
            {"status": "success", "data": {"resultType": "matrix", "result": []}},
            id="matrix",
        ),
    ],
)
def test_prometheus_query_rejects_an_answer_that_is_not_a_vector(monkeypatch, answer):
    """The query rejects a Prometheus answer that is not a successful instant vector."""
    _answer(monkeypatch, answer)
    with pytest.raises(ValueError, match="instant vector"):
        _query()("up")


def test_backup_image_ships_and_imports_the_check():
    """The backup image ships the WAL receipt check, and the image build imports it."""
    sources = (
        (ROOT / "storage/recovery/protection/alert-audit-backup-sources.list")
        .read_text()
        .split()
    )
    dockerfile = (
        ROOT / "storage/recovery/protection/Dockerfile.alert-audit-backup"
    ).read_text()
    assert "storage/recovery/protection/wal_archive_receipt_check.py" in sources
    assert "wal_archive_receipt_check" in dockerfile
