/** Load one public measurement for the shared window and project it onto the map sensor markers. */

import { useEffect, useMemo, useState } from "react";

import { sensorDeviceName } from "../mapSensorPresentation";
import { sensorHistoryClient } from "../sensorHistory";
import {
  MAX_INTERVAL_SECONDS,
  type SensorHistory,
  type SensorIdentity,
} from "../sensorHistoryContract";
import { sensorOverlayBlocks, sensorOverlayModel } from "../sensorOverlay";
import { defaultSensorWindow, type SensorOverlaySelection } from "../sensorView";
import type { Sensor } from "../types";

/** The overlay, its block summaries, and its load state for the map and the panel. */
export type SensorOverlayState = ReturnType<typeof useSensorOverlay>;

/**
 * Read the selected measurement once per selection or reload, then color every map sensor.
 *
 * The color domain uses all map sensors, so it stays the same when a person hides some.
 */
export function useSensorOverlay(
  selection: SensorOverlaySelection | null,
  sensors: readonly Sensor[],
) {
  const [attempt, setAttempt] = useState(0);
  // Results carry their request key, so a new selection never shows another measurement.
  const [result, setResult] = useState<{
    key: string;
    loaded: { history: SensorHistory; identities: ReadonlyMap<string, SensorIdentity> } | null;
    error: string;
  } | null>(null);
  const measurement = selection?.measurement ?? null;
  const fixedWindow = selection?.window ?? null;
  const key = `${measurement}:${fixedWindow?.start}:${fixedWindow?.stop}:${attempt}`;

  useEffect(() => {
    if (!measurement) return;
    const controller = new AbortController();
    const span = fixedWindow ?? defaultSensorWindow(Date.now());
    // Each device needs one value for the whole window, so read the longest interval. After
    // the chart reads this window at a shorter interval, the cache answers this read.
    sensorHistoryClient
      .summaries(
        {
          measurement,
          start: new Date(span.start).toISOString(),
          stop: new Date(span.stop).toISOString(),
        },
        MAX_INTERVAL_SECONDS,
        controller.signal,
      )
      .then(async (history) => {
        // The read already holds the sensor list, so this call makes no request.
        const identities = await sensorHistoryClient.sensorList(controller.signal);
        setResult({ key, loaded: { history, identities }, error: "" });
      })
      .catch((failure) => {
        if (controller.signal.aborted) return;
        const error = failure instanceof Error ? failure.message : "";
        setResult({ key, loaded: null, error: error || "Sensor readings are unavailable." });
      });
    return () => controller.abort();
    // The key holds the measurement and both window ends. A new window object with the same
    // ends, or a statistic change, makes no read.
  }, [key]);

  const devices = useMemo(
    () => sensors.map(({ feature }) => sensorDeviceName(feature)).filter(Boolean),
    [sensors],
  );
  const current = measurement && result?.key === key ? result : null;
  const statistic = selection?.statistic ?? null;
  const projection = useMemo(() => {
    if (!current?.loaded || !statistic) return { overlay: null, error: current?.error ?? "" };
    const { history, identities } = current.loaded;
    try {
      return {
        overlay: sensorOverlayModel(history, statistic, devices, identities),
        error: "",
      };
    } catch (failure) {
      const error = failure instanceof Error ? failure.message : "";
      return { overlay: null, error: error || "The map cannot use these readings." };
    }
  }, [current, statistic, devices]);

  // Block summaries use all map sensors, like the marker scale, so hiding sensors keeps them.
  const blocks = useMemo(
    () =>
      projection.overlay &&
      sensorOverlayBlocks(
        projection.overlay,
        sensors.map(({ feature }) => feature),
      ),
    [projection.overlay, sensors],
  );

  return {
    ...projection,
    blocks,
    loading: Boolean(measurement) && !current,
    reload: () => setAttempt((value) => value + 1),
  };
}
