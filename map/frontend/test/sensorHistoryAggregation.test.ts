/** Check bounded sensor summaries through the function that chart consumers use. */

import { describe, expect, it } from "vitest";

import { SensorHistoryClient } from "@/sensorHistory";
import { aggregateSensorHistory, mergesInto } from "@/sensorHistoryAggregation";
import type {
  SensorHistory,
  SensorHistorySelection,
  SensorIdentity,
  SensorSeries,
  SensorSummaryBucket,
} from "@/sensorHistoryContract";

const sensor = "sensor-0123456789abcdef01234567";
const other = "sensor-1123456789abcdef01234567";
const selection: SensorHistorySelection = {
  measurement: "temperature",
  start: "2026-10-26T00:00:00Z",
  stop: "2026-10-26T00:35:00Z",
};
// One loaded interval with one reading at the given source time.
const one = (start: string, value: number, time = start): SensorSummaryBucket => ({
  start,
  count: 1,
  mean: value,
  min: value,
  max: value,
  firstTime: time,
  lastTime: time,
  lastValue: value,
});
const series = (
  buckets: SensorSummaryBucket[],
  alias = sensor,
  identity: Partial<SensorIdentity> = {},
): SensorSeries => ({
  sensor: alias,
  device_name: null,
  block: null,
  label: null,
  ...identity,
  buckets,
});
// Five-minute summaries, as the client loads them.
const history = (
  items: SensorSeries[],
  extra: Partial<SensorHistory> = {},
): SensorHistory => ({
  selection,
  intervalSeconds: 300,
  series: items,
  fetchedAt: "2026-10-28T19:00:00.123456789Z",
  ...extra,
});
const minute = 60_000;

/** Return the URL of a fetch input. */
const urlOf = (input: RequestInfo | URL): URL =>
  new URL(input instanceof Request ? input.url : input);

