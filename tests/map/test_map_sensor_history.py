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
const row = {
  time: "2026-10-26T12:00:00.123456789Z",
  sensor: "sensor-0123456789abcdef01234567",
  measurement: "temperature",
  value: -3.25,
  device_name: "SDI-12-LS-US915-3",
  block: "I",
  label: "Weather Station - I",
};
const requests = [];
const response = (body, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
function page(url, readings = [row], next = null) {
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
const good = async (url, init) => {
  requests.push({ url, init });
  return response(page(url));
};
CASE_BODY
"""

CASES = {
    "fetch_uses_its_global_receiver": r"""
const client = new SensorHistoryClient(async function (url) {
  assert.equal(this, undefined);
  return response(new URL(url).pathname.endsWith("/measurements")
    ? { measurements: ["temperature"] }
    : page(url));
});
assert.deepEqual(await client.measurements(), ["temperature"]);
assert.deepEqual((await client.read(selection)).readings, [row]);
""",
    "source_precision_and_privacy": r"""
const client = new SensorHistoryClient(async (url, init) => {
  requests.push({ url, init });
  return response(page(url, [{ ...row, dev_eui: "private", coordinates: [1, 2] }]));
});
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
const client = new SensorHistoryClient(async (url) => {
  requests.push(url);
  return response(
    page(url, requests.length === 1 ? [] : [row], requests.length === 1 ? 5000 : null),
  );
});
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
const client = new SensorHistoryClient(async (url) => {
  requests.push(url);
  return response(page(url, [], requests.length * 5000));
});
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
  const client = new SensorHistoryClient(async (url) => {
    const p = page(url);
    change(p);
    return response(p);
  });
  await assert.rejects(client.read(selection));
}
""",
    "reading_contract": r"""
for (const bad of [
  { ...row, sensor: "raw-device-name" },
  { ...row, measurement: "co2" },
  { ...row, time: selection.stop },
  { ...row, time: "2026-10-25T00:00:00Z" },
  { ...row, time: "invalid" },
  { ...row, value: "3.25" },
  { ...row, value: null },
]) {
  const client = new SensorHistoryClient(async (url) => response(page(url, [bad])));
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
const client = new SensorHistoryClient(async (url) => {
  requests.push(url);
  return response(page(url, []));
});
await client.read(selection);
for (let i = 1; i <= 8; i++)
  await client.read({ ...selection, measurement: "value_" + i });
await client.read(selection);
assert.equal(requests.length, 10);
""",
    "failures_do_not_cache_or_echo_upstream": r"""
let attempt = 0;
const client = new SensorHistoryClient(async (url) => {
  attempt++;
  if (attempt === 1) return response({ error: "private token" }, 502);
  return response(page(url));
});
await assert.rejects(client.read(selection), (e) => !e.message.includes("private"));
await client.read(selection);
assert.equal(attempt, 2);
const throttled = new SensorHistoryClient(async () =>
  response({ error: "private token" }, 429),
);
await assert.rejects(throttled.read(selection), /busy/);
const broken = new SensorHistoryClient(async () => {
  throw new Error("private token");
});
await assert.rejects(broken.read(selection), (e) => !e.message.includes("private"));
""",
    "cancelled_selection_never_caches": r"""
const controller = new AbortController();
const client = new SensorHistoryClient(async (url, init) => {
  requests.push(url);
  controller.abort();
  return response(page(url));
});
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
for (const value of ["x".repeat(4 * 1024 * 1024 + 1), "not json"]) {
  const client = new SensorHistoryClient(async () => new Response(value));
  await assert.rejects(client.read(selection));
}
""",
    "requests_inventory_metadata_on_every_page": r"""
const client = new SensorHistoryClient(async (url) => {
  requests.push(url);
  return response(page(url, [row], requests.length === 1 ? 5000 : null));
});
await client.read(selection);
assert.equal(requests.length, 2);
for (const url of requests)
  assert.equal(new URL(url).searchParams.get("include_metadata"), "true");
""",
    "absent_inventory_metadata_is_null": r"""
const { device_name, block, label, ...bare } = row;
const client = new SensorHistoryClient(async (url) => response(page(url, [bare])));
assert.deepEqual((await client.read(selection)).readings, [
  { ...bare, device_name: null, block: null, label: null },
]);
""",
    "invalid_inventory_metadata_becomes_null": r"""
for (const [extra, expected] of [
  [{ device_name: 12 }, { device_name: null }],
  [{ block: "x".repeat(121) }, { block: null }],
  [{ block: "x".repeat(120) }, { block: "x".repeat(120) }],
  [{ label: "Weather\nStation" }, { label: null }],
  [{ label: "Station \u202e1" }, { label: null }],
  [{ device_name: "" }, { device_name: null }],
  [{ device_name: "   " }, { device_name: null }],
]) {
  const reading = { ...row, ...extra };
  const client = new SensorHistoryClient(async (url) => response(page(url, [reading])));
  assert.deepEqual((await client.read(selection)).readings, [{ ...row, ...expected }]);
}
""",
    "full_metadata_page_fits_the_size_bound": r"""
const wide = {
  ...row, dev_eui: "a8404166ab5c5efb", description: "LoRaWAN SDI-12 node ".repeat(15),
  latitude: 38.4553, longitude: -122.8992, altitude_asl_m: 62.3,
};
const client = new SensorHistoryClient(async (url) => {
  const body = JSON.stringify(page(url, Array(5000).fill(wide)));
  assert.ok(body.length > 2 * 1024 * 1024);
  return new Response(body);
});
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
