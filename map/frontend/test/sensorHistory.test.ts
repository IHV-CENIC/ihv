/** Check bounded requests, exact windows, source precision, and sanitized sensor history results. */

import { beforeEach, describe, expect, it } from "vitest";

import { SensorHistoryClient } from "@/sensorHistory";
import type { SensorHistorySelection, SensorIdentity } from "@/sensorHistoryContract";

/** One alias of a summaries response. The client must drop the fields it does not approve. */
type ApiSeries = { sensor: string; buckets: unknown[]; [field: string]: unknown };

/** A summaries response body as the API returns it. */
type ApiSummaries = {
  source: string;
  measurement: string | null;
  start: string | null;
  stop: string | null;
  interval_seconds: number;
  series: ApiSeries[];
};

/** A fake fetch for one case. Calls without a receiver see `this` as undefined. */
type Handler = (this: unknown, url: string, init?: RequestInit) => Promise<Response>;

/** One request that a case's handler saw. */
type Recorded = { url: string; init?: RequestInit };

const selection: SensorHistorySelection = {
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
const requests: Recorded[] = [];
const sensorRequests: string[] = [];

beforeEach(() => {
  requests.length = 0;
  sensorRequests.length = 0;
});

const response = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });

/** Return the URL text of a fetch input. */
const href = (input: RequestInfo | URL): string =>
  input instanceof Request ? input.url : String(input);

/** Answer the sensor list and pass every other request to the case's handler. */
function api(
  handler: Handler,
  sensors: (url: string) => Promise<Response> = async () => response({ sensors: [identity] }),
): typeof fetch {
  return function (this: unknown, input: RequestInfo | URL, init?: RequestInit) {
    const url = href(input);
    if (new URL(url).pathname.endsWith("/sensors")) {
      sensorRequests.push(url);
      return sensors(url);
    }
    return handler.call(this, url, init);
  };
}

