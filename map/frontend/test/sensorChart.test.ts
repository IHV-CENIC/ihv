/**
 * Check public chart units, gaps, selection, and source summaries through the chart projection.
 *
 * Each case uses literal examples at the same projection interface as the rendered chart.
 */

import { describe, expect, it } from "vitest";

import { mapClickSensorFocus, sensorHistoryFocus } from "@/mapSensorPresentation";
import {
  EARLIER_WINDOW_DAYS,
  MAX_COMPARED_SENSORS,
  focusedSensors,
  sensorChartMeasurements,
  sensorChartModel,
  sensorChartProjection,
  type SensorChartStatistic,
} from "@/sensorChart";
import { aggregateSensorHistory } from "@/sensorHistoryAggregation";
import type {
  SensorHistory,
  SensorHistorySelection,
  SensorIdentity,
  SensorSeries,
  SensorSummaryBucket,
} from "@/sensorHistoryContract";
import type { MapFeature, Sensor } from "@/types";

const a = "sensor-0123456789abcdef01234567";
const b = "sensor-1123456789abcdef01234567";
const selection: SensorHistorySelection = {
  measurement: "matric_potential_kpa",
  start: "2026-10-28T00:00:00Z",
  stop: "2026-10-28T01:00:00Z",
};
const DAY = 24 * 60 * 60_000;

/** One loaded minute with one reading at the given source time. */
function one(start: string, value: number, time = start): SensorSummaryBucket {
  return {
    start,
    count: 1,
    mean: value,
    min: value,
    max: value,
    firstTime: time,
    lastTime: time,
    lastValue: value,
  };
}

/** The loaded minutes of one alias, with inventory fields only when given. */
function series(
  sensor: string,
  buckets: SensorSummaryBucket[],
  identity: Partial<SensorIdentity> = {},
): SensorSeries {
  return { sensor, device_name: null, block: null, label: null, ...identity, buckets };
}

const input: SensorHistory = {
  selection,
  intervalSeconds: 60,
  fetchedAt: "2026-10-28T01:05:00Z",
  series: [
    series(a, [
      one("2026-10-28T00:01:00Z", -30, "2026-10-28T00:01:00.123456789Z"),
      one("2026-10-28T00:46:00Z", -10, "2026-10-28T00:46:00.123456789Z"),
    ]),
    series(b, [one("2026-10-28T00:16:00Z", -20)]),
  ],
};
const history = aggregateSensorHistory(input, 15 * 60_000);

/** One window the given number of days before the loaded window. */
function earlier(
  days: number,
  items: SensorSeries[] = [],
  extra: Partial<SensorHistorySelection> = {},
) {
  const shift = (time: string) => new Date(Date.parse(time) - days * DAY).toISOString();
  return aggregateSensorHistory(
    {
      ...input,
      series: items,
      selection: {
        ...selection,
        start: shift(selection.start),
        stop: shift(selection.stop),
        ...extra,
      },
    },
    15 * 60_000,
  );
}

type ChartLine = ReturnType<typeof sensorChartModel>["series"][number];

/** Return the value of one [time, value] point of a chart line. */
function pointValue(line: ChartLine, index: number) {
  const point = line.data?.[index];
  if (!Array.isArray(point)) throw new Error(`Point ${index} is not a [time, value] pair.`);
  return point[1];
}

