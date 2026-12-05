/** Public history controls that reuse the bounded reader and aggregation owner. */

import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { XIcon } from "lucide-react";

import { Button } from "@/components/ui/button";
import { sensorHistoryClient } from "../sensorHistory";
import { aggregateSensorHistory } from "../sensorHistoryAggregation";
import type { SensorHistory } from "../sensorHistoryContract";
import { SENSOR_OVERLAY_STATISTIC_LABELS, type SensorOverlay } from "../sensorOverlay";
import {
  chartedDeviceColors,
  chartSettingsFromOverlay,
  overlayForChart,
  type ChartedDeviceColors,
  type SensorChartSettings,
  type SensorOverlaySelection,
} from "../sensorView";
import type { SensorHistoryFocus } from "../types";
import {
  deviceText,
  EARLIER_WINDOW_DAYS,
  earlierWindowLabel,
  focusedSensors,
  MAX_COMPARED_SENSORS,
  sensorChartMeasurements,
  sensorChartModel,
  type SensorChartStatistic,
} from "../sensorChart";
import { SensorHistoryChart } from "./SensorHistoryChart";
import { SensorObservationTable } from "./SensorObservationTable";
import { SensorOverlayLegend } from "./SensorOverlayLegend";

const HOUR = 60 * 60 * 1000;
const utcInput = (time: number) => new Date(time).toISOString().slice(0, 16);
const DAY = 24 * HOUR;

/**
 * Load explicit UTC windows and compare up to eight public aliases, first those of a map focus.
 *
 * While the map colors by a reading, the dialog starts from the map settings. Each load and each
 * statistic change on loaded readings shares the measurement, window, and statistic through
 * `onShare`. Each change of the charted devices goes to the map through `onChartDevices`. When
 * the map colors the loaded window, the observation table shows the map colors.
 */
export default function SensorHistoryDialog({
  focus,
  onChartDevices,
  onClose,
  onShare,
  overlay,
  overlaySelection,
}: {
  focus: SensorHistoryFocus | null;
  onChartDevices: (charted: ChartedDeviceColors) => void;
  onClose: () => void;
  onShare: (chart: SensorChartSettings) => void;
  overlay: SensorOverlay | null;
  overlaySelection: SensorOverlaySelection | null;
}) {
  const [initial] = useState(() =>
    chartSettingsFromOverlay(overlaySelection, overlay, Date.now()),
  );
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

  // A map focus opened while the map colors by a reading loads the matching chart at once.
  const [loadsMapReading] = useState(() => Boolean(focus && overlaySelection));
  useEffect(() => {
    if (loadsMapReading && available.some(({ id }) => id === initial.measurement)) void load();
  }, [available]);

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

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void load();
  }

  async function load() {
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

  const model = projection?.model;
  // The map puts a ring on each charted device. A pending or failed load keeps the last rings.
  useEffect(() => {
    if (model) onChartDevices(chartedDeviceColors(model.rows));
  }, [model, onChartDevices]);
  const chartOverlay = history ? overlayForChart(overlay, history.selection) : null;

  // The chart aggregates the loaded readings again without a read, so the map follows at once.
  function changeStatistic(next: SensorChartStatistic) {
    setStatistic(next);
    if (!shown.current) return;
    shown.current = { ...shown.current, statistic: next };
    onShare(shown.current);
  }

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
          ? `Showing ${focus.title}. ${loadsMapReading ? "The chart loads the measurement that colors the map." : "Load a measurement that these sensors report."}`
          : "Compare readings by public sensor alias and inventory label."}
      </p>
      <form className="sensor-history-controls" onSubmit={submit}>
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
            <PartialWarning label="Partial history" newestTime={model.newestTime} />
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
            <PartialWarning
              label="Partial earlier window"
              newestTime={model.comparison.newestTime}
            />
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
              {chartOverlay ? (
                <>
                  <p className="sensor-history-note">
                    The map colors this window by the{" "}
                    {SENSOR_OVERLAY_STATISTIC_LABELS[chartOverlay.statistic].toLowerCase()} of
                    each device.
                  </p>
                  <SensorOverlayLegend overlay={chartOverlay} />
                </>
              ) : overlay ? (
                <p className="sensor-history-note">
                  The map colors another measurement or window, so the table has no map colors.
                </p>
              ) : null}
              <SensorObservationTable
                caption={`Selected sensor observations · ${model.measurement.unit}`}
                overlay={chartOverlay}
                rows={model.rows}
                statistic={statistic}
              />
              {model.comparison?.rows.length ? (
                <SensorObservationTable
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

/** Name the end of a partial load. The API returns the oldest readings first. */
function PartialWarning({ label, newestTime }: { label: string; newestTime: string | null }) {
  return (
    <p role="status" className="sensor-history-warning">
      {label}: the page limit was reached.{" "}
      {newestTime ? (
        <>
          Readings after <time>{newestTime}</time> are not loaded.{" "}
        </>
      ) : null}
      Choose a shorter window to load all readings.
    </p>
  );
}
