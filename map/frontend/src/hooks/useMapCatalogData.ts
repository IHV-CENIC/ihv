/** Coordinate public-source lifecycle state for the map UI. */

import { useEffect, useState } from "react";

import {
  buildMapBoundaries,
  buildMapDatasets,
  buildMapSensors,
  hasSourceFeatures,
  sourceFeatures,
} from "../catalog/mapCatalogRecords";
import { fetchMapCatalogSources } from "../catalog/mapCatalogRequests";
import type { Boundary, Dataset, PersistedUiState, Sensor } from "../types";

export type MapServiceStatus = { message: string; state: "ready" | "error" };

/**
 * Own React lifecycle state while focused catalog modules request and normalize source data.
 */
export function useMapCatalogData(initialUiState: PersistedUiState) {
  const [status, setStatus] = useState<MapServiceStatus>({
    message: "Connecting to the map services…",
    state: "ready",
  });
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [boundaries, setBoundaries] = useState<Boundary[]>([]);
  const [sensors, setSensors] = useState<Sensor[]>([]);
  const [datasetsLoaded, setDatasetsLoaded] = useState(false);
  const [boundariesLoaded, setBoundariesLoaded] = useState(false);
  const [sensorsLoaded, setSensorsLoaded] = useState(false);
  const [availableDates, setAvailableDates] = useState<Set<string>>(new Set());

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      const { boundaries: boundaryResult, datasets: datasetResult, sensors: sensorResult } =
        await fetchMapCatalogSources();
      if (cancelled) return;

      if (datasetResult.status === "fulfilled") {
        const restored = buildMapDatasets(datasetResult.value, initialUiState);
        setAvailableDates(
          new Set(restored.flatMap((dataset) => (dataset.date ? [dataset.date] : []))),
        );
        setDatasets(restored);
        setDatasetsLoaded(true);
      }

      if (boundaryResult.status === "fulfilled" && hasSourceFeatures(boundaryResult.value)) {
        setBoundaries(buildMapBoundaries(boundaryResult.value, initialUiState));
        setBoundariesLoaded(true);
      }

      if (sensorResult.status === "fulfilled" && hasSourceFeatures(sensorResult.value)) {
        setSensors(buildMapSensors(sensorResult.value, initialUiState));
        setSensorsLoaded(true);
      }

      const errors = [datasetResult, boundaryResult, sensorResult].flatMap((result) =>
        result.status === "rejected" ? [String(result.reason?.message || result.reason)] : [],
      );
      if (errors.length) {
        setStatus({ message: `Map layer warning: ${errors.join("; ")}`, state: "error" });
      } else {
        const rasterCount =
          datasetResult.status === "fulfilled"
            ? sourceFeatures(datasetResult.value).length
            : 0;
        const boundaryCount =
          boundaryResult.status === "fulfilled"
            ? sourceFeatures(boundaryResult.value).length
            : 0;
        const sensorCount =
          sensorResult.status === "fulfilled" ? sourceFeatures(sensorResult.value).length : 0;
        setStatus({
          message:
            `${rasterCount} published raster layer${rasterCount === 1 ? "" : "s"}, ` +
            `${boundaryCount} vineyard boundaries, and ${sensorCount} sensor points ready.`,
          state: "ready",
        });
      }
    };
    void load();
    return () => {
      cancelled = true;
    };
  }, [initialUiState]);

  return {
    availableDates,
    boundaries,
    boundariesLoaded,
    datasets,
    datasetsLoaded,
    sensors,
    sensorsLoaded,
    setBoundaries,
    setDatasets,
    setSensors,
    status,
  };
}