describe("aggregateSensorHistory", () => {
  it("reader_output_aggregates_without_another_request", async () => {
    let calls = 0;
    const client = new SensorHistoryClient(async (url) => {
      if (urlOf(url).pathname.endsWith("/sensors"))
        return new Response(JSON.stringify({ sensors: [] }));
      calls++;
      const query = urlOf(url).searchParams;
      const time = "2026-10-26T00:01:00.123456789Z";
      return new Response(
        JSON.stringify({
          source: "influxdb-standby",
          measurement: query.get("measurement"),
          start: query.get("start"),
          stop: query.get("stop"),
          interval_seconds: Number(query.get("interval_seconds")),
          series: [
            {
              sensor,
              dev_eui: "private",
              buckets: [
                {
                  start: query.get("start"),
                  count: 1,
                  mean: 6,
                  min: 6,
                  max: 6,
                  first_time: time,
                  last_time: time,
                  last_value: 6,
                },
              ],
            },
          ],
        }),
      );
    });
    const input = await client.summaries(selection, 300);
    const result = aggregateSensorHistory(input, 15 * minute);
    expect(result.series[0].points[0].mean).toBe(6);
    expect(result.series[0].points[0].lastTime).toBe("2026-10-26T00:01:00.123456789Z");
    expect(calls).toBe(1);
    expect(JSON.stringify(result).includes("private")).toBe(false);
  });

  it("loaded_intervals_merge_into_coarser_buckets", () => {
    const result = aggregateSensorHistory(
      history([
        series(
          [
            one("2026-10-26T00:00:00Z", -5),
            one("2026-10-26T00:25:00Z", 5, "2026-10-26T00:29:00Z"),
          ],
          other,
        ),
        series([
          {
            start: "2026-10-26T00:00:00Z",
            count: 2,
            mean: 2,
            min: 1,
            max: 3,
            firstTime: "2026-10-26T00:00:00Z",
            lastTime: "2026-10-26T00:04:00Z",
            lastValue: 3,
          },
          {
            start: "2026-10-26T00:10:00+00:00",
            count: 6,
            mean: 6,
            min: 0,
            max: 8,
            firstTime: "2026-10-26T00:10:00Z",
            lastTime: "2026-10-26T00:14:59.999999999Z",
            lastValue: 8,
          },
          one("2026-10-26T00:15:00Z", 0),
          one("2026-10-26T00:30:00Z", 4, "2026-10-26T00:34:59.999999999Z"),
        ]),
      ]),
      15 * minute,
    );
    expect(result.series.map((s) => s.sensor)).toStrictEqual([sensor, other]);
    const points = result.series[0].points;
    // The mean weights each loaded interval by its count: (2 × 2 + 6 × 6) / 8 = 5.
    expect(
      points.map(({ count, mean, min, max }) => ({ count, mean, min, max })),
    ).toStrictEqual([
      { count: 8, mean: 5, min: 0, max: 8 },
      { count: 1, mean: 0, min: 0, max: 0 },
      { count: 1, mean: 4, min: 4, max: 4 },
    ]);
    expect(points[0].firstTime).toBe("2026-10-26T00:00:00Z");
    expect(points[0].lastTime).toBe("2026-10-26T00:14:59.999999999Z");
    expect(points[0].start).toBe("2026-10-26T00:00:00.000Z");
    expect(points[0].stop).toBe("2026-10-26T00:15:00.000Z");
    expect(points[2].stop).toBe("2026-10-26T00:35:00.000Z");
    expect(result.series[1].points.map((p) => p.mean)).toStrictEqual([-5, 5, null]);
  });

  it("the_loaded_interval_needs_no_merge", () => {
    const result = aggregateSensorHistory(
      history([series([one("2026-10-26T00:05:00Z", 2), one("2026-10-26T00:30:00Z", 3)])]),
      5 * minute,
    );
    expect(result.series[0].points.map((p) => p.mean)).toStrictEqual([
      null,
      2,
      null,
      null,
      null,
      null,
      3,
    ]);
  });

  it("missing_buckets_are_explicit_gaps", () => {
    const result = aggregateSensorHistory(
      history([
        series([
          one("2026-10-26T00:00:00Z", 2, "2026-10-26T00:01:00Z"),
          one("2026-10-26T00:30:00Z", 4),
        ]),
      ]),
      15 * minute,
    );
    expect(result.series[0].points[1]).toStrictEqual({
      start: "2026-10-26T00:15:00.000Z",
      stop: "2026-10-26T00:30:00.000Z",
      count: 0,
      mean: null,
      min: null,
      max: null,
      firstTime: null,
      lastTime: null,
    });
  });

  it("source_timestamps_keep_their_text", () => {
    const first = "2026-10-26T01:00:00.123456781+01:00";
    const last = "2026-10-26T00:10:00.123456789Z";
    const input = history([
      series([
        { ...one("2026-10-26T00:00:00Z", 10), firstTime: first },
        { ...one("2026-10-26T00:10:00Z", 20), lastTime: last },
      ]),
    ]);
    const result = aggregateSensorHistory(input, 15 * minute);
    expect(result.series[0].points[0].firstTime).toBe(first);
    expect(result.series[0].points[0].lastTime).toBe(last);
    expect(input.series[0].buckets[0].firstTime).toBe(first);
  });

  it("fetch_metadata_remains_visible", () => {
    const input = history([]);
    const result = aggregateSensorHistory(input, 15 * minute);
    expect(result.fetchedAt).toBe(input.fetchedAt);
    expect(result.intervalMilliseconds).toBe(15 * minute);
    expect(result.selection.start).toBe("2026-10-26T00:00:00.000Z");
    expect(result.series).toStrictEqual([]);
  });

  it("input_and_output_are_independent", () => {
    const input = history([series([one("2026-10-26T00:00:00Z", 2)])]);
    const before = structuredClone(input);
    Object.freeze(input.selection);
    Object.freeze(input.series[0].buckets[0]);
    Object.freeze(input.series[0].buckets);
    Object.freeze(input.series[0]);
    Object.freeze(input.series);
    Object.freeze(input);
    const result = aggregateSensorHistory(input, 15 * minute);
    result.selection.measurement = "changed";
    result.series[0].points[0].mean = 999;
    expect(input).toStrictEqual(before);
    expect(aggregateSensorHistory(input, 15 * minute).series[0].points[0].mean).toBe(2);
  });

  it("intervals_must_merge_exactly", () => {
    const input = history([series([one("2026-10-26T00:00:00Z", 2)])]);
    const text = "900000" as unknown as number;
    for (const interval of [0, -1, NaN, Infinity, 1.5, text, 2 ** 53, minute, 7 * minute])
      expect(() => aggregateSensorHistory(input, interval)).toThrow(/interval/);
    expect(mergesInto(input, 15 * minute)).toBe(true);
    expect(mergesInto(input, 5 * minute)).toBe(true);
    expect(mergesInto(input, 24 * 60 * minute)).toBe(true);
    for (const interval of [minute, 7 * minute, 1.5, text, 0, NaN])
      expect(mergesInto(input, interval)).toBe(false);
  });

  it("output_bounds", () => {
    const day = 24 * 60 * minute;
    const many = history(
      Array.from({ length: 8 }, (_, i) =>
        series([one("2026-10-26T00:00:00Z", i)], "sensor-" + i.toString(16).padStart(24, "0")),
      ),
      { selection: { ...selection, stop: "2026-11-26T00:00:00Z" } },
    );
    expect(() => aggregateSensorHistory(many, 15 * minute)).toThrow(/longer interval/);
    expect(aggregateSensorHistory(many, day).series).toHaveLength(8);
  });

  it("exact_output_limit", () => {
    // 20,000 minutes after the start.
    const input = history([series([one(selection.start, 2)])], {
      intervalSeconds: 60,
      selection: { ...selection, stop: "2026-11-08T21:20:00Z" },
    });
    expect(aggregateSensorHistory(input, minute).series[0].points).toHaveLength(20000);
    expect(() =>
      aggregateSensorHistory(
        { ...input, selection: { ...input.selection, stop: "2026-11-08T21:20:00.001Z" } },
        minute,
      ),
    ).toThrow(/longer interval/);
  });

  it("finite_extreme_values_have_finite_mean", () => {
    const extreme = (start: string, value: number, count: number) => ({
      ...one(start, value),
      count,
    });
    const merged = (a: number, b: number) =>
      aggregateSensorHistory(
        history([
          series([
            extreme("2026-10-26T00:00:00Z", a, 2),
            extreme("2026-10-26T00:05:00Z", b, 1),
          ]),
        ]),
        15 * minute,
      ).series[0].points[0];
    const point = merged(Number.MAX_VALUE, -Number.MAX_VALUE);
    expect(Number.isFinite(point.mean)).toBe(true);
    expect(Math.abs((point.mean ?? NaN) / (Number.MAX_VALUE / 3) - 1)).toBeLessThan(1e-14);
    expect(point.count).toBe(3);
    expect(merged(Number.MAX_VALUE, Number.MAX_VALUE).mean).toBe(Number.MAX_VALUE);
    expect(merged(-Number.MAX_VALUE, -Number.MAX_VALUE).mean).toBe(-Number.MAX_VALUE);
  });

  it("inventory_identity_follows_each_alias", () => {
    const device = {
      device_name: "SDI-12-LS-US915-1",
      block: "P",
      label: "Soil Matric Sensor - P",
    };
    const result = aggregateSensorHistory(
      history([
        series([one("2026-10-26T00:00:00Z", 1)], sensor, device),
        series([one("2026-10-26T00:00:00Z", 3)], other),
      ]),
      15 * minute,
    );
    expect(result.series.map(({ sensor, device }) => [sensor, device])).toStrictEqual([
      [sensor, { name: "SDI-12-LS-US915-1", block: "P", label: "Soil Matric Sensor - P" }],
      [other, null],
    ]);
  });

  it("invalid_histories_do_not_enter_a_summary", () => {
    for (const buckets of [
      [one(selection.stop, 1)],
      [one("2026-10-25T23:55:00Z", 1)],
      [one("2026-10-26T00:01:00Z", 1)],
      [one("2026-10-26T00:05:00Z", 1), one("2026-10-26T00:00:00Z", 2)],
      [one("2026-10-26T00:05:00Z", 1), one("2026-10-26T00:05:00Z", 2)],
    ])
      expect(() => aggregateSensorHistory(history([series(buckets)]), 15 * minute)).toThrow(
        /invalid/,
      );
    const twice = series([one("2026-10-26T00:00:00Z", 1)]);
    expect(() => aggregateSensorHistory(history([twice, twice]), 15 * minute)).toThrow(
      /invalid/,
    );
    const extras: Partial<SensorHistory>[] = [
      { intervalSeconds: 0 },
      { intervalSeconds: 1.5 },
      { fetchedAt: "invalid" },
      { series: {} as unknown as SensorSeries[] },
    ];
    for (const extra of extras)
      expect(() => aggregateSensorHistory(history([], extra), 15 * minute)).toThrow();
  });
});
