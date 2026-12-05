/** Show the observation summary of loaded chart sensors, with their map colors when shared. */

import { deviceText, sensorChartModel, type SensorChartStatistic } from "../sensorChart";
import {
  SENSOR_OVERLAY_STATISTIC_LABELS,
  sensorOverlayDeviceValue,
  type SensorOverlay,
} from "../sensorOverlay";
import { OverlaySwatch } from "./SensorOverlayLegend";

type ObservationRow = ReturnType<typeof sensorChartModel>["rows"][number];

const formatValue = (value: number | null) =>
  value === null ? "No reading" : Number(value.toPrecision(5)).toString();

/**
 * Show reading counts, range, latest statistic and source time for one loaded window. When the
 * map colors the same window, each row also shows the map value and color of its device.
 */
export function SensorObservationTable({
  caption,
  overlay = null,
  rows,
  statistic,
}: {
  caption: string;
  overlay?: SensorOverlay | null;
  rows: readonly ObservationRow[];
  statistic: SensorChartStatistic;
}) {
  return (
    <div className="sensor-history-table">
      <table>
        <caption>{caption}</caption>
        <thead>
          <tr>
            <th>Sensor</th>
            <th>Readings</th>
            <th>Range</th>
            <th>Latest {statistic}</th>
            <th>Latest observation</th>
            {overlay ? (
              <th>
                Map {SENSOR_OVERLAY_STATISTIC_LABELS[overlay.statistic].toLowerCase()} of the
                window
              </th>
            ) : null}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => {
            const map = overlay && sensorOverlayDeviceValue(overlay, row.device?.name ?? null);
            return (
              <tr key={row.sensor}>
                <th scope="row">
                  <code>{row.sensor}</code>
                  {deviceText(row.device)}
                </th>
                <td>{row.count}</td>
                <td>
                  {formatValue(row.min)} to {formatValue(row.max)}
                </td>
                <td>{formatValue(row.latest)}</td>
                <td>
                  <time>{row.lastTime}</time>
                  {row.missingFinalInterval ? (
                    <span className="sensor-history-warning">
                      {" "}
                      No reading in the final interval.
                    </span>
                  ) : null}
                </td>
                {map ? (
                  <td>
                    {map.color ? <OverlaySwatch color={map.color} /> : null}
                    {map.text}
                  </td>
                ) : null}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
