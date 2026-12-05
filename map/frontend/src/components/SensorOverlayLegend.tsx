/** Show the marker color scale of a sensor reading overlay. */

import { formatOverlayValue, NO_READING_COLOR, type SensorOverlay } from "../sensorOverlay";

/** Show one overlay color as a small square beside its text. */
export function OverlaySwatch({ color }: { color: string }) {
  return (
    <span
      aria-hidden="true"
      className="sensor-overlay-swatch"
      style={{ backgroundColor: color }}
    />
  );
}

/** List the scale colors with their values and unit, then the no-reading color. */
export function SensorOverlayLegend({ overlay }: { overlay: SensorOverlay }) {
  return (
    <ul aria-label="Marker color scale" className="sensor-overlay-legend">
      {overlay.legend.map(({ value, color }) => (
        <li key={value}>
          <OverlaySwatch color={color} />
          {formatOverlayValue(value)} {overlay.measurement.unit}
        </li>
      ))}
      <li>
        <OverlaySwatch color={NO_READING_COLOR} />
        No reading
      </li>
    </ul>
  );
}
