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
const { aggregateSensorHistory } = await import(
  pathToFileURL(process.cwd() + "/map/frontend/src/sensorHistoryAggregation.ts")
);
const sensor = "sensor-0123456789abcdef01234567";
const other = "sensor-1123456789abcdef01234567";
const selection = {
  measurement: "temperature",
  start: "2026-10-26T00:00:00Z",
  stop: "2026-10-26T00:35:00Z",
};
const reading = (time, value, alias = sensor) => ({
  time, value, sensor: alias, measurement: "temperature",
});
const history = (readings, extra = {}) => ({
  selection, readings, pages: 1, nextOffset: null,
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
  return new Response(JSON.stringify({
    source: "influxdb-standby", measurement: query.get("measurement"),
    start: query.get("start"), stop: query.get("stop"), limit: 5000,
    offset: 0, next_offset: null,
    readings: [{...reading("2026-10-26T00:01:00.123456789Z", 6), dev_eui: "private"}],
  }));
});
const input = await client.read(selection);
const result = aggregateSensorHistory(input, 15 * minute);
assert.equal(result.series[0].points[0].mean, 6);
assert.equal(result.series[0].points[0].lastTime, "2026-10-26T00:01:00.123456789Z");
assert.equal(calls, 1);
assert.equal(JSON.stringify(result).includes("private"), false);
""",
    "independent_sensors_and_exact_bucket_edges": r"""
const result = aggregateSensorHistory(history([
  reading("2026-10-26T00:34:59.999999999Z", 4),
  reading("2026-10-26T00:00:00Z", -5, other),
  reading("2026-10-26T00:15:00Z", 0),
  reading("2026-10-26T00:14:59.999999999Z", 8),
  reading("2026-10-26T00:00:00Z", 2),
  reading("2026-10-26T00:29:00Z", 5, other),
]), 15 * minute);
assert.deepEqual(result.series.map((s) => s.sensor), [sensor, other]);
const points = result.series[0].points;
assert.deepEqual(points.map(({count, mean, min, max}) => ({count, mean, min, max})), [
  {count: 2, mean: 5, min: 2, max: 8},
  {count: 1, mean: 0, min: 0, max: 0},
  {count: 1, mean: 4, min: 4, max: 4},
]);
assert.equal(points[0].start, "2026-10-26T00:00:00.000Z");
assert.equal(points[0].stop, "2026-10-26T00:15:00.000Z");
assert.equal(points[2].stop, "2026-10-26T00:35:00.000Z");
assert.deepEqual(result.series[1].points.map((p) => p.mean), [-5, 5, null]);
""",
    "missing_buckets_are_explicit_gaps": r"""
const result = aggregateSensorHistory(history([
  reading("2026-10-26T00:01:00Z", 2),
  reading("2026-10-26T00:31:00Z", 4),
]), 15 * minute);
assert.deepEqual(result.series[0].points[1], {
  start: "2026-10-26T00:15:00.000Z", stop: "2026-10-26T00:30:00.000Z",
  count: 0, mean: null, min: null, max: null, firstTime: null, lastTime: null,
});
""",
    "source_timestamp_precision_and_offset_order": r"""
const first = "2026-10-26T01:00:00.123456781+01:00";
const last = "2026-10-26T00:00:00.123456789Z";
const input = history([reading(last, 20), reading(first, 10)]);
const result = aggregateSensorHistory(input, 15 * minute);
assert.equal(result.series[0].points[0].firstTime, first);
assert.equal(result.series[0].points[0].lastTime, last);
assert.equal(input.readings[0].time, last);
assert.equal(input.readings[1].time, first);
// The newest reading is chosen by instant, not by its text.
assert.equal(result.newestTime, last);
""",
    "partial_history_and_fetch_metadata_remain_visible": r"""
const input = history([], {pages: 4, nextOffset: 20000});
const result = aggregateSensorHistory(input, 15 * minute);
assert.equal(result.partial, true);
assert.equal(result.pages, 4);
assert.equal(result.nextOffset, 20000);
assert.equal(result.fetchedAt, input.fetchedAt);
assert.equal(result.intervalMilliseconds, 15 * minute);
assert.deepEqual(result.series, []);
assert.equal(result.newestTime, null);
assert.equal(aggregateSensorHistory(history([]), 15 * minute).partial, false);
""",
    "input_and_output_are_independent": r"""
