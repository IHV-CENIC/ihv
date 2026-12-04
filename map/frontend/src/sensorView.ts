/**
 * Share the measurement, time window, and statistic between the sensor chart and the map.
 *
 * The rules apply only while the map colors its sensors by a reading. Then a chart opens with
 * the map settings, and the chart settings move the map after each load and each statistic
 * change. **Latest** has no chart interval statistic, so the map keeps it.
 */

import type { SensorChartStatistic } from "./sensorChart";
import type { SensorOverlayStatistic } from "./sensorOverlay";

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

/**
 * Return the first chart settings. Without a map reading, the chart opens on the default window,
 * and an empty measurement selects the first one that the API gives.
 */
export function chartSettingsFromOverlay(
  selection: SensorOverlaySelection | null,
  now: number,
): SensorChartSettings {
  return {
    measurement: selection?.measurement ?? "",
    statistic: !selection || selection.statistic === "latest" ? "mean" : selection.statistic,
    window: selection?.window ?? defaultSensorWindow(now),
  };
}

/** Return the overlay for new chart settings. Without a reading on the map, the map stays off. */
export function overlayFromChart(
  selection: SensorOverlaySelection | null,
  chart: SensorChartSettings,
): SensorOverlaySelection | null {
  if (!selection) return null;
  return {
    measurement: chart.measurement,
    statistic: selection.statistic === "latest" ? "latest" : chart.statistic,
    window: chart.window,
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
