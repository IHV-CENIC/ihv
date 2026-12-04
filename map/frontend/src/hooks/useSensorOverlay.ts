/** Load one public measurement for the last day and project it onto the map sensor markers. */

import { useEffect, useMemo, useState } from "react";

import { sensorDeviceName } from "../mapSensorPresentation";
import { sensorHistoryClient } from "../sensorHistory";
import type { SensorHistory, SensorIdentity } from "../sensorHistoryContract";
import {
  sensorOverlayBlocks,
  sensorOverlayModel,
  type SensorOverlayStatistic,
} from "../sensorOverlay";
import type { Sensor } from "../types";

export type SensorOverlaySelection = {
  measurement: string;
  statistic: SensorOverlayStatistic;
};

/** The overlay, its block summaries, and its load state for the map and the panel. */
export type SensorOverlayState = ReturnType<typeof useSensorOverlay>;

/** Hours of readings that the marker colors summarize. */
export const SENSOR_OVERLAY_HOURS = 24;
const HOUR = 60 * 60 * 1000;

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
  const key = `${measurement}:${attempt}`;

  useEffect(() => {
    if (!measurement) return;
    const controller = new AbortController();
    const stop = Math.floor(Date.now() / 60_000) * 60_000;
    sensorHistoryClient
      .read(
        {
          measurement,
          start: new Date(stop - SENSOR_OVERLAY_HOURS * HOUR).toISOString(),
          stop: new Date(stop).toISOString(),
        },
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
  }, [key, measurement]);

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
