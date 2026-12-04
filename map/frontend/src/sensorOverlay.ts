/** Project one public reading statistic onto map sensor markers with a unit-aware color scale. */

import { sensorChartMeasurements } from "./sensorChart.ts";
import {
  sensorHistoryTimestamp,
  type SensorHistory,
  type SensorIdentity,
} from "./sensorHistoryContract.ts";
import { sensorDeviceName } from "./mapSensorPresentation.ts";
import type { MapFeature } from "./types";

export const SENSOR_OVERLAY_STATISTICS = ["latest", "mean", "min", "max"] as const;
export type SensorOverlayStatistic = (typeof SENSOR_OVERLAY_STATISTICS)[number];

/** Marker color for a map sensor without a reading, or with a name that is not unique. */
export const NO_READING_COLOR = "#8b9590";

// Five evenly spaced viridis stops: sequential, perceptually even, and readable without hue.
const RAMP = ["#440154", "#3b528b", "#21918c", "#5ec962", "#fde725"];

export type SensorOverlay = ReturnType<typeof sensorOverlayModel>;

function countNames(names: readonly (string | null)[]): Map<string, number> {
  const counts = new Map<string, number>();
  for (const name of names) if (name !== null) counts.set(name, (counts.get(name) ?? 0) + 1);
  return counts;
}

function rampColor(position: number): string {
  const scaled = Math.min(Math.max(position, 0), 1) * (RAMP.length - 1);
  const index = Math.min(Math.floor(scaled), RAMP.length - 2);
  const fraction = scaled - index;
  const channels = [1, 3, 5].map((offset) => {
    const from = parseInt(RAMP[index].slice(offset, offset + 2), 16);
    const to = parseInt(RAMP[index + 1].slice(offset, offset + 2), 16);
    return Math.round(from + (to - from) * fraction)
      .toString(16)
      .padStart(2, "0");
  });
  return `#${channels.join("")}`;
}

/**
 * Summarize each map device's readings and color it between the shown extremes.
 *
 * @param history Validated public readings of one measurement and window.
 * @param statistic The latest reading, or the mean, minimum or maximum in the window.
 * @param devices Inventory device names of the map sensors, one entry for each marker.
 * @param identities The public sensor list, with the inventory device name of each alias.
 * @returns Colored devices by name, names without a reading, and shared names. A name is shared
 *   when more than one alias or marker uses it. Shared names stay uncolored, because a reading
 *   can come from a different device than the marker.
 * @throws If the history is partial. The API returns the oldest readings first, so a partial
 *   history has no recent readings.
 */
export function sensorOverlayModel(
  history: SensorHistory,
  statistic: SensorOverlayStatistic,
  devices: readonly string[],
  identities: ReadonlyMap<string, SensorIdentity>,
) {
  const [measurement] = sensorChartMeasurements([history.selection.measurement]);
  if (!measurement) throw new Error("This measurement has no verified unit.");
  if (!SENSOR_OVERLAY_STATISTICS.includes(statistic))
    throw new Error("Select a valid statistic.");
  if (history.nextOffset !== null) {
    throw new Error(
      "The window has more readings than one load allows. Colors are not shown.",
    );
  }
  const markers = countNames(devices);
  const aliases = countNames([...identities.values()].map(({ device_name }) => device_name));
  const ambiguous = [...markers.keys()]
    .filter((name) => markers.get(name)! > 1 || (aliases.get(name) ?? 0) > 1)
    .sort();
  const shared = new Set(ambiguous);
  const byDevice = new Map<string, { time: string; value: number }[]>();
  for (const row of history.readings) {
    if (
      row.device_name === null ||
      !markers.has(row.device_name) ||
      shared.has(row.device_name)
    )
      continue;
    const rows = byDevice.get(row.device_name) ?? [];
    rows.push(row);
    byDevice.set(row.device_name, rows);
  }
  const values = new Map<string, number>();
  for (const [name, rows] of byDevice) {
    // Later rows win ties, so equal timestamps resolve to the API's last row.
    const latest = rows.reduce((best, row) =>
      sensorHistoryTimestamp(row.time) >= sensorHistoryTimestamp(best.time) ? row : best,
    );
    const numbers = rows.map((row) => row.value);
    values.set(
      name,
      {
        latest: latest.value,
        mean: numbers.reduce((sum, item) => sum + item, 0) / numbers.length,
        min: Math.min(...numbers),
        max: Math.max(...numbers),
      }[statistic],
    );
  }
  const shown = [...values.values()];
  const domain = shown.length ? { min: Math.min(...shown), max: Math.max(...shown) } : null;
  const span = domain ? domain.max - domain.min : 0;
  const position = (value: number) => (span ? (value - domain!.min) / span : 0.5);
  const legend = !domain
    ? []
    : span
      ? RAMP.map((color, index) => ({
          value: domain.min + (span * index) / (RAMP.length - 1),
          color,
        }))
      : [{ value: domain.min, color: rampColor(0.5) }];
  return {
    measurement,
    statistic,
    selection: history.selection,
    domain,
    legend,
    devices: new Map(
      [...values].map(([name, value]) => [name, { value, color: rampColor(position(value)) }]),
    ),
    missing: [...markers.keys()]
      .filter((name) => !byDevice.has(name) && !shared.has(name))
      .sort(),
    ambiguous,
  };
}

/** Add each marker's overlay color, or return the features unchanged without an overlay. */
export function sensorOverlayFeatures(
  features: MapFeature[],
  overlay: SensorOverlay | null,
): MapFeature[] {
  if (!overlay) return features;
  return features.map((feature) => {
    const color = overlay.devices.get(sensorDeviceName(feature))?.color ?? NO_READING_COLOR;
    return { ...feature, properties: { ...feature.properties, overlay_color: color } };
  });
}
