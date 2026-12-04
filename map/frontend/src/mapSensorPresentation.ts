/** Format sensor catalog features and decide when labels remain legible on the public map. */

import type { MapFeature, Sensor, SensorHistoryFocus } from "./types";

/** Largest visual scale at which selected sensor labels remain visible. */
export const SENSOR_LABEL_MAX_SCALE_METERS = 100;
const SENSOR_LABEL_REFERENCE_PIXELS = 100;
const EARTH_CIRCUMFERENCE_METERS = 40075016.68557849;

/** Return the canonical sensor block, with a clear group for incomplete records. */
export function sensorBlock(feature: MapFeature): string {
  return String(feature.properties?.block_id || "").trim() || "Unassigned";
}

/** Use the catalog type or label without its location suffix for sensor groups. */
export function sensorType(feature: MapFeature): string {
  const explicit = String(feature.properties?.sensor_type || "").trim();
  const label = String(feature.properties?.label || "")
    .split(" - ")[0]
    .trim();
  return (
    explicit || label || String(feature.properties?.description || "").trim() || "Unknown type"
  );
}

/** Return the most useful available sensor name for controls and map labels. */
export function sensorName(feature: MapFeature): string {
  return (
    feature.properties?.sensor_name ||
    feature.properties?.influx_device_id ||
    feature.properties?.sensor_id ||
    "Unnamed sensor"
  );
}

/** Return the inventory device name that links a map sensor to public readings. */
export function sensorDeviceName(feature: MapFeature): string {
  return String(feature.properties?.influx_device_id || "").trim();
}

/** Link map sensors to public history through their inventory device names. */
export function sensorHistoryFocus(
  title: string,
  sensors: readonly Sensor[],
): SensorHistoryFocus {
  const devices = sensors.map(({ feature }) => sensorDeviceName(feature)).filter(Boolean);
  return { title, devices: [...new Set(devices)].sort() };
}

/** Return whether labels are legible at the current latitude and map zoom. */
export function sensorLabelsVisibleAtScale(latitude: number, zoom: number): boolean {
  const metersPerPixel =
    (EARTH_CIRCUMFERENCE_METERS * Math.cos((latitude * Math.PI) / 180)) / 2 ** (zoom + 8);
  return metersPerPixel * SENSOR_LABEL_REFERENCE_PIXELS <= SENSOR_LABEL_MAX_SCALE_METERS;
}
