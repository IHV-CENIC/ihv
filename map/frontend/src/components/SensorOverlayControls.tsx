/** Choose the public reading that colors sensor markers, and show its scale and coverage. */

import { Button } from "@/components/ui/button";

import type { SensorOverlayState } from "../hooks/useSensorOverlay";
import { VERIFIED_MEASUREMENTS } from "../sensorChart";
import {
  NO_READING_COLOR,
  SENSOR_OVERLAY_STATISTICS,
  type SensorOverlayStatistic,
} from "../sensorOverlay";
import { sensorWindowLabel, type SensorOverlaySelection } from "../sensorView";

const STATISTIC_LABELS: Record<SensorOverlayStatistic, string> = {
  latest: "Latest reading",
  mean: "Mean",
  min: "Minimum",
  max: "Maximum",
};
const formatValue = (value: number) => Number(value.toPrecision(4)).toString();
const utcTime = (time: string) => `${time.slice(0, 16).replace("T", " ")} UTC`;

type SensorOverlayControlsProps = {
  selection: SensorOverlaySelection | null;
  setSelection: (selection: SensorOverlaySelection | null) => void;
  state: SensorOverlayState;
};

/** Select a measurement and statistic, then explain the marker colors in a legend. */
export function SensorOverlayControls({
  selection,
  setSelection,
  state: { overlay, blocks, loading, error, reload },
}: SensorOverlayControlsProps) {
  const statistic = selection?.statistic ?? "latest";
  return (
    <div className="sensor-overlay">
      <label className="imagery-browse-control">
        <span>Color by</span>
        <select
          value={selection?.measurement ?? ""}
          onChange={(event) =>
            setSelection(
              event.target.value
                ? {
                    measurement: event.target.value,
                    statistic,
                    window: selection?.window ?? null,
                  }
                : null,
            )
          }
        >
          <option value="">No reading</option>
          {VERIFIED_MEASUREMENTS.map(({ id, label, unit }) => (
            <option key={id} value={id}>
              {label} ({unit})
            </option>
          ))}
        </select>
      </label>
      {selection && (
        <label className="imagery-browse-control">
          <span>Statistic</span>
          <select
            value={statistic}
            onChange={(event) =>
              setSelection({
                ...selection,
                statistic: event.target.value as SensorOverlayStatistic,
              })
            }
          >
            {SENSOR_OVERLAY_STATISTICS.map((item) => (
              <option key={item} value={item}>
                {STATISTIC_LABELS[item]}
              </option>
            ))}
          </select>
        </label>
      )}
      {selection && (
        <div className="sensor-overlay-status">
          {loading && <p role="status">Loading {sensorWindowLabel(selection.window)}…</p>}
          {selection.window && (
            <p className="dataset-meta">
              The chart set this window.{" "}
              <Button
                onClick={() => setSelection({ ...selection, window: null })}
                size="sm"
                type="button"
                variant="link"
              >
                Use {sensorWindowLabel(null)}
              </Button>
            </p>
          )}
          {error && (
            <p role="alert">
              {error}{" "}
              <Button onClick={reload} size="sm" type="button" variant="link">
                Try again
              </Button>
            </p>
          )}
          {overlay && (
            <>
              <p className="dataset-meta">
                {STATISTIC_LABELS[overlay.statistic]} from {utcTime(overlay.selection.start)}{" "}
                to {utcTime(overlay.selection.stop)}.{" "}
                <Button onClick={reload} size="sm" type="button" variant="link">
                  Reload
                </Button>
              </p>
              <ul aria-label="Marker color scale" className="sensor-overlay-legend">
                {overlay.legend.map(({ value, color }) => (
                  <li key={value}>
                    <span
                      aria-hidden="true"
                      className="sensor-overlay-swatch"
                      style={{ backgroundColor: color }}
                    />
                    {formatValue(value)} {overlay.measurement.unit}
                  </li>
                ))}
                <li>
                  <span
                    aria-hidden="true"
                    className="sensor-overlay-swatch"
                    style={{ backgroundColor: NO_READING_COLOR }}
                  />
                  No reading
                </li>
              </ul>
              {blocks && blocks.size > 0 && (
                <table className="sensor-overlay-blocks">
                  <caption>
                    Each vineyard block shows the same statistic across its sensors on this
                    scale.
                  </caption>
                  <thead>
                    <tr>
                      <th scope="col">Block</th>
                      <th scope="col">{STATISTIC_LABELS[overlay.statistic]}</th>
                      <th scope="col">Devices</th>
                    </tr>
                  </thead>
                  <tbody>
                    {[...blocks]
                      .sort(([left], [right]) =>
                        left.localeCompare(right, undefined, { numeric: true }),
                      )
                      .map(([block, summary]) => (
                        <tr key={block}>
                          <th scope="row">
                            <span
                              aria-hidden="true"
                              className="sensor-overlay-swatch"
                              style={{ backgroundColor: summary.color }}
                            />
                            {block}
                          </th>
                          <td>
                            {formatValue(summary.value)} {overlay.measurement.unit}
                          </td>
                          <td>
                            {summary.devices} of {summary.total}
                          </td>
                        </tr>
                      ))}
                  </tbody>
                </table>
              )}
              {overlay.ambiguous.length > 0 && (
                <p className="dataset-meta">
                  More than one device uses the name {overlay.ambiguous.join(", ")}, so those
                  markers stay gray.
                </p>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}
