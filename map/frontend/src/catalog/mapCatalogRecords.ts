/** Normalize public map payloads and restore compatible persisted layer preferences. */

import { displayBoundaryFeatures } from "../mapBoundaryPresentation";
import {
  datasetDate,
  datasetKind,
  datasetRasterViews,
  findRasterAsset,
  isVegetationIndex,
  isTinyOrthomosaicCog,
  supportsRgbVari,
  vegetationIndexFromFeature,
} from "../mapDatasetMetadata";
import { featureStateId, safeLayerId } from "../mapFeatureState";
import { isRgbRendering, tileUrl, usesVegetationScale } from "../mapRasterRendering";
import { sensorName } from "../mapSensorPresentation";
import type { Boundary, Dataset, MapFeature, PersistedUiState, Sensor } from "../types";
import type { MapSourcePayload } from "./mapCatalogRequests";

/** Return whether a source payload has the public feature-collection shape. */
export function hasSourceFeatures(payload: MapSourcePayload): boolean {
  return Array.isArray(payload.features);
}

/** Return source features when the public payload has the expected collection shape. */
export function sourceFeatures(payload: MapSourcePayload): MapFeature[] {
  return hasSourceFeatures(payload) ? (payload.features as MapFeature[]) : [];
}

function storedRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** Restore feature selection only when the saved catalog overlaps the current catalog. */
function restoreEnabledFeatures<T extends { enabled: boolean; feature: MapFeature }>(
  items: T[],
  selectedIds: unknown,
  knownIds: unknown,
): T[] {
  if (!Array.isArray(selectedIds) || !selectedIds.every((id) => typeof id === "string")) {
    return items;
  }
  if (
    Array.isArray(knownIds) &&
    knownIds.length > 0 &&
    knownIds.every((id) => typeof id === "string") &&
    !knownIds.some((id) => items.some((item) => featureStateId(item.feature) === id))
  ) {
    return items;
  }
  const selected = new Set(selectedIds.map(String));
  return items.map((item) => {
    const id = featureStateId(item.feature);
    return { ...item, enabled: id !== null && selected.has(id) };
  });
}

/** Restore saved dataset order while leaving newly published datasets at the end. */
function restoreDatasetOrder(datasets: Dataset[], orderedIds: unknown): Dataset[] {
  if (!Array.isArray(orderedIds) || !orderedIds.every((id) => typeof id === "string")) {
    return datasets;
  }
  const positions = new Map(orderedIds.map((id, index) => [String(id), index]));
  return [...datasets].sort((left, right) => {
    const leftPosition = positions.get(featureStateId(left.feature) || "");
    const rightPosition = positions.get(featureStateId(right.feature) || "");
    if (leftPosition === undefined && rightPosition === undefined) return 0;
    if (leftPosition === undefined) return 1;
    if (rightPosition === undefined) return -1;
    return leftPosition - rightPosition;
  });
}

/** Restore valid vegetation indices only on current multispectral datasets. */
function restoreVegetationIndices(
  datasets: Dataset[],
  vegetationIndexByDatasetId: unknown,
): Dataset[] {
  if (!storedRecord(vegetationIndexByDatasetId)) return datasets;
  return datasets.map((dataset) => {
    const stored = vegetationIndexByDatasetId[featureStateId(dataset.feature) || ""];
    if (dataset.kind !== "multispectral" || !isVegetationIndex(stored)) return dataset;
    return { ...dataset, vegetationIndex: stored };
  });
}

/** Restore RGB/VARI settings only on current orthomosaics that expose that choice. */
function restoreRgbRenderings(
  datasets: Dataset[],
  rgbRenderingByDatasetId: unknown,
): Dataset[] {
  if (!storedRecord(rgbRenderingByDatasetId)) return datasets;
  return datasets.map((dataset) => {
    const stored = rgbRenderingByDatasetId[featureStateId(dataset.feature) || ""];
    if (!dataset.supportsRgbVari || !isRgbRendering(stored)) return dataset;
    return { ...dataset, rgbRendering: stored };
  });
}

