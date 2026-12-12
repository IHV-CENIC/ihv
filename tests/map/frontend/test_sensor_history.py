"""Exercise the browser history reader through its caller-facing interface."""

from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).parents[3]

SCRIPT = r"""
import assert from "node:assert/strict";
import { pathToFileURL } from "node:url";
const { SensorHistoryClient } = await import(
  pathToFileURL(process.cwd() + "/map/frontend/src/sensorHistory.ts")
);
const selection = {
  measurement: "temperature",
  start: "2026-10-26T00:00:00Z",
  stop: "2026-10-27T00:00:00Z",
};
const sensor = "sensor-0123456789abcdef01234567";
// One interval as the API returns it. Summaries arrive without labels. The client takes them
// from the sensor list.
const bucket = {
  start: "2026-10-26T12:00:00+00:00",
  count: 3,
  mean: -3.25,
  min: -4.5,
  max: -2,
  first_time: "2026-10-26T12:00:00.123456789Z",
  last_time: "2026-10-26T12:59:30.5Z",
  last_value: -2,
};
const identity = {
  sensor,
  device_name: "SDI-12-LS-US915-3",
  dev_eui: "a8404166ab5c5efb",
  block: "I",
  label: "Weather Station - I",
  latitude: 38.4553,
};
// The same interval in the client, with the display fields of its alias.
const summary = {
  start: bucket.start,
  count: 3,
  mean: -3.25,
  min: -4.5,
  max: -2,
  firstTime: bucket.first_time,
  lastTime: bucket.last_time,
  lastValue: -2,
};
const series = {
  sensor,
  device_name: identity.device_name,
  block: identity.block,
  label: identity.label,
  buckets: [summary],
};
const requests = [];
const sensorRequests = [];
const response = (body, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
// Answer the sensor list and pass every other request to the case's handler.
const api =
  (handler, sensors = () => response({ sensors: [identity] })) =>
  function (url, init) {
    if (new URL(url).pathname.endsWith("/sensors")) {
      sensorRequests.push(url);
      return sensors(url);
    }
    return handler.call(this, url, init);
  };
function summaries(url, items = [{ sensor, buckets: [bucket] }]) {
  const q = new URL(url).searchParams;
  return {
    source: "influxdb-standby",
    measurement: q.get("measurement"),
    start: q.get("start"),
    stop: q.get("stop"),
    interval_seconds: Number(q.get("interval_seconds")),
    series: items,
  };
}
const good = api(async (url, init) => {
  requests.push({ url, init });
  return response(summaries(url));
});
CASE_BODY
"""