describe("sensorChartProjection contract", () => {
  it("verified_units_and_unknown_measurements", () => {
    const available = sensorChartMeasurements([
      "temperature",
      "matric_potential_kpa",
      "purpleair_temperature_f",
      "atmos_air_temperature_c",
    ]);
    expect(new Set(available.map((m) => m.id))).toStrictEqual(
      new Set(["matric_potential_kpa", "purpleair_temperature_f", "atmos_air_temperature_c"]),
    );
    expect(available.find((m) => m.id === "purpleair_temperature_f")?.unit).toBe("°F");
    expect(available.find((m) => m.id === "atmos_air_temperature_c")?.unit).toBe("°C");
    expect(() =>
      sensorChartModel(
        { ...history, selection: { ...selection, measurement: "temperature" } },
        [a],
        "mean",
      ),
    ).toThrow(/unit/i);
  });

  it("missing_intervals_remain_disconnected", () => {
    const model = sensorChartModel(history, [a], "mean");
    expect(model.measurement.unit).toBe("kPa");
    expect(model.series[0].connectNulls).toBe(false);
    expect(model.series[0].showSymbol).toBe(true);
    expect(model.series[0].data).toStrictEqual([
      [Date.parse("2026-10-28T00:00:00Z"), -30],
      [Date.parse("2026-10-28T00:15:00Z"), null],
      [Date.parse("2026-10-28T00:30:00Z"), null],
      [Date.parse("2026-10-28T00:45:00Z"), -10],
    ]);
    expect(model.rows[0].lastTime).toBe("2026-10-28T00:46:00.123456789Z");
    expect(model.rows[0].count).toBe(2);
    expect(model.rows[0].min).toBe(-30);
    expect(model.rows[0].max).toBe(-10);
    expect(model.rows[0].missingFinalInterval).toBe(false);
    expect(sensorChartModel(history, [b], "mean").rows[0].missingFinalInterval).toBe(true);
  });

  it("colors_and_identity_survive_filtering", () => {
    const both = sensorChartModel(history, [a, b], "max");
    const only = sensorChartModel(history, [b], "min");
    expect(only.series[0].id).toBe(b);
    expect(only.series[0].name).toBe(b);
    expect(only.series[0].itemStyle?.color).toBe(
      both.series.find((s) => s.id === b)?.itemStyle?.color,
    );
    expect(only.rows[0].color).toBe(only.series[0].itemStyle?.color);
    expect(sensorChartModel(history, [], "mean").series).toStrictEqual([]);
  });

  it("statistics_change_without_mutating_history", () => {
    const before = JSON.stringify(history);
    const changed = structuredClone(history);
    changed.series[0].points[0] = {
      ...changed.series[0].points[0],
      count: 2,
      mean: -25,
      min: -30,
      max: -20,
    };
    expect(pointValue(sensorChartModel(changed, [a], "mean").series[0], 0)).toBe(-25);
    expect(pointValue(sensorChartModel(changed, [a], "min").series[0], 0)).toBe(-30);
    expect(pointValue(sensorChartModel(changed, [a], "max").series[0], 0)).toBe(-20);
    expect(JSON.stringify(history)).toBe(before);
    // Deliberately invalid: sum is not a chart statistic.
    expect(() =>
      sensorChartModel(history, [a], "sum" as unknown as SensorChartStatistic),
    ).toThrow(/statistic/i);
  });

  it("fetch_time_and_empty_series_stay_explicit", () => {
    const model = sensorChartModel(history, [a], "mean");
    expect(model.fetchedAt).toBe("2026-10-28T01:05:00Z");
    const empty = aggregateSensorHistory({ ...input, series: [] }, 15 * 60_000);
    expect(sensorChartModel(empty, [], "mean").rows).toStrictEqual([]);
    expect(() =>
      sensorChartModel(history, ["sensor-000000000000000000000000"], "mean"),
    ).toThrow(/sensor/i);
    expect(() => sensorChartModel(history, [a, a], "mean")).toThrow(/sensor/i);
  });

  it("inventory_labels_name_series_and_rows", () => {
    const device = {
      device_name: "SDI-12-LS-US915-1",
      block: "P",
      label: "Soil Matric Sensor - P",
    };
    const named = aggregateSensorHistory(
      {
        ...input,
        series: input.series.map((s) => (s.sensor === a ? { ...s, ...device } : s)),
      },
      15 * 60_000,
    );
    const model = sensorChartModel(named, [a, b], "mean");
    expect(model.series.find((s) => s.id === a)?.name).toBe("Soil Matric Sensor - P · " + a);
    expect(model.series.find((s) => s.id === b)?.name).toBe(b);
    const expected = {
      name: "SDI-12-LS-US915-1",
      block: "P",
      label: "Soil Matric Sensor - P",
    };
    expect(model.rows.find((r) => r.sensor === a)?.device).toStrictEqual(expected);
    expect(model.rows.find((r) => r.sensor === b)?.device).toBe(null);
    expect(model.availableSensors.find((s) => s.sensor === a)?.device).toStrictEqual(expected);
  });

  it("focus_selects_only_matching_map_devices", () => {
    const sensors = Array.from(
      { length: 10 },
      (_, i) => "sensor-" + i.toString(16).padStart(24, "0"),
    );
    const loaded = sensors.map((sensor, i) =>
      series(sensor, [], { device_name: i ? "SE0X-LS-" + (i % 3) : null }),
    );
    expect(focusedSensors(loaded, null)).toStrictEqual(sensors);
    expect(focusedSensors(loaded, ["SE0X-LS-0"])).toStrictEqual([
      sensors[3],
      sensors[6],
      sensors[9],
    ]);
    expect(focusedSensors(loaded, ["SE0X-LS-0", "SE0X-LS-1", "SE0X-LS-2"])).toStrictEqual(
      sensors.slice(1),
    );
    expect(focusedSensors(loaded, ["EM300-DI"])).toStrictEqual([]);
    expect(focusedSensors([...loaded].reverse(), ["SE0X-LS-2"])).toStrictEqual([
      sensors[2],
      sensors[5],
      sensors[8],
    ]);
    expect(MAX_COMPARED_SENSORS).toBe(8);
    const feature = (influx_device_id: string): Sensor => ({
      enabled: true,
      feature: { type: "Feature", geometry: null, properties: { influx_device_id } },
    });
    const group = [feature(" B "), feature("A"), feature("A"), feature("")];
    expect(sensorHistoryFocus("P sensors", group)).toStrictEqual({
      title: "P sensors",
      devices: ["A", "B"],
    });
  });

  it("comparison_has_an_explicit_series_bound", () => {
    const sensors = Array.from(
      { length: 9 },
      (_, i) => "sensor-" + i.toString(16).padStart(24, "0"),
    );
    const many = aggregateSensorHistory(
      {
        ...input,
        series: sensors.map((sensor) => series(sensor, [one("2026-10-28T00:01:00Z", -30)])),
      },
      15 * 60_000,
    );
    expect(sensorChartModel(many, sensors.slice(0, 8), "mean").series.length).toBe(8);
    expect(() => sensorChartModel(many, sensors, "mean")).toThrow(/eight/i);
  });

  it("earlier_window_overlays_as_dashed_shifted_series", () => {
    const week = earlier(7, [series(a, [one("2026-10-21T00:02:00Z", -40)])]);
    const model = sensorChartModel(history, [a, b], "mean", { history: week, offsetDays: 7 });
    expect(model.series.map((s) => s.id)).toStrictEqual([a, b, a + ":earlier"]);
    const current = model.series[0];
    const dashed = model.series[2];
    expect(dashed.lineStyle?.type).toBe("dashed");
    expect(dashed.lineStyle?.color).toBe(current.lineStyle?.color);
    expect(dashed.name).toBe(current.name + " · 7 days earlier");
    expect(dashed.connectNulls).toBe(false);
    expect(dashed.data).toStrictEqual([
      [Date.parse("2026-10-28T00:00:00Z"), -40],
      [Date.parse("2026-10-28T00:15:00Z"), null],
      [Date.parse("2026-10-28T00:30:00Z"), null],
      [Date.parse("2026-10-28T00:45:00Z"), null],
    ]);
    expect(model.comparison?.label).toBe("7 days earlier");
    expect(model.comparison?.start).toBe(week.selection.start);
    expect(
      model.comparison?.rows.map((r) => [r.sensor, r.count, r.latest, r.lastTime]),
    ).toStrictEqual([[a, 1, -40, "2026-10-21T00:02:00Z"]]);
    expect(model.comparison?.missing).toBe(1);
    expect(sensorChartModel(history, [a], "mean").comparison).toBe(null);
    expect(
      sensorChartModel(history, [a], "mean", { history: earlier(1), offsetDays: 1 }).comparison
        ?.label,
    ).toBe("1 day earlier");
    expect([...EARLIER_WINDOW_DAYS]).toStrictEqual([1, 7, 28]);
  });

  it("earlier_window_must_match_the_loaded_window", () => {
    for (const [window, offsetDays] of [
      [earlier(7), 1],
      [earlier(3), 3],
      [earlier(7, [], { measurement: "matric_temperature_c" }), 7],
      [earlier(7, [], { stop: "2026-10-21T00:30:00Z" }), 7],
      [{ ...earlier(7), intervalMilliseconds: 5 * 60_000 }, 7],
    ] as const)
      expect(() =>
        sensorChartModel(history, [a], "mean", { history: window, offsetDays }),
      ).toThrow(/earlier window/i);
  });

  it("projection_merges_or_asks_for_a_repeat_read", () => {
    const MINUTE = 60_000;
    const minutes = (seconds: number, extra: Partial<SensorHistory> = {}): SensorHistory => ({
      ...input,
      intervalSeconds: seconds,
      ...extra,
    });
    // One-minute intervals merge into 15 minutes, so the chart needs no read.
    const merged = sensorChartProjection(minutes(60), null, 15 * MINUTE, [a], "mean");
    expect(merged?.error).toBe("");
    const mergedModel = merged?.model;
    if (!mergedModel) throw new Error("The merged projection has no model.");
    expect(pointValue(mergedModel.series[0], 3)).toBe(-10);
    // A loaded 15-minute window cannot show 5 minutes. Null asks for a repeat read.
    expect(sensorChartProjection(minutes(900), null, 5 * MINUTE, [a], "mean")).toBe(null);
    // The earlier window must also merge into the chart interval.
    const week = {
      history: minutes(900, {
        series: [],
        selection: {
          ...selection,
          start: "2026-10-21T00:00:00Z",
          stop: "2026-10-21T01:00:00Z",
        },
      }),
      offsetDays: 7,
    };
    expect(sensorChartProjection(minutes(60), week, 5 * MINUTE, [a], "mean")).toBe(null);
    expect(sensorChartProjection(minutes(60), week, 15 * MINUTE, [a], "mean")?.error).toBe("");
    // A chart over the bucket bound keeps the loaded intervals and makes no read.
    const month = minutes(3600, {
      selection: { ...selection, stop: "2026-11-28T00:00:00Z" },
      series: Array.from({ length: 6 }, (_, i) =>
        series("sensor-" + i.toString(16).padStart(24, "0"), []),
      ),
    });
    expect(sensorChartProjection(month, null, 5 * MINUTE, [], "mean")?.error).toMatch(
      /longer interval/,
    );
    // Other failures stay visible as errors.
    expect(
      sensorChartProjection(minutes(60), null, 15 * MINUTE, [a, a], "mean")?.error,
    ).toMatch(/sensor/i);
  });

  it("map_clicks_open_markers_first_then_shaded_blocks", () => {
    const point = (
      sensor_name: string,
      influx_device_id: string,
      block_id: string,
    ): MapFeature => ({
      type: "Feature",
      geometry: null,
      properties: { sensor_name, influx_device_id, block_id },
    });
    const sensors: Sensor[] = [
      point("Probe 1", "SE0X", "P"),
      point("Probe 2", "SE0X", "P"),
      point("Leaf", "LW1", "P"),
      point("Air", "AIR", " B North "),
      point("Unlinked", "", "P"),
    ].map((feature) => ({ enabled: true, feature }));
    const [probe1, probe2, leaf, , unlinked] = sensors.map(({ feature }) => feature);
    const block = (boundary_name: string, boundary_type = "vineyard_block"): MapFeature => ({
      type: "Feature",
      geometry: null,
      properties: { boundary_name, boundary_type },
    });
    // One marker opens its device under the sensor name.
    expect(mapClickSensorFocus([leaf], [], sensors, false)).toStrictEqual({
      title: "Leaf",
      devices: ["LW1"],
    });
    // All markers at the click point count. A node and its probes share one device name.
    expect(
      mapClickSensorFocus([probe1, probe2, leaf], [block("P")], sensors, true),
    ).toStrictEqual({ title: "3 sensors at this point", devices: ["LW1", "SE0X"] });
    // Only linked markers name the focus.
    expect(mapClickSensorFocus([leaf, unlinked], [], sensors, false)).toStrictEqual({
      title: "Leaf",
      devices: ["LW1"],
    });
    // A marker without a device name opens nothing, unless a shaded block is under it.
    expect(mapClickSensorFocus([unlinked], [block("P")], sensors, false)).toBe(null);
    expect(mapClickSensorFocus([unlinked], [block("P")], sensors, true)).toStrictEqual({
      title: "P sensors",
      devices: ["LW1", "SE0X"],
    });
    expect(mapClickSensorFocus([], [block(" B North ")], sensors, true)).toStrictEqual({
      title: "B North sensors",
      devices: ["AIR"],
    });
    // Only a shaded vineyard block with named sensors opens history.
    expect(mapClickSensorFocus([], [block("P")], sensors, false)).toBe(null);
    expect(mapClickSensorFocus([], [block("P", "ranch")], sensors, true)).toBe(null);
    expect(mapClickSensorFocus([], [block("Q")], sensors, true)).toBe(null);
    expect(mapClickSensorFocus([], [block(" ")], sensors, true)).toBe(null);
  });
});