/** Restore a clip only when the current STAC item still publishes that view. */
function restoreRasterViews(datasets: Dataset[], savedViews: unknown): Dataset[] {
  if (!storedRecord(savedViews)) return datasets;
  return datasets.map((dataset) => {
    const selected = savedViews[featureStateId(dataset.feature) || ""];
    const view = dataset.rasterViews.find(({ id }) => id === selected);
    return view ? { ...dataset, asset: view.asset, rasterViewId: view.id } : dataset;
  });
}

/**
 * Build raster records and restore compatible selection, draw order, and vegetation view.
 */
export function buildMapDatasets(
  payload: MapSourcePayload,
  initialUiState: PersistedUiState,
): Dataset[] {
  const datasets = sourceFeatures(payload).flatMap((feature) => {
    const rasterViews = datasetRasterViews(feature);
    const asset = rasterViews[0]?.asset || findRasterAsset(feature);
    if (!asset || isTinyOrthomosaicCog(feature, asset)) return [];
    const kind = datasetKind(feature);
    const vegetationIndex =
      kind === "multispectral" ? "ndvi" : vegetationIndexFromFeature(feature);
    const supportsVari = supportsRgbVari(feature, asset);
    const rgbRendering = supportsVari ? "rgb" : null;
    return [
      {
        asset,
        date: datasetDate(feature),
        enabled: true,
        feature,
        kind,
        layerId: safeLayerId(feature.id),
        rgbRendering,
        rasterViewId: "all",
        rasterViews,
        supportsRgbVari: supportsVari,
        tileUrl: tileUrl(asset, kind, vegetationIndex, rgbRendering),
        usesVegetationScale: usesVegetationScale(asset, kind, rgbRendering),
        vegetationIndex,
      } satisfies Dataset,
    ];
  });
  return restoreRasterViews(
    restoreRgbRenderings(
      restoreVegetationIndices(
        restoreDatasetOrder(
          restoreEnabledFeatures(
            datasets,
            initialUiState.enabledDatasetIds,
            initialUiState.knownDatasetIds,
          ),
          initialUiState.orderedDatasetIds,
        ),
        initialUiState.vegetationIndexByDatasetId,
      ),
      initialUiState.rgbRenderingByDatasetId,
    ),
    initialUiState.rasterViewByDatasetId,
  ).map((dataset) => ({
    ...dataset,
    tileUrl: tileUrl(
      dataset.asset,
      dataset.kind,
      dataset.vegetationIndex,
      dataset.rgbRendering,
    ),
    usesVegetationScale: usesVegetationScale(
      dataset.asset,
      dataset.kind,
      dataset.rgbRendering,
    ),
  }));
}

/** Build display-ready boundary records and restore their compatible selection. */
export function buildMapBoundaries(
  payload: MapSourcePayload,
  initialUiState: PersistedUiState,
): Boundary[] {
  const boundaries = displayBoundaryFeatures(sourceFeatures(payload))
    .map((feature: MapFeature) => ({ feature, enabled: true }))
    .sort((left: Boundary, right: Boundary) =>
      String(left.feature.properties?.boundary_name).localeCompare(
        String(right.feature.properties?.boundary_name),
        undefined,
        { numeric: true },
      ),
    );
  return restoreEnabledFeatures(
    boundaries,
    initialUiState.enabledBoundaryIds,
    initialUiState.knownBoundaryIds,
  );
}

/** Build display-ready sensor records and restore their compatible selection. */
export function buildMapSensors(
  payload: MapSourcePayload,
  initialUiState: PersistedUiState,
): Sensor[] {
  const sensors = sourceFeatures(payload)
    .map((feature) => ({ feature, enabled: true }))
    .sort((left: Sensor, right: Sensor) =>
      sensorName(left.feature).localeCompare(sensorName(right.feature), undefined, {
        numeric: true,
      }),
    );
  return restoreEnabledFeatures(
    sensors,
    initialUiState.enabledSensorIds,
    initialUiState.knownSensorIds,
  );
}
