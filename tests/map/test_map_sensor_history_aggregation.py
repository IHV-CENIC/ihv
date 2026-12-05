"""Exercise bounded sensor summaries through the shared browser history owner."""

from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).parents[2]

SCRIPT = r"""
import assert from "node:assert/strict";
import { pathToFileURL } from "node:url";
const { SensorHistoryClient } = await import(
  pathToFileURL(process.cwd() + "/map/frontend/src/sensorHistory.ts")
);
const { aggregateSensorHistory, mergesInto } = await import(
  pathToFileURL(process.cwd() + "/map/frontend/src/sensorHistoryAggregation.ts")
);
const sensor = "sensor-0123456789abcdef01234567";
const other = "sensor-1123456789abcdef01234567";
const selection = {
  measurement: "temperature",
  start: "2026-10-26T00:00:00Z",
  stop: "2026-10-26T00:35:00Z",
};
// One loaded interval with one reading at the given source time.
const one = (start, value, time = start) => ({
  start, count: 1, mean: value, min: value, max: value,
  firstTime: time, lastTime: time, lastValue: value,
});
const series = (buckets, alias = sensor, identity = {}) => ({
  sensor: alias, device_name: null, block: null, label: null, ...identity, buckets,
});
// Five-minute summaries, as the client loads them.
const history = (items, extra = {}) => ({
  selection, intervalSeconds: 300, series: items,
  fetchedAt: "2026-10-28T19:00:00.123456789Z", ...extra,
});
const minute = 60_000;
CASE_BODY
"""