CASES = {
    "fetch_uses_its_global_receiver": r"""
const client = new SensorHistoryClient(api(async function (url) {
  assert.equal(this, undefined);
  return response(new URL(url).pathname.endsWith("/measurements")
    ? { measurements: ["temperature"] }
    : summaries(url));
}));
assert.deepEqual(await client.measurements(), ["temperature"]);
assert.deepEqual((await client.summaries(selection, 3600)).series, [series]);
""",
    "request_precision_and_privacy": r"""
const client = new SensorHistoryClient(api(async (url, init) => {
  requests.push({ url, init });
  const extra = { dev_eui: "private", coordinates: [1, 2], label: "Spoofed label" };
  return response(summaries(url, [{ sensor, ...extra, buckets: [{ ...bucket, ...extra }] }]));
}));
const result = await client.summaries(selection, 3600);
assert.deepEqual(result.series, [series]);
assert.equal(result.intervalSeconds, 3600);
assert.equal(result.series[0].buckets[0].firstTime, "2026-10-26T12:00:00.123456789Z");
const url = new URL(requests[0].url);
assert.equal(url.origin, "https://nrp-thingsboard-influxdb.nrp-nautilus.io");
assert.equal(url.pathname, "/anonymous/v1/summaries");
assert.deepEqual(Object.fromEntries(url.searchParams), {
  measurement: "temperature",
  start: "2026-10-26T00:00:00.000Z",
  stop: "2026-10-27T00:00:00.000Z",
  interval_seconds: "3600",
});
assert.equal(requests[0].init.credentials, "omit");
assert.equal(requests[0].init.redirect, "error");
assert.equal(requests[0].init.method, "GET");
assert.deepEqual(requests[0].init.headers, { Accept: "application/json" });
""",
    "invalid_selections_never_query": r"""
const client = new SensorHistoryClient(api(async (url) => {
  requests.push(url);
  return response(summaries(url, []));
}));
for (const bad of [
  { ...selection, start: "2026-10-26T00:00:00" },
  { ...selection, start: "2026-02-30T00:00:00Z" },
  { ...selection, start: selection.stop },
  { ...selection, stop: "2026-12-27T00:00:00Z" },
  { ...selection, measurement: "temperature&bucket=private" },
  { ...selection, measurement: undefined },
])
  await assert.rejects(client.summaries(bad, 3600));
// 31 days hold 8,928 intervals of 5 minutes. The API allows at most 10,000 in one window.
const month = { ...selection, stop: "2026-11-26T00:00:00Z" };
for (const interval of [0, 59, 86401, 90.5, "3600", NaN, 60])
  await assert.rejects(client.summaries(month, interval), /interval/);
assert.equal(requests.length, 0);
await client.summaries(month, 300);
assert.equal(requests.length, 1);
""",
    "response_must_match_the_request": r"""
for (const change of [
  (p) => (p.stop = "2026-10-28T00:00:00Z"),
  (p) => (p.source = "primary"),
  (p) => (p.measurement = "co2"),
  (p) => (p.interval_seconds = 1800),
  (p) => (p.series = {}),
  (p) => (p.series = [p.series[0], p.series[0]]),
  (p) => (p.series = [{ sensor, buckets: [] }]),
  (p) => (p.series[0].sensor = "raw-device-name"),
]) {
  const client = new SensorHistoryClient(api(async (url) => {
    const p = summaries(url);
    change(p);
    return response(p);
  }));
  await assert.rejects(client.summaries(selection, 3600));
}
""",
    "summary_contract": r"""
const later = {
  ...bucket,
  start: "2026-10-26T13:00:00Z",
  first_time: "2026-10-26T13:00:00Z",
  last_time: "2026-10-26T13:00:00Z",
};
for (const buckets of [
  [{ ...bucket, start: "2026-10-26T12:30:00+00:00" }],
  [{ ...bucket, start: "2026-10-27T00:00:00Z" }],
  [{ ...bucket, start: "2026-10-25T23:00:00Z" }],
  [{ ...bucket, count: 0 }],
  [{ ...bucket, count: 1.5 }],
  [{ ...bucket, count: "3" }],
  [{ ...bucket, mean: "3.25" }],
  [{ ...bucket, min: null }],
  [{ ...bucket, max: -5 }],
  [{ ...bucket, last_value: 1 }],
  [{ ...bucket, first_time: "2026-10-26T11:59:59.999Z" }],
  [{ ...bucket, last_time: "2026-10-26T13:00:00Z" }],
  [{ ...bucket, first_time: "2026-10-26T12:59:30.500000001Z" }],
  [{ ...bucket, last_time: "invalid" }],
  [later, bucket],
  [bucket, bucket],
]) {
  const client = new SensorHistoryClient(
    api(async (url) => response(summaries(url, [{ sensor, buckets }]))),
  );
  await assert.rejects(client.summaries(selection, 3600), /invalid summary/);
}
""",
    "the_final_interval_ends_at_the_window_stop": r"""
const short = { ...selection, stop: "2026-10-26T00:35:00Z" };
const final = (last_time) => ({
  ...bucket, start: "2026-10-26T00:30:00Z", first_time: "2026-10-26T00:30:00Z", last_time,
});
const at = (time) => new SensorHistoryClient(
  api(async (url) => response(summaries(url, [{ sensor, buckets: [final(time)] }]))),
);
await assert.rejects(at("2026-10-26T00:35:00Z").summaries(short, 900), /invalid summary/);
const kept = await at("2026-10-26T00:34:59.999999999Z").summaries(short, 900);
assert.equal(kept.series[0].buckets[0].lastTime, "2026-10-26T00:34:59.999999999Z");
""",
    "success_cache_is_bounded_and_isolated": r"""
let now = 100000;
const client = new SensorHistoryClient(good, () => now);
const a = await client.summaries(selection, 3600);
a.series[0].buckets[0].mean = 999;
a.selection.measurement = "bad";
const b = await client.summaries({ ...selection, start: "2026-10-26T00:00:00+00:00" }, 3600);
assert.equal(requests.length, 1);
assert.equal(b.series[0].buckets[0].mean, -3.25);
assert.equal(b.selection.measurement, "temperature");
now += 60000;
await client.summaries(selection, 3600);
assert.equal(requests.length, 2);
""",
    "a_finer_cached_interval_answers_a_coarser_request": r"""
const client = new SensorHistoryClient(api(async (url) => {
  requests.push(url);
  return response(summaries(url, []));
}));
await client.summaries(selection, 900);
// The caller merges the cached 15-minute intervals into days.
assert.equal((await client.summaries(selection, 86400)).intervalSeconds, 900);
assert.equal(requests.length, 1);
// 900 seconds do not divide 600, so a finer request reads again.
assert.equal((await client.summaries(selection, 600)).intervalSeconds, 600);
assert.equal(requests.length, 2);
// Both copies divide 1,800 seconds. The coarser one needs less merging.
assert.equal((await client.summaries(selection, 1800)).intervalSeconds, 900);
await client.summaries({ ...selection, stop: "2026-10-26T23:00:00Z" }, 86400);
assert.equal(requests.length, 3);
""",
    "cache_eviction": r"""
const client = new SensorHistoryClient(api(async (url) => {
  requests.push(url);
  return response(summaries(url, []));
}));
await client.summaries(selection, 3600);
for (let i = 1; i <= 8; i++)
  await client.summaries({ ...selection, measurement: "value_" + i }, 3600);
await client.summaries(selection, 3600);
assert.equal(requests.length, 10);
""",
    "failures_do_not_cache_or_echo_upstream": r"""
let attempt = 0;
const client = new SensorHistoryClient(api(async (url) => {
  attempt++;
  if (attempt === 1) return response({ error: "private token" }, 502);
  return response(summaries(url));
}));
await assert.rejects(client.summaries(selection, 3600), (e) => !e.message.includes("private"));
await client.summaries(selection, 3600);
assert.equal(attempt, 2);
const throttled = new SensorHistoryClient(api(async () =>
  response({ error: "private token" }, 429),
));
await assert.rejects(throttled.summaries(selection, 3600), /busy/);
const broken = new SensorHistoryClient(api(async () => {
  throw new Error("private token");
}));
await assert.rejects(broken.summaries(selection, 3600), (e) => !e.message.includes("private"));
""",
    "cancelled_selection_never_caches": r"""
const controller = new AbortController();
const client = new SensorHistoryClient(api(async (url, init) => {
  requests.push(url);
  controller.abort();
  return response(summaries(url));
}));
await assert.rejects(
  client.summaries(selection, 3600, controller.signal),
  (e) => e.name === "AbortError",
);
await assert.rejects(
  client.summaries(selection, 3600, controller.signal),
  (e) => e.name === "AbortError",
);
assert.equal(requests.length, 1);
""",
    "oversized_and_invalid_response": r"""
const large = new SensorHistoryClient(
  api(async () => new Response("x".repeat(8 * 1024 * 1024 + 1))),
);
await assert.rejects(large.summaries(selection, 3600), /too large.*longer interval/i);
const invalid = new SensorHistoryClient(api(async () => new Response("not json")));
await assert.rejects(invalid.summaries(selection, 3600), /could not be read/);
""",
    "sensor_list_labels_series_by_alias": r"""
const other = "sensor-ffffffffffffffffffffffff";
const client = new SensorHistoryClient(api(async (url) => {
  requests.push(url);
  return response(summaries(url, [
    { sensor, buckets: [bucket] },
    { sensor: other, buckets: [bucket] },
  ]));
}));
const first = await client.summaries(selection, 3600);
assert.deepEqual(first.series, [
  series,
  { sensor: other, device_name: null, block: null, label: null, buckets: [summary] },
]);
await client.summaries({ ...selection, start: "2026-10-26T06:00:00Z" }, 3600);
assert.equal(sensorRequests.length, 1);
assert.equal(requests.length, 2);
""",
    "sensor_list_failure_is_not_cached": r"""
let attempt = 0;
const failing = new SensorHistoryClient(
  api(
    async (url) => response(summaries(url)),
    async () => (++attempt === 1
      ? response({ error: "private token" }, 502)
      : response({ sensors: [identity] })),
  ),
);
await assert.rejects(
  failing.summaries(selection, 3600),
  (e) => !e.message.includes("private"),
);
assert.deepEqual((await failing.summaries(selection, 3600)).series, [series]);
assert.equal(attempt, 2);
""",
    "invalid_sensor_list_rejects": r"""
for (const body of [
  { sensors: [identity, identity] },
  { sensors: [{ ...identity, sensor: "raw-device-name" }] },
  { sensors: "all" },
  { sensors: Array.from({ length: 1001 }, (_, i) => ({
    sensor: "sensor-" + i.toString(16).padStart(24, "0"),
  })) },
  [],
]) {
  const client = new SensorHistoryClient(
    api(async (url) => response(summaries(url)), async () => response(body)),
  );
  await assert.rejects(client.summaries(selection, 3600));
}
""",
    "invalid_inventory_text_becomes_null": r"""
for (const [extra, expected] of [
  [{ device_name: 12 }, { device_name: null }],
  [{ block: "x".repeat(121) }, { block: null }],
  [{ block: "x".repeat(120) }, { block: "x".repeat(120) }],
  [{ label: "Weather\nStation" }, { label: null }],
  [{ label: "Station \u202e1" }, { label: null }],
  [{ device_name: "" }, { device_name: null }],
  [{ device_name: "   " }, { device_name: null }],
  [
    { device_name: undefined, block: undefined, label: undefined },
    { device_name: null, block: null, label: null },
  ],
]) {
  const client = new SensorHistoryClient(
    api(
      async (url) => response(summaries(url)),
      async () => response({ sensors: [{ ...identity, ...extra }] }),
    ),
  );
  const result = await client.summaries(selection, 3600);
  assert.deepEqual(result.series, [{ ...series, ...expected }]);
}
""",
    "a_full_chart_fits_the_size_bound": r"""
// The chart shows at most 20,000 intervals. Use long numbers and the API's separators.
const week = { ...selection, stop: "2026-11-02T00:00:00Z" };
const long = -1.2345678901234567e-300;
const client = new SensorHistoryClient(api(async (url) => {
  const items = Array.from({ length: 10 }, (_, s) => ({
    sensor: "sensor-" + s.toString(16).padStart(24, "0"),
    buckets: Array.from({ length: 2000 }, (_, i) => {
      const start = new Date(Date.parse(week.start) + i * 300_000).toISOString();
      const time = start.replace(".000Z", ".123456789+00:00");
      return { start: start.replace(".000Z", "+00:00"), count: 1234567, mean: long,
        min: long, max: long, first_time: time, last_time: time, last_value: long };
    }),
  }));
  const body = JSON.stringify(summaries(url, items))
    .replaceAll(",", ", ")
    .replaceAll('":', '": ');
  assert.ok(body.length > 5 * 1024 * 1024);
  return new Response(body);
}));
const result = await client.summaries(week, 300);
assert.equal(result.series.length, 10);
assert.equal(result.series[9].buckets.length, 2000);
""",
    "measurement_discovery": r"""
const client = new SensorHistoryClient(async () =>
  response({ measurements: ["temperature", "soil_water_1"] }),
);
assert.deepEqual(await client.measurements(), ["temperature", "soil_water_1"]);
for (const values of [["temperature", "temperature"], ["dev_eui=private"], [12]]) {
  const bad = new SensorHistoryClient(async () => response({ measurements: values }));
  await assert.rejects(bad.measurements());
}
""",
}


@pytest.mark.parametrize("case", CASES)
def test_sensor_history_contract(case: str) -> None:
    """Verify bounded requests, exact windows, source precision and sanitized results."""
    script = SCRIPT.replace("CASE_BODY", CASES[case])
    result = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 0, result.stderr