const input = history([reading("2026-10-26T00:01:00Z", 2)]);
const before = structuredClone(input);
Object.freeze(input.selection);
Object.freeze(input.readings[0]); Object.freeze(input.readings); Object.freeze(input);
const result = aggregateSensorHistory(input, 15 * minute);
result.selection.measurement = "changed";
result.series[0].points[0].mean = 999;
assert.deepEqual(input, before);
assert.equal(aggregateSensorHistory(input, 15 * minute).series[0].points[0].mean, 2);
""",
    "invalid_intervals_and_output_bounds": r"""
const input = history([reading("2026-10-26T00:01:00Z", 2)]);
for (const interval of [0, -1, NaN, Infinity, 1.5, "60000", 2**53])
  assert.throws(() => aggregateSensorHistory(input, interval));
assert.throws(() => aggregateSensorHistory(input, 1), /larger time interval/);
const day = 24 * 60 * minute;
const many = history(Array.from({length: 8}, (_, i) =>
  reading("2026-10-26T00:01:00Z", i, "sensor-" + i.toString(16).padStart(24, "0"))),
  {selection: {...selection, stop: "2026-11-26T00:00:00Z"}});
assert.throws(() => aggregateSensorHistory(many, 15 * minute), /larger time interval/);
assert.equal(aggregateSensorHistory(many, day).series.length, 8);
""",
    "exact_output_limit": r"""
const input = history([reading(selection.start, 2)], {
  selection: {...selection, stop: "2026-10-26T00:00:20Z"},
});
assert.equal(aggregateSensorHistory(input, 1).series[0].points.length, 20000);
assert.throws(() => aggregateSensorHistory({...input,
  selection: {...input.selection, stop: "2026-10-26T00:00:20.001Z"},
}, 1), /larger time interval/);
""",
    "finite_extreme_values_have_finite_mean": r"""
const result = aggregateSensorHistory(history([
  reading("2026-10-26T00:01:00Z", Number.MAX_VALUE),
  reading("2026-10-26T00:02:00Z", Number.MAX_VALUE),
  reading("2026-10-26T00:03:00Z", -Number.MAX_VALUE),
]), 15 * minute);
const point = result.series[0].points[0];
assert.ok(Number.isFinite(point.mean));
assert.ok(Math.abs(point.mean / (Number.MAX_VALUE / 3) - 1) < 1e-14);
assert.equal(point.count, 3);
""",
    "inventory_identity_follows_each_alias": r"""
const device = {device_name: "SDI-12-LS-US915-1", block: "P", label: "Soil Matric Sensor - P"};
const third = "sensor-2123456789abcdef01234567";
const result = aggregateSensorHistory(history([
  {...reading("2026-10-26T00:01:00Z", 1), ...device},
  {...reading("2026-10-26T00:20:00Z", 2), ...device},
  reading("2026-10-26T00:02:00Z", 3, other),
  {...reading("2026-10-26T00:03:00Z", 4, third), ...device},
  {...reading("2026-10-26T00:04:00Z", 5, third), ...device, block: "Q"},
]), 15 * minute);
assert.deepEqual(result.series.map(({sensor, device}) => [sensor, device]), [
  [sensor, {name: "SDI-12-LS-US915-1", block: "P", label: "Soil Matric Sensor - P"}],
  [other, null],
  [third, null],
]);
""",
    "invalid_readings_do_not_enter_a_summary": r"""
for (const row of [
  reading(selection.stop, 1), reading("2026-10-25T23:59:59Z", 1),
  reading("2026-10-26T00:01:00Z", Infinity),
  reading("2026-10-26T00:01:00Z", 1, "raw-device"),
  {...reading("2026-10-26T00:01:00Z", 1), measurement: "co2"},
]) assert.throws(() => aggregateSensorHistory(history([row]), 15 * minute));
for (const extra of [{nextOffset: 1}, {pages: 0}, {fetchedAt: "invalid"}])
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
