/** Public history controls that reuse the bounded reader and aggregation owner. */

import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { XIcon } from "lucide-react";

import { Button } from "@/components/ui/button";
import { sensorHistoryClient } from "../sensorHistory";
import { aggregateSensorHistory, type SensorDevice } from "../sensorHistoryAggregation";
import type { SensorHistory } from "../sensorHistoryContract";
import {
  chartSettingsFromOverlay,
  type SensorChartSettings,
  type SensorOverlaySelection,
} from "../sensorView";
import type { SensorHistoryFocus } from "../types";
import {
  deviceLabel,
  EARLIER_WINDOW_DAYS,
  earlierWindowLabel,
  focusedSensors,
  MAX_COMPARED_SENSORS,
  sensorChartMeasurements,
  sensorChartModel,
  type SensorChartStatistic,
} from "../sensorChart";
import { SensorHistoryChart } from "./SensorHistoryChart";

const HOUR = 60 * 60 * 1000;
const utcInput = (time: number) => new Date(time).toISOString().slice(0, 16);
const formatValue = (value: number | null) =>
  value === null ? "No reading" : Number(value.toPrecision(5)).toString();
const deviceText = (device: SensorDevice | null) =>
  device ? ` ${deviceLabel(device)}${device.block ? ` · Block ${device.block}` : ""}` : "";
const DAY = 24 * HOUR;

type ObservationRow = ReturnType<typeof sensorChartModel>["rows"][number];

