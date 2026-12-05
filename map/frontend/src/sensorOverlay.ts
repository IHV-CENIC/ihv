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

/** Control and heading names of the overlay statistics. */
export const SENSOR_OVERLAY_STATISTIC_LABELS: Record<SensorOverlayStatistic, string> = {
  latest: "Latest reading",
  mean: "Mean",
  min: "Minimum",
  max: "Maximum",
};

/** Show an overlay value with four significant digits. */
export const formatOverlayValue = (value: number) => Number(value.toPrecision(4)).toString();

/** Marker color for a map sensor without a reading, or with a name that is not unique. */
export const NO_READING_COLOR = "#8b9590";

// Five evenly spaced viridis stops: sequential, perceptually even, and readable without hue.
const RAMP = ["#440154", "#3b528b", "#21918c", "#5ec962", "#fde725"];

export type SensorOverlay = ReturnType<typeof sensorOverlayModel>;

function summarize(values: readonly number[], statistic: "mean" | "min" | "max"): number {
  if (statistic === "min") return Math.min(...values);
  if (statistic === "max") return Math.max(...values);
  return values.reduce((sum, item) => sum + item, 0) / values.length;
}

function countNames(names: readonly (string | null)[]): Map<string, number> {
  const counts = new Map<string, number>();
  for (const name of names) if (name !== null) counts.set(name, (counts.get(name) ?? 0) + 1);
  return counts;
}

/** Place a value between the domain extremes, or in the middle when the domain has one value. */
function domainColor(domain: { min: number; max: number }, value: number): string {
  const span = domain.max - domain.min;
  return rampColor(span ? (value - domain.min) / span : 0.5);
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
 * @param devices Inventory device names of the map sensors. A node and its probes share one.
 * @param identities The public sensor list, with the inventory device name of each alias.
 * @returns Colored devices by name, names without a reading, and shared names. A name is shared
 *   when more than one alias in the sensor list uses it. Shared names stay uncolored, because a
 *   reading can come from a different device than the marker.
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
  const names = new Set(devices);
  const aliases = countNames([...identities.values()].map(({ device_name }) => device_name));
  const ambiguous = [...names].filter((name) => (aliases.get(name) ?? 0) > 1).sort();
  const shared = new Set(ambiguous);
  const byDevice = new Map<string, { time: string; value: number }[]>();
  for (const row of history.readings) {
    if (row.device_name === null || !names.has(row.device_name) || shared.has(row.device_name))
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
    values.set(name, statistic === "latest" ? latest.value : summarize(numbers, statistic));
  }
  const shown = [...values.values()];
  const domain = shown.length ? { min: Math.min(...shown), max: Math.max(...shown) } : null;
  const span = domain ? domain.max - domain.min : 0;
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
      [...values].map(([name, value]) => [
        name,
        { value, color: domainColor(domain!, value) },
      ]),
    ),
    missing: [...names].filter((name) => !byDevice.has(name) && !shared.has(name)).sort(),
    ambiguous,
  };
}

/**
 * Return the map value text and marker color of one device for a chart row.
 *
 * A device without a map marker, or an alias without a device, has no map color. A map device
 * without a reading, or with a shared name, shows the gray marker color.
 */
export function sensorOverlayDeviceValue(
  overlay: SensorOverlay,
  deviceName: string | null,
): { text: string; color: string | null } {
  const shown = deviceName === null ? undefined : overlay.devices.get(deviceName);
  if (shown)
    return {
      text: `${formatOverlayValue(shown.value)} ${overlay.measurement.unit}`,
      color: shown.color,
    };
  if (deviceName !== null && overlay.missing.includes(deviceName))
    return { text: "No reading", color: NO_READING_COLOR };
  if (deviceName !== null && overlay.ambiguous.includes(deviceName))
    return { text: "Shared name", color: NO_READING_COLOR };
  return { text: "Not on the map", color: null };
}

/**
 * Return the basemap raster saturation. A shown overlay turns the basemap gray, so green land use
 * and other basemap colors do not read as values on the scale.
 */
export function sensorOverlayBasemapSaturation(overlay: SensorOverlay | null): number {
  return overlay ? -1 : 0;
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

/**
 * Summarize each vineyard block with the selected statistic across its colored devices.
 *
 * A block shows the lowest device minimum, the highest device maximum, or the mean of the device
 * values for the latest reading and the mean. All values share one measurement and unit, so the
 * marker scale applies. Each device counts once, so a node with probe markers does not weigh
 * more than a single sensor. Sensors without a block are omitted. Each summary also counts the
 * devices with readings and all named devices in the block.
 */
export function sensorOverlayBlocks(overlay: SensorOverlay, sensors: readonly MapFeature[]) {
  const { domain } = overlay;
  type BlockSummary = { value: number; color: string; devices: number; total: number };
  if (!domain) return new Map<string, BlockSummary>();
  const members = new Map<string, Set<string>>();
  const totals = new Map<string, Set<string>>();
  for (const feature of sensors) {
    const name = sensorDeviceName(feature);
    const block = String(feature.properties?.block_id || "").trim();
    if (!block || !name) continue;
    totals.set(block, (totals.get(block) ?? new Set()).add(name));
    if (overlay.devices.has(name))
      members.set(block, (members.get(block) ?? new Set()).add(name));
  }
  return new Map(
    [...members].map(([block, names]) => {
      const values = [...names].map((name) => overlay.devices.get(name)!.value);
      // Latest readings and means average across devices. Extremes keep the block extreme.
      const value = summarize(
        values,
        overlay.statistic === "latest" ? "mean" : overlay.statistic,
      );
      const summary: BlockSummary = {
        value,
        color: domainColor(domain, value),
        devices: names.size,
        total: totals.get(block)!.size,
      };
      return [block, summary];
    }),
  );
}

export type SensorOverlayBlocks = ReturnType<typeof sensorOverlayBlocks>;

/** Shade vineyard blocks by their summaries. Blocks without one fade while an overlay shows. */
export function sensorOverlayBoundaries(
  features: MapFeature[],
  blocks: SensorOverlayBlocks | null,
): MapFeature[] {
  if (!blocks) return features;
  return features.map((feature) => {
    if (feature.properties?.boundary_type !== "vineyard_block") return feature;
    const summary = blocks.get(String(feature.properties.boundary_name || "").trim());
    const shade = summary
      ? { overlay_color: summary.color }
      : { overlay_color: NO_READING_COLOR, display_fill_opacity: 0.1 };
    return { ...feature, properties: { ...feature.properties, ...shade } };
  });
}