CASES = {
    "reader_output_aggregates_without_another_request": r"""
let calls = 0;
const client = new SensorHistoryClient(async (url) => {
  if (new URL(url).pathname.endsWith("/sensors"))
    return new Response(JSON.stringify({ sensors: [] }));
  calls++;
  const query = new URL(url).searchParams;
  const time = "2026-10-26T00:01:00.123456789Z";
  return new Response(JSON.stringify({
    source: "influxdb-standby", measurement: query.get("measurement"),
    start: query.get("start"), stop: query.get("stop"),
    interval_seconds: Number(query.get("interval_seconds")),
    series: [{ sensor, dev_eui: "private", buckets: [{
      start: query.get("start"), count: 1, mean: 6, min: 6, max: 6,
      first_time: time, last_time: time, last_value: 6,
    }] }],
  }));
});
const input = await client.summaries(selection, 300);
const result = aggregateSensorHistory(input, 15 * minute);
assert.equal(result.series[0].points[0].mean, 6);
assert.equal(result.series[0].points[0].lastTime, "2026-10-26T00:01:00.123456789Z");
assert.equal(calls, 1);
assert.equal(JSON.stringify(result).includes("private"), false);
""",
    "loaded_intervals_merge_into_coarser_buckets": r"""
const result = aggregateSensorHistory(history([
  series([
    one("2026-10-26T00:00:00Z", -5),
    one("2026-10-26T00:25:00Z", 5, "2026-10-26T00:29:00Z"),
  ], other),
  series([
    { start: "2026-10-26T00:00:00Z", count: 2, mean: 2, min: 1, max: 3,
      firstTime: "2026-10-26T00:00:00Z", lastTime: "2026-10-26T00:04:00Z", lastValue: 3 },
    { start: "2026-10-26T00:10:00+00:00", count: 6, mean: 6, min: 0, max: 8,
      firstTime: "2026-10-26T00:10:00Z", lastTime: "2026-10-26T00:14:59.999999999Z",
      lastValue: 8 },
    one("2026-10-26T00:15:00Z", 0),
    one("2026-10-26T00:30:00Z", 4, "2026-10-26T00:34:59.999999999Z"),
  ]),
]), 15 * minute);
assert.deepEqual(result.series.map((s) => s.sensor), [sensor, other]);
const points = result.series[0].points;
// The mean weights each loaded interval by its count: (2 × 2 + 6 × 6) / 8 = 5.
assert.deepEqual(points.map(({count, mean, min, max}) => ({count, mean, min, max})), [
  {count: 8, mean: 5, min: 0, max: 8},
  {count: 1, mean: 0, min: 0, max: 0},
  {count: 1, mean: 4, min: 4, max: 4},
]);
assert.equal(points[0].firstTime, "2026-10-26T00:00:00Z");
assert.equal(points[0].lastTime, "2026-10-26T00:14:59.999999999Z");
assert.equal(points[0].start, "2026-10-26T00:00:00.000Z");
assert.equal(points[0].stop, "2026-10-26T00:15:00.000Z");
assert.equal(points[2].stop, "2026-10-26T00:35:00.000Z");
assert.deepEqual(result.series[1].points.map((p) => p.mean), [-5, 5, null]);
""",
    "the_loaded_interval_needs_no_merge": r"""
const result = aggregateSensorHistory(history([
  series([one("2026-10-26T00:05:00Z", 2), one("2026-10-26T00:30:00Z", 3)]),
]), 5 * minute);
assert.deepEqual(
  result.series[0].points.map((p) => p.mean),
  [null, 2, null, null, null, null, 3],
);
""",
    "missing_buckets_are_explicit_gaps": r"""
const result = aggregateSensorHistory(history([
  series([
    one("2026-10-26T00:00:00Z", 2, "2026-10-26T00:01:00Z"),
    one("2026-10-26T00:30:00Z", 4),
  ]),
]), 15 * minute);
assert.deepEqual(result.series[0].points[1], {
  start: "2026-10-26T00:15:00.000Z", stop: "2026-10-26T00:30:00.000Z",
  count: 0, mean: null, min: null, max: null, firstTime: null, lastTime: null,
});
""",
    "source_timestamps_keep_their_text": r"""
const first = "2026-10-26T01:00:00.123456781+01:00";
const last = "2026-10-26T00:10:00.123456789Z";
const input = history([series([
  { ...one("2026-10-26T00:00:00Z", 10), firstTime: first },
  { ...one("2026-10-26T00:10:00Z", 20), lastTime: last },
])]);
const result = aggregateSensorHistory(input, 15 * minute);
assert.equal(result.series[0].points[0].firstTime, first);
assert.equal(result.series[0].points[0].lastTime, last);
assert.equal(input.series[0].buckets[0].firstTime, first);
""",
    "fetch_metadata_remains_visible": r"""
const input = history([]);
const result = aggregateSensorHistory(input, 15 * minute);
assert.equal(result.fetchedAt, input.fetchedAt);
assert.equal(result.intervalMilliseconds, 15 * minute);
assert.equal(result.selection.start, "2026-10-26T00:00:00.000Z");
assert.deepEqual(result.series, []);
""",
    "input_and_output_are_independent": r"""
const input = history([series([one("2026-10-26T00:00:00Z", 2)])]);
const before = structuredClone(input);
Object.freeze(input.selection);
Object.freeze(input.series[0].buckets[0]); Object.freeze(input.series[0].buckets);
Object.freeze(input.series[0]); Object.freeze(input.series); Object.freeze(input);
const result = aggregateSensorHistory(input, 15 * minute);
result.selection.measurement = "changed";
result.series[0].points[0].mean = 999;
assert.deepEqual(input, before);
assert.equal(aggregateSensorHistory(input, 15 * minute).series[0].points[0].mean, 2);
""",
    "intervals_must_merge_exactly": r"""
const input = history([series([one("2026-10-26T00:00:00Z", 2)])]);
for (const interval of [0, -1, NaN, Infinity, 1.5, "900000", 2**53, minute, 7 * minute])
  assert.throws(() => aggregateSensorHistory(input, interval), /interval/);
assert.equal(mergesInto(input, 15 * minute), true);
assert.equal(mergesInto(input, 5 * minute), true);
assert.equal(mergesInto(input, 24 * 60 * minute), true);
for (const interval of [minute, 7 * minute, 1.5, "900000", 0, NaN])
  assert.equal(mergesInto(input, interval), false);
""",
    "output_bounds": r"""
const day = 24 * 60 * minute;
const many = history(Array.from({length: 8}, (_, i) =>
  series([one("2026-10-26T00:00:00Z", i)], "sensor-" + i.toString(16).padStart(24, "0"))),
  {selection: {...selection, stop: "2026-11-26T00:00:00Z"}});
assert.throws(() => aggregateSensorHistory(many, 15 * minute), /longer interval/);
assert.equal(aggregateSensorHistory(many, day).series.length, 8);
""",
    "exact_output_limit": r"""
// 20,000 minutes after the start.
const input = history([series([one(selection.start, 2)])], {
  intervalSeconds: 60, selection: {...selection, stop: "2026-11-08T21:20:00Z"},
});
assert.equal(aggregateSensorHistory(input, minute).series[0].points.length, 20000);
assert.throws(() => aggregateSensorHistory({...input,
  selection: {...input.selection, stop: "2026-11-08T21:20:00.001Z"},
}, minute), /longer interval/);
""",
    "finite_extreme_values_have_finite_mean": r"""
const extreme = (start, value, count) => ({ ...one(start, value), count });
const merged = (a, b) => aggregateSensorHistory(history([series([
  extreme("2026-10-26T00:00:00Z", a, 2), extreme("2026-10-26T00:05:00Z", b, 1),
])]), 15 * minute).series[0].points[0];
const point = merged(Number.MAX_VALUE, -Number.MAX_VALUE);
assert.ok(Number.isFinite(point.mean));
assert.ok(Math.abs(point.mean / (Number.MAX_VALUE / 3) - 1) < 1e-14);
assert.equal(point.count, 3);
assert.equal(merged(Number.MAX_VALUE, Number.MAX_VALUE).mean, Number.MAX_VALUE);
assert.equal(merged(-Number.MAX_VALUE, -Number.MAX_VALUE).mean, -Number.MAX_VALUE);
""",
    "inventory_identity_follows_each_alias": r"""
const device = {device_name: "SDI-12-LS-US915-1", block: "P", label: "Soil Matric Sensor - P"};
const result = aggregateSensorHistory(history([
  series([one("2026-10-26T00:00:00Z", 1)], sensor, device),
  series([one("2026-10-26T00:00:00Z", 3)], other),
]), 15 * minute);
assert.deepEqual(result.series.map(({sensor, device}) => [sensor, device]), [
  [sensor, {name: "SDI-12-LS-US915-1", block: "P", label: "Soil Matric Sensor - P"}],
  [other, null],
]);
""",
    "invalid_histories_do_not_enter_a_summary": r"""
for (const buckets of [
  [one(selection.stop, 1)],
  [one("2026-10-25T23:55:00Z", 1)],
  [one("2026-10-26T00:01:00Z", 1)],
  [one("2026-10-26T00:05:00Z", 1), one("2026-10-26T00:00:00Z", 2)],
  [one("2026-10-26T00:05:00Z", 1), one("2026-10-26T00:05:00Z", 2)],
]) assert.throws(
  () => aggregateSensorHistory(history([series(buckets)]), 15 * minute),
  /invalid/,
);
const twice = series([one("2026-10-26T00:00:00Z", 1)]);
assert.throws(() => aggregateSensorHistory(history([twice, twice]), 15 * minute), /invalid/);
for (const extra of [{intervalSeconds: 0}, {intervalSeconds: 1.5}, {fetchedAt: "invalid"},
  {series: {}}])
  assert.throws(() => aggregateSensorHistory(history([], extra), 15 * minute));
""",
}


@pytest.mark.parametrize("case", CASES)
def test_sensor_history_aggregation_contract(case: str) -> None:
    """Check independent examples through the function used by chart consumers."""
    result = subprocess.run(
        ["node", "--input-type=module", "-e", SCRIPT.replace("CASE_BODY", CASES[case])],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 0, result.stderr
