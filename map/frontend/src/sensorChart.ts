/** Project bounded public history into unit-aware chart series and observation summaries. */

import type { LineSeriesOption } from "echarts/charts";

import {
  aggregateSensorHistory,
  checkChartSize,
  mergesInto,
  type AggregatedSensorHistory,
  type SensorDevice,
  type SensorHistoryBucket,
} from "./sensorHistoryAggregation.ts";
import type { SensorHistory, SensorSeries } from "./sensorHistoryContract.ts";

export type SensorChartStatistic = "mean" | "min" | "max";

// Units are verified in sensors/influxdb/public_api/README.md. Generic names stay unlisted.
export const VERIFIED_MEASUREMENTS = [
  { id: "atmos_air_temperature_c", label: "Air temperature · ATMOS", unit: "°C" },
  { id: "atmos_relative_humidity_percent", label: "Relative humidity · ATMOS", unit: "%" },
  { id: "matric_potential_kpa", label: "Soil matric potential", unit: "kPa" },
  { id: "matric_temperature_c", label: "Soil temperature · matric", unit: "°C" },
  { id: "uv_a_irradiance_w_m2", label: "UV-A irradiance", unit: "W/m²" },
  { id: "purpleair_temperature_f", label: "Temperature · PurpleAir", unit: "°F" },
  { id: "purpleair_humidity_percent", label: "Humidity · PurpleAir", unit: "%" },
  { id: "purpleair_pressure_hpa", label: "Pressure · PurpleAir", unit: "hPa" },
] as const;
const COLORS = [
  "#2186b8",
  "#ca6600",
  "#14896a",
  "#b95b9d",
  "#927e10",
  "#8e6bc1",
  "#ce555c",
  "#178a96",
];

/** Return only advertised measurements whose source units have been verified. */
export function sensorChartMeasurements(available: readonly string[]) {
  return VERIFIED_MEASUREMENTS.filter(({ id }) => available.includes(id));
}

function colorFor(sensor: string): string {
  let hash = 2166136261;
  for (const character of sensor) hash = Math.imul(hash ^ character.charCodeAt(0), 16777619);
  return COLORS[(hash >>> 0) % COLORS.length];
}

/** Most aliases one chart compares. */
export const MAX_COMPARED_SENSORS = 8;

/** Days between the loaded window and an earlier window that the chart can overlay. */
export const EARLIER_WINDOW_DAYS = [1, 7, 28] as const;
const DAY = 24 * 60 * 60 * 1000;

/** Name an earlier window by its distance from the loaded window. */
export function earlierWindowLabel(days: number): string {
  return `${days} ${days === 1 ? "day" : "days"} earlier`;
}

/** The same measurement and window length, a whole number of days earlier, same interval. */
export type SensorChartComparison = {
  history: AggregatedSensorHistory;
  offsetDays: number;
};

type ChartSeries = AggregatedSensorHistory["series"][number];

/** Summarize one alias's buckets for the observation table. */
function observationRow(
  { sensor, device, points }: ChartSeries,
  statistic: SensorChartStatistic,
) {
  let latest: SensorHistoryBucket | undefined;
  let count = 0;
  let min: number | null = null;
  let max: number | null = null;
  for (const point of points) {
    count += point.count;
    if (point.count) latest = point;
    if (point.min !== null) min = min === null ? point.min : Math.min(min, point.min);
    if (point.max !== null) max = max === null ? point.max : Math.max(max, point.max);
  }
  return {
    sensor,
    device,
    color: colorFor(sensor),
    count,
    min,
    max,
    lastTime: latest?.lastTime ?? null,
    latest: latest?.[statistic] ?? null,
    missingFinalInterval: points.at(-1)?.count === 0,
  };
}

/** Name a series by inventory label and alias. The alias keeps names unique across devices. */
function seriesName({ sensor, device }: ChartSeries): string {
  return device ? `${deviceLabel(device)} · ${sensor}` : sensor;
}

/** Reject an earlier window that would not align bucket by bucket with the loaded window. */
function checkComparison(history: AggregatedSensorHistory, comparison: SensorChartComparison) {
  const offset = comparison.offsetDays * DAY;
  const earlier = comparison.history;
  if (
    !(EARLIER_WINDOW_DAYS as readonly number[]).includes(comparison.offsetDays) ||
    earlier.selection.measurement !== history.selection.measurement ||
    earlier.intervalMilliseconds !== history.intervalMilliseconds ||
    Date.parse(earlier.selection.start) + offset !== Date.parse(history.selection.start) ||
    Date.parse(earlier.selection.stop) + offset !== Date.parse(history.selection.stop)
  ) {
    throw new Error("The earlier window does not match the loaded window.");
  }
}

/** Name a device by its inventory label, or by its device name when it has no label. */
export function deviceLabel(device: SensorDevice): string {
  return device.label ?? device.name;
}

