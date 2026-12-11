"""Keep complete history counts within the native per-query memory budget."""

from collections import Counter
from datetime import datetime, timedelta, timezone
import re
from types import SimpleNamespace

import pytest

from sensors.influxdb.runtime import bridge, bridge_store


NOW = datetime(2026, 10, 12, 20, 40, tzinfo=timezone.utc)


class FrozenDatetime(datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW.astimezone(tz)


class BoundedCountsClient:
    def __init__(self, stamps):
        self.stamps = stamps
        self.windows = []

    def query_api(self):
        return self

    def query(self, query, *, org):
        match = re.search(r"range\(start: ([^,\s]+), stop: ([^)\s]+)\)", query)
        assert match, "native history query requires an explicit bounded stop"
        start, stop = (datetime.fromisoformat(value) for value in match.groups())
        assert timedelta(0) < stop - start <= timedelta(hours=6)
        assert org == "org-a"
        assert 'from(bucket: "bucket\\"quoted")' in query
        self.windows.append((start, stop))
        counts = Counter(
            stamp.replace(minute=0, second=0, microsecond=0)
            for stamp in self.stamps
            if start <= stamp < stop
        )
        records = [
            SimpleNamespace(values={"_time": stamp}, get_value=lambda n=count: n)
            for stamp, count in counts.items()
        ]
        return [SimpleNamespace(records=records)]


def test_weekly_counts_cover_every_point_once_across_partial_hours(monkeypatch):
    """Count each point once across contiguous six-hour windows from the start to now."""
    monkeypatch.setattr(bridge, "datetime", FrozenDatetime)
    since = NOW - timedelta(days=7)
    stamps = [since - timedelta(seconds=1), NOW]
    stamps += [since + timedelta(minutes=17 * n) for n in range(593)]
    stamps += [since + timedelta(hours=6) - timedelta(microseconds=1)] * 2
    stamps += [since + timedelta(hours=6)] * 3
    client = BoundedCountsClient(stamps)
    result = bridge.hourly_counts_influx(
        client, bridge_store.BucketTarget("org-a", 'bucket"quoted'), since
    )
    expected = Counter(
        stamp.replace(minute=0, second=0, microsecond=0)
        for stamp in stamps
        if since <= stamp < NOW
    )
    assert result == expected
    assert len(client.windows) == 28
    assert client.windows[0][0] == since
    assert client.windows[-1][1] == NOW
    assert all(left[1] == right[0] for left, right in zip(client.windows, client.windows[1:]))


def test_weekly_counts_skip_subsecond_tail_that_flux_cannot_query(monkeypatch):
    """Round both query bounds down to whole seconds, the precision that Flux can query."""

    class FractionalDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW.replace(microsecond=900_000).astimezone(tz)

    monkeypatch.setattr(bridge, "datetime", FractionalDatetime)
    week_start = NOW - timedelta(days=7)
    client = BoundedCountsClient([week_start, NOW - timedelta(microseconds=1), NOW])

    result = bridge.hourly_counts_influx(
        client,
        bridge_store.BucketTarget("org-a", 'bucket"quoted'),
        week_start.replace(microsecond=200_000),
    )

    assert len(client.windows) == 28
    assert client.windows[0][0] == week_start
    assert client.windows[-1][1] == NOW
    assert sum(result.values()) == 2


def test_counts_do_not_return_a_partial_result_after_a_later_window_fails(monkeypatch):
    """Raise when any later window fails instead of returning partial counts."""
    monkeypatch.setattr(bridge, "datetime", FrozenDatetime)
    client = BoundedCountsClient([NOW - timedelta(hours=8)])
    query = client.query

    def fail_second_window(program, *, org):
        if client.windows:
            raise RuntimeError("native query failed")
        return query(program, org=org)

    client.query = fail_second_window
    with pytest.raises(RuntimeError, match="native query failed"):
        bridge.hourly_counts_influx(
            client,
            bridge_store.BucketTarget("org-a", 'bucket"quoted'),
            NOW - timedelta(hours=8),
        )