/** Show reading counts, range, latest statistic and source time for one loaded window. */
function ObservationTable({
  caption,
  rows,
  statistic,
}: {
  caption: string;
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
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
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
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/**
 * Load explicit UTC windows and compare up to eight public aliases, first those of a map focus.
 *
 * While the map colors by a reading, the dialog starts from the map settings. Each load and each
 * statistic change on loaded readings shares the measurement, window, and statistic through
 * `onShare`.
 */
export default function SensorHistoryDialog({
  focus,
  onClose,
  onShare,
  overlay,
}: {
  focus: SensorHistoryFocus | null;
  onClose: () => void;
  onShare: (chart: SensorChartSettings) => void;
  overlay: SensorOverlaySelection | null;
}) {
  const [initial] = useState(() => chartSettingsFromOverlay(overlay, Date.now()));
  const dialog = useRef<HTMLDialogElement | null>(null);
  const pending = useRef<AbortController | null>(null);
  // The settings of the readings on screen, or null before a successful load.
  const shown = useRef<SensorChartSettings | null>(null);
  const [available, setAvailable] = useState<ReturnType<typeof sensorChartMeasurements>>([]);
  const [measurement, setMeasurement] = useState(initial.measurement);
  const [discoveryAttempt, setDiscoveryAttempt] = useState(0);
  const [discoveryError, setDiscoveryError] = useState("");
  const [start, setStart] = useState(() => utcInput(initial.window.start));
  const [stop, setStop] = useState(() => utcInput(initial.window.stop));
  const [interval, setInterval] = useState(HOUR);
  const [statistic, setStatistic] = useState<SensorChartStatistic>(initial.statistic);
  const [selected, setSelected] = useState<string[]>([]);
  const [history, setHistory] = useState<SensorHistory | null>(null);
  // Days before the loaded window for the dashed overlay, or 0 for no earlier window.
  const [offsetDays, setOffsetDays] = useState(0);
  const [earlier, setEarlier] = useState<{
    history: SensorHistory;
    offsetDays: number;
  } | null>(null);
  const [earlierError, setEarlierError] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const node = dialog.current;
    if (node && !node.open) node.showModal();
    return () => {
      pending.current?.abort();
    };
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    setDiscoveryError("");
    sensorHistoryClient
      .measurements(controller.signal)
      .then((names) => {
        if (controller.signal.aborted) return;
        const descriptors = sensorChartMeasurements(names);
        setAvailable(descriptors);
        setMeasurement((current) =>
          descriptors.some((item) => item.id === current)
            ? current
            : (descriptors[0]?.id ?? ""),
        );
        if (!descriptors.length)
          setDiscoveryError("No measurements with verified units are available.");
      })
      .catch(() => {
        if (!controller.signal.aborted)
          setDiscoveryError("Measurements are unavailable. Try again.");
      });
    return () => controller.abort();
  }, [discoveryAttempt]);

  // Aliases of the focused map sensors in the loaded history, or null without a focus.
  const focusMatches = useMemo(
    () => (history && focus ? focusedSensors(history.readings, focus.devices) : null),
    [history, focus],
  );

  const projection = useMemo(() => {
    if (!history) return null;
    try {
      return {
        model: sensorChartModel(
          aggregateSensorHistory(history, interval),
          selected,
          statistic,
          earlier && {
            history: aggregateSensorHistory(earlier.history, interval),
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
  }, [history, earlier, interval, selected, statistic]);

  async function load(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    pending.current?.abort();
    const controller = new AbortController();
    pending.current = controller;
    setError("");
    setEarlierError("");
    setHistory(null);
    setEarlier(null);
    setSelected([]);
    setBusy(true);
    shown.current = null;
    const startTime = Date.parse(`${start}Z`);
    const stopTime = Date.parse(`${stop}Z`);
    try {
      const result = await sensorHistoryClient.read(
        {
          measurement,
          start: new Date(startTime).toISOString(),
          stop: new Date(stopTime).toISOString(),
        },
        controller.signal,
      );
      if (controller.signal.aborted) return;
      setHistory(result);
      shown.current = { measurement, statistic, window: { start: startTime, stop: stopTime } };
      onShare(shown.current);
      setSelected(
        focusedSensors(result.readings, focus?.devices ?? null).slice(0, MAX_COMPARED_SENSORS),
      );
      if (offsetDays) {
        // Show the loaded window first. An earlier-window failure only removes the overlay.
        const shift = offsetDays * DAY;
        try {
          const before = await sensorHistoryClient.read(
            {
              measurement,
              start: new Date(startTime - shift).toISOString(),
              stop: new Date(stopTime - shift).toISOString(),
            },
            controller.signal,
          );
          if (!controller.signal.aborted) setEarlier({ history: before, offsetDays });
        } catch (failure) {
          if (!controller.signal.aborted)
            setEarlierError(
              `The earlier window is unavailable. ${failure instanceof Error ? failure.message : ""}`.trim(),
            );
        }
      }
    } catch (failure) {
      if (!controller.signal.aborted)
        setError(failure instanceof Error ? failure.message : "History is unavailable.");
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  // The chart aggregates the loaded readings again without a read, so the map follows at once.
  function changeStatistic(next: SensorChartStatistic) {
    setStatistic(next);
    if (!shown.current) return;
    shown.current = { ...shown.current, statistic: next };
    onShare(shown.current);
  }

  const model = projection?.model;
  return (
    <dialog
      className="sensor-history-dialog"
      aria-labelledby="sensor-history-heading"
      onClose={onClose}
      ref={dialog}
    >
      <header className="sensor-history-heading">
        <div>
          <p className="eyebrow">Public readings</p>
          <h2 id="sensor-history-heading">Sensor history</h2>
        </div>
        <Button
          aria-label="Close sensor history"
          onClick={() => dialog.current?.close()}
          size="icon-sm"
          variant="outline"
        >
          <XIcon aria-hidden="true" />
        </Button>
      </header>
      <p>
        {focus
          ? `Showing ${focus.title}. Load a measurement that these sensors report.`
          : "Compare readings by public sensor alias and inventory label."}
      </p>
      <form className="sensor-history-controls" onSubmit={load}>
        <label>
          Measurement
          <select
            aria-label="History measurement"
            value={measurement}
            onChange={(event) => setMeasurement(event.target.value)}
            disabled={!available.length}
          >
            {!available.length ? (
              <option value="">Loading measurements…</option>
            ) : (
              available.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.label} ({item.unit})
                </option>
              ))
            )}
          </select>
        </label>
        <label>
          Start (UTC)
          <input
            aria-label="History start (UTC)"
            type="datetime-local"
            required
            value={start}
            onChange={(event) => setStart(event.target.value)}
          />
        </label>
        <label>
          Stop (UTC)
          <input
            aria-label="History stop (UTC)"
            type="datetime-local"
            required
            value={stop}
            onChange={(event) => setStop(event.target.value)}
          />
        </label>
        <label>
          Compare with
          <select
            aria-label="Compare with an earlier window"
            value={offsetDays}
            onChange={(event) => setOffsetDays(Number(event.target.value))}
          >
            <option value={0}>No earlier window</option>
            {EARLIER_WINDOW_DAYS.map((days) => (
              <option key={days} value={days}>
                {earlierWindowLabel(days)}
              </option>
            ))}
          </select>
        </label>
        <label>
          Interval
          <select
            aria-label="History interval"
            value={interval}
            onChange={(event) => setInterval(Number(event.target.value))}
          >
            {[5, 15, 60, 360, 1440].map((minutes) => (
              <option key={minutes} value={minutes * 60_000}>
                {minutes < 60
                  ? `${minutes} minutes`
                  : `${minutes / 60} ${minutes === 60 ? "hour" : "hours"}`}
              </option>
            ))}
          </select>
        </label>
        <label>
          Statistic
          <select
            aria-label="History statistic"
            value={statistic}
            onChange={(event) => changeStatistic(event.target.value as SensorChartStatistic)}
          >
            <option value="mean">Mean</option>
            <option value="min">Minimum</option>
            <option value="max">Maximum</option>
          </select>
        </label>
        <Button type="submit" disabled={!available.length}>
          Load history
        </Button>
      </form>
      <p className="sensor-history-note">
        Choose up to 31 days. Chart times use UTC. Empty intervals remain gaps.
      </p>
      {discoveryError ? (
        <div role="alert">
          {discoveryError}{" "}
          <Button onClick={() => setDiscoveryAttempt((value) => value + 1)} variant="outline">
            Retry measurements
          </Button>
        </div>
      ) : null}
      {busy ? (
        <p role="status">{history ? "Loading the earlier window…" : "Loading readings…"}</p>
      ) : null}
      {error || projection?.error ? <p role="alert">{error || projection?.error}</p> : null}
      {history && model ? (
        <section aria-label="Loaded sensor history">
          <h3>
            {model.measurement.label} ({model.measurement.unit})
          </h3>
          <p className="sensor-history-note">
            Loaded window: <time>{history.selection.start}</time> to{" "}
            <time>{history.selection.stop}</time>. Fetched <time>{model.fetchedAt}</time>.
          </p>
          {model.partial ? (
            <p role="status" className="sensor-history-warning">
              Partial history: the page limit was reached. Missing results may look like gaps.
              Choose a shorter window for more detail.
            </p>
          ) : null}
          {model.comparison ? (
            <p className="sensor-history-note">
              Dashed lines show the window {model.comparison.label}:{" "}
              <time>{model.comparison.start}</time> to <time>{model.comparison.stop}</time>,
              moved onto the loaded times.
              {model.comparison.missing
                ? ` ${model.comparison.missing} selected ${model.comparison.missing === 1 ? "sensor has" : "sensors have"} no reading in it.`
                : ""}
            </p>
          ) : null}
          {model.comparison?.partial ? (
            <p role="status" className="sensor-history-warning">
              Partial earlier window: the page limit was reached. Choose a shorter window.
            </p>
          ) : null}
          {earlierError ? <p role="alert">{earlierError}</p> : null}
          {model.availableSensors.length ? (
            <>
              <fieldset className="sensor-history-selection">
                <legend>Compare up to eight sensors</legend>
                {model.availableSensors.map(({ sensor, device, color }) => (
                  <label key={sensor}>
                    <input
                      type="checkbox"
                      checked={selected.includes(sensor)}
                      disabled={
                        selected.length >= MAX_COMPARED_SENSORS && !selected.includes(sensor)
                      }
                      onChange={(event) =>
                        setSelected((current) =>
                          event.target.checked
                            ? [...current, sensor]
                            : current.filter((item) => item !== sensor),
                        )
                      }
                    />
                    <span
                      className="sensor-history-swatch"
                      style={{ backgroundColor: color }}
                    />
                    <code>{sensor}</code>
                    {deviceText(device)}
                  </label>
                ))}
              </fieldset>
              {focus && focusMatches?.length === 0 ? (
                <p role="status">
                  {model.partial
                    ? `No readings from ${focus.title} in the loaded part of this window. Choose a shorter window.`
                    : `No readings from ${focus.title} for this measurement in this window. Choose another measurement or window.`}
                </p>
              ) : null}
              {focus && focusMatches && focusMatches.length > MAX_COMPARED_SENSORS ? (
                <p role="status">
                  {focusMatches.length} sensors match {focus.title}. The first eight are
                  selected.
                </p>
              ) : null}
              {selected.length ? (
                <SensorHistoryChart
                  model={model}
                  statistic={statistic}
                  start={history.selection.start}
                  stop={history.selection.stop}
                />
              ) : (
                <p role="status">Select a sensor to show its history.</p>
              )}
              <ObservationTable
                caption={`Selected sensor observations · ${model.measurement.unit}`}
                rows={model.rows}
                statistic={statistic}
              />
              {model.comparison?.rows.length ? (
                <ObservationTable
                  caption={`Observations ${model.comparison.label} · ${model.measurement.unit}`}
                  rows={model.comparison.rows}
                  statistic={statistic}
                />
              ) : null}
            </>
          ) : (
            <p role="status">No readings in this window.</p>
          )}
        </section>
      ) : null}
    </dialog>
  );
}