/** Return the label and block that follow an alias, with a leading space, or an empty string. */
export function deviceText(device: SensorDevice | null): string {
  return device
    ? ` ${deviceLabel(device)}${device.block ? ` · Block ${device.block}` : ""}`
    : "";
}

/**
 * List the aliases of the focused map devices, or every alias when there is no focus.
 *
 * @param series The aliases of one loaded history with their inventory device names.
 * @param devices Inventory device names of a map sensor or group, or null for no focus.
 * @returns Distinct aliases in alias order. Callers select at most `MAX_COMPARED_SENSORS`.
 */
export function focusedSensors(
  series: readonly Pick<SensorSeries, "sensor" | "device_name">[],
  devices: readonly string[] | null,
): string[] {
  const wanted = devices && new Set(devices);
  const aliases = series
    .filter((item) => !wanted || (item.device_name !== null && wanted.has(item.device_name)))
    .map((item) => item.sensor);
  return [...new Set(aliases)].sort();
}

/** Keep distinct aliases, stable colors, explicit gaps and source times in the chart projection. */
export function sensorChartModel(
  history: AggregatedSensorHistory,
  selected: readonly string[],
  statistic: SensorChartStatistic,
  comparison: SensorChartComparison | null = null,
) {
  const measurement = VERIFIED_MEASUREMENTS.find(
    ({ id }) => id === history.selection.measurement,
  );
  if (!measurement) throw new Error("This measurement has no verified chart unit.");
  if (!["mean", "min", "max"].includes(statistic))
    throw new Error("Select a valid statistic.");
  if (selected.length > MAX_COMPARED_SENSORS)
    throw new Error("Compare at most eight sensors.");
  if (
    new Set(selected).size !== selected.length ||
    selected.some((id) => !history.series.some((s) => s.sensor === id))
  ) {
    throw new Error("Select distinct sensors from this history.");
  }
  if (comparison) checkComparison(history, comparison);
  const chosen = history.series.filter(({ sensor }) => selected.includes(sensor));
  const line = (item: ChartSeries, offset: number): LineSeriesOption => ({
    type: "line",
    showSymbol: true,
    symbolSize: 4,
    connectNulls: false,
    itemStyle: { color: colorFor(item.sensor) },
    lineStyle: { color: colorFor(item.sensor), type: offset ? "dashed" : "solid" },
    // An earlier bucket moves forward by the offset, so both windows share one time axis.
    data: item.points.map((point) => [Date.parse(point.start) + offset, point[statistic]]),
  });
  const series = chosen.map((item) => ({
    ...line(item, 0),
    id: item.sensor,
    name: seriesName(item),
  }));
  let earlier = null;
  if (comparison) {
    const label = earlierWindowLabel(comparison.offsetDays);
    const offset = comparison.offsetDays * DAY;
    const matches = comparison.history.series.filter(({ sensor }) =>
      selected.includes(sensor),
    );
    series.push(
      ...matches.map((item) => ({
        ...line(item, offset),
        id: `${item.sensor}:earlier`,
        name: `${seriesName(item)} · ${label}`,
      })),
    );
    earlier = {
      label,
      start: comparison.history.selection.start,
      stop: comparison.history.selection.stop,
      rows: matches.map((item) => observationRow(item, statistic)),
      // Selected aliases with no reading in the earlier window.
      missing: chosen.length - matches.length,
    };
  }
  return {
    measurement,
    series,
    rows: chosen.map((item) => observationRow(item, statistic)),
    comparison: earlier,
    fetchedAt: history.fetchedAt,
    availableSensors: history.series.map(({ sensor, device }) => ({
      sensor,
      device,
      color: colorFor(sensor),
    })),
  };
}

/**
 * Chart the loaded windows at one interval, or return null when they need a repeat read.
 *
 * Both windows must merge into the interval. A chart above the bucket bound returns its error
 * instead, because a repeat read cannot make it smaller. Other failures also return an error.
 */
export function sensorChartProjection(
  history: SensorHistory,
  earlier: { history: SensorHistory; offsetDays: number } | null,
  intervalMilliseconds: number,
  selected: readonly string[],
  statistic: SensorChartStatistic,
) {
  try {
    if (
      !mergesInto(history, intervalMilliseconds) ||
      (earlier && !mergesInto(earlier.history, intervalMilliseconds))
    ) {
      checkChartSize(history.selection, intervalMilliseconds, history.series.length);
      return null;
    }
    return {
      model: sensorChartModel(
        aggregateSensorHistory(history, intervalMilliseconds),
        selected,
        statistic,
        earlier && {
          history: aggregateSensorHistory(earlier.history, intervalMilliseconds),
          offsetDays: earlier.offsetDays,
        },
      ),
      error: "",
    };
  } catch (failure) {
    return {
      model: null,
      error: failure instanceof Error ? failure.message : "History could not be summarized.",
    };
  }
}
