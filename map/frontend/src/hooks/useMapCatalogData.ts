/** Load and normalize the public catalog, boundary, and sensor sources for the map UI. */

import { useEffect, useState } from "react";

import { displayBoundaryFeatures } from "../mapBoundaryPresentation";
import {
  BOUNDARY_GEOJSON_URL,
  SENSOR_GEOJSON_URL,
  STAC_SEARCH_URL,
  datasetDate,
  datasetKind,
  findRasterAsset,
  safeLayerId,
  sensorName,
  tileUrl,
  usesVegetationScale,
  vegetationIndexFromFeature,
} from "../mapUtils";
import type { Boundary, Dataset, MapFeature, PersistedUiState, Sensor } from "../types";
import {
  restoreDatasetOrder,
  restoreEnabledFeatures,
  restoreVegetationIndices,
} from "../uiState";

export type MapServiceStatus = { message: string; state: "ready" | "error" };

/** Own the independent public-source requests and their persisted selection restoration. */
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
      const errors: string[] = [];
      const [datasetResult, boundaryResult, sensorResult] = await Promise.allSettled([
        fetch(STAC_SEARCH_URL, {
          credentials: "omit",
          method: "POST",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({ limit: 100 }),
        }).then(async (response) => {
          if (!response.ok) throw new Error(`STAC search returned HTTP ${response.status}`);
          return response.json();
        }),
        fetch(BOUNDARY_GEOJSON_URL, { credentials: "omit" }).then(async (response) => {
          if (!response.ok) throw new Error(`Boundary layer returned HTTP ${response.status}`);
          return response.json();
        }),
        fetch(SENSOR_GEOJSON_URL, { credentials: "omit" }).then(async (response) => {
          if (!response.ok) throw new Error(`Sensor layer returned HTTP ${response.status}`);
          return response.json();
        }),
      ]);
      if (cancelled) return;

      if (datasetResult.status === "fulfilled") {
        const features = Array.isArray(datasetResult.value.features)
          ? datasetResult.value.features
          : [];
        const next = features.flatMap((feature: MapFeature) => {
          const asset = findRasterAsset(feature);
          if (!asset) return [];
          const kind = datasetKind(feature);
          const vegetationIndex =
            kind === "multispectral" ? "ndvi" : vegetationIndexFromFeature(feature);
          return [
            {
              asset,
              date: datasetDate(feature),
              enabled: true,
              feature,
              kind,
              layerId: safeLayerId(feature.id),
              tileUrl: tileUrl(asset, kind, vegetationIndex),
              usesVegetationScale: usesVegetationScale(asset, kind),
              vegetationIndex,
            } satisfies Dataset,
          ];
        });
        const restored = restoreVegetationIndices(
          restoreDatasetOrder(
            restoreEnabledFeatures(
              next,
              initialUiState.enabledDatasetIds,
              initialUiState.knownDatasetIds,
            ),
            initialUiState.orderedDatasetIds,
          ),
          initialUiState.vegetationIndexByDatasetId,
        ).map((dataset) => ({
          ...dataset,
          tileUrl: tileUrl(dataset.asset, dataset.kind, dataset.vegetationIndex),
        }));
        setAvailableDates(
          new Set(restored.flatMap((dataset) => (dataset.date ? [dataset.date] : []))),
        );
        setDatasets(restored);
        setDatasetsLoaded(true);
      } else {
        errors.push(datasetResult.reason.message);
      }

      if (
        boundaryResult.status === "fulfilled" &&
        Array.isArray(boundaryResult.value.features)
      ) {
        const next = displayBoundaryFeatures(boundaryResult.value.features)
          .map((feature: MapFeature) => ({ feature, enabled: true }))
          .sort((left: Boundary, right: Boundary) =>
            String(left.feature.properties?.boundary_name).localeCompare(
              String(right.feature.properties?.boundary_name),
              undefined,
              { numeric: true },
            ),
          );
        setBoundaries(
          restoreEnabledFeatures(
            next,
            initialUiState.enabledBoundaryIds,
            initialUiState.knownBoundaryIds,
          ),
        );
        setBoundariesLoaded(true);
      } else if (boundaryResult.status === "rejected") {
        errors.push(boundaryResult.reason.message);
      }

      if (sensorResult.status === "fulfilled" && Array.isArray(sensorResult.value.features)) {
        const next = sensorResult.value.features
          .map((feature: MapFeature) => ({ feature, enabled: true }))
          .sort((left: Sensor, right: Sensor) =>
            sensorName(left.feature).localeCompare(sensorName(right.feature), undefined, {
              numeric: true,
            }),
          );
        setSensors(
          restoreEnabledFeatures(
            next,
            initialUiState.enabledSensorIds,
            initialUiState.knownSensorIds,
          ),
        );
        setSensorsLoaded(true);
      } else if (sensorResult.status === "rejected") {
        errors.push(sensorResult.reason.message);
      }

      if (errors.length) {
        setStatus({ message: `Map layer warning: ${errors.join("; ")}`, state: "error" });
      } else {
        const rasterCount =
          datasetResult.status === "fulfilled" ? datasetResult.value.features.length : 0;
        const boundaryCount =
          boundaryResult.status === "fulfilled" ? boundaryResult.value.features.length : 0;
        const sensorCount =
          sensorResult.status === "fulfilled" ? sensorResult.value.features.length : 0;
        setStatus({
          message: `${rasterCount} published raster layer${rasterCount === 1 ? "" : "s"}, ${boundaryCount} vineyard boundaries, and ${sensorCount} sensor points ready.`,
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
