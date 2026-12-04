"""Exercise the browser history reader through its caller-facing interface."""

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
const selection = {
  measurement: "temperature",
  start: "2026-10-26T00:00:00Z",
  stop: "2026-10-27T00:00:00Z",
};
// Readings arrive without labels. The client takes them from the sensor list.
const reading = {
  time: "2026-10-26T12:00:00.123456789Z",
  sensor: "sensor-0123456789abcdef01234567",
  measurement: "temperature",
  value: -3.25,
};
const identity = {
  sensor: reading.sensor,
  device_name: "SDI-12-LS-US915-3",
  dev_eui: "a8404166ab5c5efb",
  block: "I",
  label: "Weather Station - I",
  latitude: 38.4553,
};
const row = {
  ...reading,
  device_name: identity.device_name,
  block: identity.block,
  label: identity.label,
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
function page(url, readings = [reading], next = null) {
  const q = new URL(url).searchParams;
  return {
    source: "influxdb-standby",
    start: q.get("start"),
    stop: q.get("stop"),
    measurement: q.get("measurement"),
    limit: Number(q.get("limit")),
    offset: Number(q.get("offset")),
    next_offset: next,
    readings,
  };
}
const good = api(async (url, init) => {
  requests.push({ url, init });
  return response(page(url));
});
CASE_BODY
"""

CASES = {
    "fetch_uses_its_global_receiver": r"""
const client = new SensorHistoryClient(api(async function (url) {
  assert.equal(this, undefined);
  return response(new URL(url).pathname.endsWith("/measurements")
    ? { measurements: ["temperature"] }
    : page(url));
}));
assert.deepEqual(await client.measurements(), ["temperature"]);
assert.deepEqual((await client.read(selection)).readings, [row]);
""",
    "source_precision_and_privacy": r"""
const client = new SensorHistoryClient(api(async (url, init) => {
  requests.push({ url, init });
  const extra = { dev_eui: "private", coordinates: [1, 2], label: "Spoofed label" };
  return response(page(url, [{ ...reading, ...extra }]));
}));
const result = await client.read(selection);
assert.deepEqual(result.readings, [row]);
assert.equal(result.nextOffset, null);
assert.equal(result.pages, 1);
assert.equal(result.readings[0].time, row.time);
assert.equal(requests[0].init.credentials, "omit");
assert.equal(requests[0].init.redirect, "error");
assert.equal(requests[0].init.method, "GET");
assert.deepEqual(requests[0].init.headers, { Accept: "application/json" });
assert.equal(
  new URL(requests[0].url).origin,
  "https://nrp-thingsboard-influxdb.nrp-nautilus.io",
);
""",
    "empty_decoded_page_still_advances": r"""
const client = new SensorHistoryClient(api(async (url) => {
  requests.push(url);
  return response(
    page(url, requests.length === 1 ? [] : [row], requests.length === 1 ? 5000 : null),
  );
}));
const result = await client.read(selection);
assert.equal(result.pages, 2);
assert.deepEqual(result.readings, [row]);
assert.equal(result.nextOffset, null);
const [first, second] = requests.map((url) => new URL(url).searchParams);
assert.equal(second.get("offset"), "5000");
assert.equal(first.get("start"), second.get("start"));
assert.equal(first.get("stop"), second.get("stop"));
""",
    "page_bound_reports_partial": r"""
const client = new SensorHistoryClient(api(async (url) => {
  requests.push(url);
  return response(page(url, [], requests.length * 5000));
}));
const result = await client.read(selection);
assert.equal(result.pages, 4);
assert.equal(requests.length, 4);
assert.equal(result.nextOffset, 20000);
assert.deepEqual(result.readings, []);
""",
    "invalid_selections_never_query": r"""
const client = new SensorHistoryClient(good);
for (const bad of [
  { ...selection, start: "2026-10-26T00:00:00" },
  { ...selection, start: "2026-02-30T00:00:00Z" },
  { ...selection, start: selection.stop },
  { ...selection, stop: "2026-12-27T00:00:00Z" },
  { ...selection, measurement: "temperature&bucket=private" },
  { ...selection, measurement: undefined },
])
  await assert.rejects(client.read(bad));
assert.equal(requests.length, 0);
""",
    "page_identity_and_cursor": r"""
for (const change of [
  (p) => (p.next_offset = 0),
  (p) => (p.next_offset = "bad"),
  (p) => (p.offset = 5000),
  (p) => (p.stop = "2026-10-28T00:00:00Z"),
  (p) => (p.source = "primary"),
  (p) => (p.measurement = "co2"),
  (p) => (p.limit = 50000),
]) {
  const client = new SensorHistoryClient(api(async (url) => {
    const p = page(url);
    change(p);
    return response(p);
  }));
  await assert.rejects(client.read(selection));
}
""",
    "reading_contract": r"""
for (const bad of [
  { ...reading, sensor: "raw-device-name" },
  { ...reading, measurement: "co2" },
  { ...reading, time: selection.stop },
  { ...reading, time: "2026-10-25T00:00:00Z" },
  { ...reading, time: "invalid" },
  { ...reading, value: "3.25" },
  { ...reading, value: null },
]) {
  const client = new SensorHistoryClient(api(async (url) => response(page(url, [bad]))));
  await assert.rejects(client.read(selection));
}
""",
    "success_cache_is_bounded_and_isolated": r"""
let now = 100000;
const client = new SensorHistoryClient(good, () => now);
const a = await client.read(selection);
a.readings[0].value = 999;
a.selection.measurement = "bad";
const b = await client.read({ ...selection, start: "2026-10-26T00:00:00+00:00" });
assert.equal(requests.length, 1);
assert.equal(b.readings[0].value, row.value);
assert.equal(b.selection.measurement, "temperature");
now += 60000;
await client.read(selection);
assert.equal(requests.length, 2);
""",
    "cache_eviction": r"""
const client = new SensorHistoryClient(api(async (url) => {
  requests.push(url);
  return response(page(url, []));
}));
await client.read(selection);
for (let i = 1; i <= 8; i++)
  await client.read({ ...selection, measurement: "value_" + i });
await client.read(selection);
assert.equal(requests.length, 10);
""",
    "failures_do_not_cache_or_echo_upstream": r"""
let attempt = 0;
const client = new SensorHistoryClient(api(async (url) => {
  attempt++;
  if (attempt === 1) return response({ error: "private token" }, 502);
  return response(page(url));
}));
await assert.rejects(client.read(selection), (e) => !e.message.includes("private"));
await client.read(selection);
assert.equal(attempt, 2);
const throttled = new SensorHistoryClient(api(async () =>
  response({ error: "private token" }, 429),
));
await assert.rejects(throttled.read(selection), /busy/);
const broken = new SensorHistoryClient(api(async () => {
  throw new Error("private token");
}));
await assert.rejects(broken.read(selection), (e) => !e.message.includes("private"));
""",
    "cancelled_selection_never_caches": r"""
const controller = new AbortController();
const client = new SensorHistoryClient(api(async (url, init) => {
  requests.push(url);
  controller.abort();
  return response(page(url));
}));
await assert.rejects(
  client.read(selection, controller.signal),
  (e) => e.name === "AbortError",
);
await assert.rejects(
  client.read(selection, controller.signal),
  (e) => e.name === "AbortError",
);
assert.equal(requests.length, 1);
""",
    "oversized_and_invalid_response": r"""
for (const value of ["x".repeat(2 * 1024 * 1024 + 1), "not json"]) {
  const client = new SensorHistoryClient(api(async () => new Response(value)));
  await assert.rejects(client.read(selection));
}
""",
    "sensor_list_labels_readings_by_alias": r"""
const other = { ...reading, sensor: "sensor-ffffffffffffffffffffffff" };
const client = new SensorHistoryClient(api(async (url) => {
  requests.push(url);
  return response(page(url, [reading, other], requests.length === 1 ? 5000 : null));
}));
const first = await client.read(selection);
assert.deepEqual(first.readings.slice(0, 2), [
  row,
  { ...other, device_name: null, block: null, label: null },
]);
await client.read({ ...selection, start: "2026-10-26T06:00:00Z" });
assert.equal(sensorRequests.length, 1);
assert.equal(requests.length, 3);
for (const url of requests) assert.equal(new URL(url).searchParams.has("include_metadata"), false);
""",
    "sensor_list_failure_is_not_cached": r"""
let attempt = 0;
const failing = new SensorHistoryClient(
  api(
    async (url) => response(page(url)),
    async () => (++attempt === 1 ? response({ error: "private token" }, 502) : response({ sensors: [identity] })),
  ),
);
await assert.rejects(failing.read(selection), (e) => !e.message.includes("private"));
assert.deepEqual((await failing.read(selection)).readings, [row]);
assert.equal(attempt, 2);
""",
    "invalid_sensor_list_rejects": r"""
for (const body of [
  { sensors: [identity, identity] },
  { sensors: [{ ...identity, sensor: "raw-device-name" }] },
  { sensors: "all" },
  { sensors: Array.from({ length: 1001 }, (_, i) => ({ sensor: "sensor-" + i.toString(16).padStart(24, "0") })) },
  [],
]) {
  const client = new SensorHistoryClient(api(async (url) => response(page(url)), async () => response(body)));
  await assert.rejects(client.read(selection));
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
  [{ device_name: undefined, block: undefined, label: undefined }, { device_name: null, block: null, label: null }],
]) {
  const client = new SensorHistoryClient(
    api(async (url) => response(page(url)), async () => response({ sensors: [{ ...identity, ...extra }] })),
  );
  assert.deepEqual((await client.read(selection)).readings, [{ ...row, ...expected }]);
}
""",
    "full_page_fits_the_size_bound": r"""
const client = new SensorHistoryClient(api(async (url) => {
  const body = JSON.stringify(page(url, Array(5000).fill(reading)));
  assert.ok(body.length > 512 * 1024);
  return new Response(body);
}));
const { readings } = await client.read(selection);
assert.equal(readings.length, 5000);
assert.deepEqual(readings[4999], row);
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
