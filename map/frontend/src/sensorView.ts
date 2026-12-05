/**
 * Share settings, sensors, and colors between the sensor chart and the map.
 *
 * The setting rules apply only while the map colors its sensors by a reading. Then a chart opens
 * with the map settings, and the chart settings move the map after each load and each statistic
 * change. A chart load of the window that the map shows keeps the map on the default window.
 * **Latest** has no chart interval statistic, so the map keeps it. Each charted device gets a
 * ring in its chart color on the map, and the chart rows show the map colors.
 */

import { sensorDeviceName } from "./mapSensorPresentation.ts";
import type { SensorChartStatistic } from "./sensorChart";
import type { SensorDevice } from "./sensorHistoryAggregation";
import type { SensorHistorySelection } from "./sensorHistoryContract";
import type { SensorOverlay, SensorOverlayStatistic } from "./sensorOverlay";
import type { MapFeature } from "./types";

const HOUR = 60 * 60 * 1000;

/** Hours in the default window, which ends at the current minute. */
export const DEFAULT_WINDOW_HOURS = 24;

/** A UTC window in epoch milliseconds, with an exclusive stop. */
export type SensorWindow = { start: number; stop: number };

/** The map overlay selection. A null window means the default window, new at each read. */
export type SensorOverlaySelection = {
  measurement: string;
  statistic: SensorOverlayStatistic;
  window: SensorWindow | null;
};

/** The settings that a chart load uses and shares. */
export type SensorChartSettings = {
  measurement: string;
  statistic: SensorChartStatistic;
  window: SensorWindow;
};

/** Return the last 24 hours, ending at the start of the current minute. */
export function defaultSensorWindow(now: number): SensorWindow {
  const stop = Math.floor(now / 60_000) * 60_000;
  return { start: stop - DEFAULT_WINDOW_HOURS * HOUR, stop };
}

/** Return the window that the overlay shows, when it shows the selected measurement. */
function shownWindow(
  selection: SensorOverlaySelection | null,
  overlay: SensorOverlay | null,
): SensorWindow | null {
  if (!selection || overlay?.selection.measurement !== selection.measurement) return null;
  return {
    start: Date.parse(overlay.selection.start),
    stop: Date.parse(overlay.selection.stop),
  };
}

/**
 * Return the first chart settings. A map on the default window opens the chart on the window
 * that the map shows. Without a map reading, the chart opens on the default window, and an empty
 * measurement selects the first one that the API gives.
 */
export function chartSettingsFromOverlay(
  selection: SensorOverlaySelection | null,
  overlay: SensorOverlay | null,
  now: number,
): SensorChartSettings {
  return {
    measurement: selection?.measurement ?? "",
    statistic: !selection || selection.statistic === "latest" ? "mean" : selection.statistic,
    window: selection?.window ?? shownWindow(selection, overlay) ?? defaultSensorWindow(now),
  };
}

/**
 * Return the overlay for new chart settings. Without a reading on the map, the map stays off.
 * A chart load of the measurement and window that the map shows keeps the map on the default
 * window. Any other load fixes the map window.
 */
export function overlayFromChart(
  selection: SensorOverlaySelection | null,
  chart: SensorChartSettings,
  overlay: SensorOverlay | null,
): SensorOverlaySelection | null {
  if (!selection) return null;
  const shown = selection.window ? null : shownWindow(selection, overlay);
  const keepsDefault =
    shown !== null &&
    chart.measurement === selection.measurement &&
    chart.window.start === shown.start &&
    chart.window.stop === shown.stop;
  return {
    measurement: chart.measurement,
    statistic: selection.statistic === "latest" ? "latest" : chart.statistic,
    window: keepsDefault ? null : chart.window,
  };
}

const utcMinute = (time: number) =>
  new Date(time).toISOString().slice(0, 16).replace("T", " ");

/** Name a window for the overlay panel. */
export function sensorWindowLabel(span: SensorWindow | null): string {
  return span
    ? `${utcMinute(span.start)} to ${utcMinute(span.stop)} UTC`
    : `the last ${DEFAULT_WINDOW_HOURS} hours`;
}

/** Chart line colors by inventory device name. */
export type ChartedDeviceColors = ReadonlyMap<string, string>;

/** Return the chart color of each charted device, from its first charted alias. */
export function chartedDeviceColors(
  rows: readonly { device: SensorDevice | null; color: string }[],
): ChartedDeviceColors {
  const colors = new Map<string, string>();
  for (const { device, color } of rows)
    if (device && !colors.has(device.name)) colors.set(device.name, color);
  return colors;
}

/** Add the chart color to the markers of each charted device. */
export function chartedDeviceFeatures(
  features: MapFeature[],
  charted: ChartedDeviceColors,
): MapFeature[] {
  if (!charted.size) return features;
  return features.map((feature) => {
    const color = charted.get(sensorDeviceName(feature));
    return color
      ? { ...feature, properties: { ...feature.properties, chart_color: color } }
      : feature;
  });
}

/** Return the overlay when it colors the same measurement and window as the chart, or null. */
export function overlayForChart(
  overlay: SensorOverlay | null,
  selection: SensorHistorySelection,
): SensorOverlay | null {
  if (!overlay) return null;
  const shown = overlay.selection;
  const same =
    shown.measurement === selection.measurement &&
    shown.start === selection.start &&
    shown.stop === selection.stop;
  return same ? overlay : null;
}
