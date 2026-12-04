/** Project bounded public history into unit-aware chart series and observation summaries. */

import type { LineSeriesOption } from "echarts/charts";

import type {
  AggregatedSensorHistory,
  SensorDevice,
  SensorHistoryBucket,
} from "./sensorHistoryAggregation";
import type { SensorReading } from "./sensorHistoryContract";

export type SensorChartStatistic = "mean" | "min" | "max";

// Units are verified in sensors/influxdb/public_api/README.md. Generic names stay unlisted.
const MEASUREMENTS = [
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
  return MEASUREMENTS.filter(({ id }) => available.includes(id));
}

function colorFor(sensor: string): string {
  let hash = 2166136261;
  for (const character of sensor) hash = Math.imul(hash ^ character.charCodeAt(0), 16777619);
  return COLORS[(hash >>> 0) % COLORS.length];
}

/** Most aliases one chart compares. */
export const MAX_COMPARED_SENSORS = 8;

/** Name a device by its inventory label, or by its device name when it has no label. */
export function deviceLabel(device: SensorDevice): string {
  return device.label ?? device.name;
}

/**
 * List the aliases of the focused map devices, or every alias when there is no focus.
 *
 * @param readings Validated readings of one loaded history.
 * @param devices Inventory device names of a map sensor or group, or null for no focus.
 * @returns Distinct aliases in alias order. Callers select at most `MAX_COMPARED_SENSORS`.
 */
export function focusedSensors(
  readings: readonly SensorReading[],
  devices: readonly string[] | null,
): string[] {
  const wanted = devices && new Set(devices);
  const aliases = readings
    .filter((row) => !wanted || (row.device_name !== null && wanted.has(row.device_name)))
    .map((row) => row.sensor);
  return [...new Set(aliases)].sort();
}

/** Keep distinct aliases, stable colors, explicit gaps and source times in the chart projection. */
export function sensorChartModel(
  history: AggregatedSensorHistory,
  selected: readonly string[],
  statistic: SensorChartStatistic,
) {
  const measurement = MEASUREMENTS.find(({ id }) => id === history.selection.measurement);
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
  const chosen = history.series.filter(({ sensor }) => selected.includes(sensor));
  const series: LineSeriesOption[] = chosen.map(({ sensor, device, points }) => ({
    id: sensor,
    // The alias keeps each series name unique when two devices share a label.
    name: device ? `${deviceLabel(device)} · ${sensor}` : sensor,
    type: "line",
    showSymbol: true,
    symbolSize: 4,
    connectNulls: false,
    itemStyle: { color: colorFor(sensor) },
    lineStyle: { color: colorFor(sensor) },
    data: points.map((point) => [Date.parse(point.start), point[statistic]]),
  }));
  const rows = chosen.map(({ sensor, device, points }) => {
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
  });
  return {
    measurement,
    series,
    rows,
    partial: history.partial,
    fetchedAt: history.fetchedAt,
    availableSensors: history.series.map(({ sensor, device }) => ({
      sensor,
      device,
      color: colorFor(sensor),
    })),
  };
}