function summaries(
  url: string,
  items: ApiSeries[] = [{ sensor, buckets: [bucket] }],
): ApiSummaries {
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

/** Whether a failure keeps the upstream error text out of its message. */
const hidesUpstreamText = (error: unknown): boolean =>
  error instanceof Error && !error.message.includes("private");

describe("SensorHistoryClient", () => {
  it("fetch_uses_its_global_receiver", async () => {
    const client = new SensorHistoryClient(
      api(async function (url) {
        expect(this).toBeUndefined();
        return response(
          new URL(url).pathname.endsWith("/measurements")
            ? { measurements: ["temperature"] }
            : summaries(url),
        );
      }),
    );
    expect(await client.measurements()).toStrictEqual(["temperature"]);
    expect((await client.summaries(selection, 3600)).series).toStrictEqual([series]);
  });

  it("request_precision_and_privacy", async () => {
    const client = new SensorHistoryClient(
      api(async (url, init) => {
        requests.push({ url, init });
        const extra = { dev_eui: "private", coordinates: [1, 2], label: "Spoofed label" };
        return response(
          summaries(url, [{ sensor, ...extra, buckets: [{ ...bucket, ...extra }] }]),
        );
      }),
    );
    const result = await client.summaries(selection, 3600);
    expect(result.series).toStrictEqual([series]);
    expect(result.intervalSeconds).toBe(3600);
    expect(result.series[0].buckets[0].firstTime).toBe("2026-10-26T12:00:00.123456789Z");
    const url = new URL(requests[0].url);
    expect(url.origin).toBe("https://nrp-thingsboard-influxdb.nrp-nautilus.io");
    expect(url.pathname).toBe("/anonymous/v1/summaries");
    expect(Object.fromEntries(url.searchParams)).toStrictEqual({
      measurement: "temperature",
      start: "2026-10-26T00:00:00.000Z",
      stop: "2026-10-27T00:00:00.000Z",
      interval_seconds: "3600",
    });
    expect(requests[0].init?.credentials).toBe("omit");
    expect(requests[0].init?.redirect).toBe("error");
    expect(requests[0].init?.method).toBe("GET");
    expect(requests[0].init?.headers).toStrictEqual({ Accept: "application/json" });
  });

  it("invalid_selections_never_query", async () => {
    const client = new SensorHistoryClient(
      api(async (url) => {
        requests.push({ url });
        return response(summaries(url, []));
      }),
    );
    for (const bad of [
      { ...selection, start: "2026-10-26T00:00:00" },
      { ...selection, start: "2026-02-30T00:00:00Z" },
      { ...selection, start: selection.stop },
      { ...selection, stop: "2026-12-27T00:00:00Z" },
      { ...selection, measurement: "temperature&bucket=private" },
      { ...selection, measurement: undefined } as unknown as SensorHistorySelection,
    ])
      await expect(client.summaries(bad, 3600)).rejects.toThrow();
    // 31 days hold 8,928 intervals of 5 minutes. The API allows at most 10,000 in one window.
    const month = { ...selection, stop: "2026-11-26T00:00:00Z" };
    for (const interval of [0, 59, 86401, 90.5, "3600" as unknown as number, NaN, 60])
      await expect(client.summaries(month, interval)).rejects.toThrow(/interval/);
    expect(requests).toHaveLength(0);
    await client.summaries(month, 300);
    expect(requests).toHaveLength(1);
  });

  it("response_must_match_the_request", async () => {
    for (const change of [
      (p: ApiSummaries) => (p.stop = "2026-10-28T00:00:00Z"),
      (p: ApiSummaries) => (p.source = "primary"),
      (p: ApiSummaries) => (p.measurement = "co2"),
      (p: ApiSummaries) => (p.interval_seconds = 1800),
      (p: ApiSummaries) => (p.series = {} as unknown as ApiSeries[]),
      (p: ApiSummaries) => (p.series = [p.series[0], p.series[0]]),
      (p: ApiSummaries) => (p.series = [{ sensor, buckets: [] }]),
      (p: ApiSummaries) => (p.series[0].sensor = "raw-device-name"),
    ]) {
      const client = new SensorHistoryClient(
        api(async (url) => {
          const p = summaries(url);
          change(p);
          return response(p);
        }),
      );
      await expect(client.summaries(selection, 3600)).rejects.toThrow();
    }
  });

  it("summary_contract", async () => {
    const later = {
      ...bucket,
      start: "2026-10-26T13:00:00Z",
      first_time: "2026-10-26T13:00:00Z",
      last_time: "2026-10-26T13:00:00Z",
    };
    const invalid: unknown[][] = [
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
    ];
    for (const buckets of invalid) {
      const client = new SensorHistoryClient(
        api(async (url) => response(summaries(url, [{ sensor, buckets }]))),
      );
      await expect(client.summaries(selection, 3600)).rejects.toThrow(/invalid summary/);
    }
  });

  it("the_final_interval_ends_at_the_window_stop", async () => {
    const short = { ...selection, stop: "2026-10-26T00:35:00Z" };
    const final = (last_time: string) => ({
      ...bucket,
      start: "2026-10-26T00:30:00Z",
      first_time: "2026-10-26T00:30:00Z",
      last_time,
    });
    const at = (time: string) =>
      new SensorHistoryClient(
        api(async (url) => response(summaries(url, [{ sensor, buckets: [final(time)] }]))),
      );
    await expect(at("2026-10-26T00:35:00Z").summaries(short, 900)).rejects.toThrow(
      /invalid summary/,
    );
    const kept = await at("2026-10-26T00:34:59.999999999Z").summaries(short, 900);
    expect(kept.series[0].buckets[0].lastTime).toBe("2026-10-26T00:34:59.999999999Z");
  });

  it("success_cache_is_bounded_and_isolated", async () => {
    let now = 100000;
    const client = new SensorHistoryClient(good, () => now);
    const a = await client.summaries(selection, 3600);
    a.series[0].buckets[0].mean = 999;
    a.selection.measurement = "bad";
    const b = await client.summaries(
      { ...selection, start: "2026-10-26T00:00:00+00:00" },
      3600,
    );
    expect(requests).toHaveLength(1);
    expect(b.series[0].buckets[0].mean).toBe(-3.25);
    expect(b.selection.measurement).toBe("temperature");
    now += 60000;
    await client.summaries(selection, 3600);
    expect(requests).toHaveLength(2);
  });

  it("a_finer_cached_interval_answers_a_coarser_request", async () => {
    const client = new SensorHistoryClient(
      api(async (url) => {
        requests.push({ url });
        return response(summaries(url, []));
      }),
    );
    await client.summaries(selection, 900);
    // The caller merges the cached 15-minute intervals into days.
    expect((await client.summaries(selection, 86400)).intervalSeconds).toBe(900);
    expect(requests).toHaveLength(1);
    // 900 seconds do not divide 600, so a finer request reads again.
    expect((await client.summaries(selection, 600)).intervalSeconds).toBe(600);
    expect(requests).toHaveLength(2);
    // Both copies divide 1,800 seconds. The coarser one needs less merging.
    expect((await client.summaries(selection, 1800)).intervalSeconds).toBe(900);
    await client.summaries({ ...selection, stop: "2026-10-26T23:00:00Z" }, 86400);
    expect(requests).toHaveLength(3);
  });

  it("cache_eviction", async () => {
    const client = new SensorHistoryClient(
      api(async (url) => {
        requests.push({ url });
        return response(summaries(url, []));
      }),
    );
    await client.summaries(selection, 3600);
    for (let i = 1; i <= 8; i++)
      await client.summaries({ ...selection, measurement: "value_" + i }, 3600);
    await client.summaries(selection, 3600);
    expect(requests).toHaveLength(10);
  });

  it("failures_do_not_cache_or_echo_upstream", async () => {
    let attempt = 0;
    const client = new SensorHistoryClient(
      api(async (url) => {
        attempt++;
        if (attempt === 1) return response({ error: "private token" }, 502);
        return response(summaries(url));
      }),
    );
    await expect(client.summaries(selection, 3600)).rejects.toSatisfy(hidesUpstreamText);
    await client.summaries(selection, 3600);
    expect(attempt).toBe(2);
    const throttled = new SensorHistoryClient(
      api(async () => response({ error: "private token" }, 429)),
    );
    await expect(throttled.summaries(selection, 3600)).rejects.toThrow(/busy/);
    const broken = new SensorHistoryClient(
      api(async () => {
        throw new Error("private token");
      }),
    );
    await expect(broken.summaries(selection, 3600)).rejects.toSatisfy(hidesUpstreamText);
  });

  it("cancelled_selection_never_caches", async () => {
    const controller = new AbortController();
    const client = new SensorHistoryClient(
      api(async (url) => {
        requests.push({ url });
        controller.abort();
        return response(summaries(url));
      }),
    );
    await expect(client.summaries(selection, 3600, controller.signal)).rejects.toHaveProperty(
      "name",
      "AbortError",
    );
    await expect(client.summaries(selection, 3600, controller.signal)).rejects.toHaveProperty(
      "name",
      "AbortError",
    );
    expect(requests).toHaveLength(1);
  });

  it("oversized_and_invalid_response", async () => {
    const large = new SensorHistoryClient(
      api(async () => new Response("x".repeat(8 * 1024 * 1024 + 1))),
    );
    await expect(large.summaries(selection, 3600)).rejects.toThrow(
      /too large.*longer interval/i,
    );
    const invalid = new SensorHistoryClient(api(async () => new Response("not json")));
    await expect(invalid.summaries(selection, 3600)).rejects.toThrow(/could not be read/);
  });

  it("sensor_list_labels_series_by_alias", async () => {
    const other = "sensor-ffffffffffffffffffffffff";
    const client = new SensorHistoryClient(
      api(async (url) => {
        requests.push({ url });
        return response(
          summaries(url, [
            { sensor, buckets: [bucket] },
            { sensor: other, buckets: [bucket] },
          ]),
        );
      }),
    );
    const first = await client.summaries(selection, 3600);
    expect(first.series).toStrictEqual([
      series,
      { sensor: other, device_name: null, block: null, label: null, buckets: [summary] },
    ]);
    await client.summaries({ ...selection, start: "2026-10-26T06:00:00Z" }, 3600);
    expect(sensorRequests).toHaveLength(1);
    expect(requests).toHaveLength(2);
  });

  it("sensor_list_failure_is_not_cached", async () => {
    let attempt = 0;
    const failing = new SensorHistoryClient(
      api(
        async (url) => response(summaries(url)),
        async () =>
          ++attempt === 1
            ? response({ error: "private token" }, 502)
            : response({ sensors: [identity] }),
      ),
    );
    await expect(failing.summaries(selection, 3600)).rejects.toSatisfy(hidesUpstreamText);
    expect((await failing.summaries(selection, 3600)).series).toStrictEqual([series]);
    expect(attempt).toBe(2);
  });

  it("invalid_sensor_list_rejects", async () => {
    const bodies: unknown[] = [
      { sensors: [identity, identity] },
      { sensors: [{ ...identity, sensor: "raw-device-name" }] },
      { sensors: "all" },
      {
        sensors: Array.from({ length: 1001 }, (_, i) => ({
          sensor: "sensor-" + i.toString(16).padStart(24, "0"),
        })),
      },
      [],
    ];
    for (const body of bodies) {
      const client = new SensorHistoryClient(
        api(
          async (url) => response(summaries(url)),
          async () => response(body),
        ),
      );
      await expect(client.summaries(selection, 3600)).rejects.toThrow();
    }
  });

  it("invalid_inventory_text_becomes_null", async () => {
    const examples: [Record<string, unknown>, Partial<SensorIdentity>][] = [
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
    ];
    for (const [extra, expected] of examples) {
      const client = new SensorHistoryClient(
        api(
          async (url) => response(summaries(url)),
          async () => response({ sensors: [{ ...identity, ...extra }] }),
        ),
      );
      const result = await client.summaries(selection, 3600);
      expect(result.series).toStrictEqual([{ ...series, ...expected }]);
    }
  });

  it("a_full_chart_fits_the_size_bound", async () => {
    // The chart shows at most 20,000 intervals. Use long numbers and the API's separators.
    const week = { ...selection, stop: "2026-11-02T00:00:00Z" };
    const long = -1.2345678901234567e-300;
    const client = new SensorHistoryClient(
      api(async (url) => {
        const items = Array.from({ length: 10 }, (_, s) => ({
          sensor: "sensor-" + s.toString(16).padStart(24, "0"),
          buckets: Array.from({ length: 2000 }, (_, i) => {
            const start = new Date(Date.parse(week.start) + i * 300_000).toISOString();
            const time = start.replace(".000Z", ".123456789+00:00");
            return {
              start: start.replace(".000Z", "+00:00"),
              count: 1234567,
              mean: long,
              min: long,
              max: long,
              first_time: time,
              last_time: time,
              last_value: long,
            };
          }),
        }));
        const body = JSON.stringify(summaries(url, items))
          .replaceAll(",", ", ")
          .replaceAll('":', '": ');
        expect(body.length).toBeGreaterThan(5 * 1024 * 1024);
        return new Response(body);
      }),
    );
    const result = await client.summaries(week, 300);
    expect(result.series).toHaveLength(10);
    expect(result.series[9].buckets).toHaveLength(2000);
  });

  it("measurement_discovery", async () => {
    const client = new SensorHistoryClient(async () =>
      response({ measurements: ["temperature", "soil_water_1"] }),
    );
    expect(await client.measurements()).toStrictEqual(["temperature", "soil_water_1"]);
    for (const values of [["temperature", "temperature"], ["dev_eui=private"], [12]]) {
      const bad = new SensorHistoryClient(async () => response({ measurements: values }));
      await expect(bad.measurements()).rejects.toThrow();
    }
  });
});
