/** Normalize public map payloads and restore compatible persisted layer preferences. */

import { displayBoundaryFeatures } from "../mapBoundaryPresentation";
import {
  datasetDate,
  datasetKind,
  findRasterAsset,
  isTinyOrthomosaicCog,
  supportsRgbVari,
  vegetationIndexFromFeature,
} from "../mapDatasetMetadata";
import { safeLayerId } from "../mapFeatureState";
import { tileUrl, usesVegetationScale } from "../mapRasterRendering";
import { sensorName } from "../mapSensorPresentation";
import type { Boundary, Dataset, MapFeature, PersistedUiState, Sensor } from "../types";
import {
  restoreDatasetOrder,
  restoreEnabledFeatures,
  restoreRgbRenderings,
  restoreVegetationIndices,
} from "../uiState";
import type { MapSourcePayload } from "./mapCatalogRequests";

/** Return whether a source payload has the public feature-collection shape. */
export function hasSourceFeatures(payload: MapSourcePayload): boolean {
  return Array.isArray(payload.features);
}

/** Return source features when the public payload has the expected collection shape. */
export function sourceFeatures(payload: MapSourcePayload): MapFeature[] {
  return hasSourceFeatures(payload) ? (payload.features as MapFeature[]) : [];
}

/**
 * Build raster records and restore compatible selection, draw order, and vegetation view.
 */
export function buildMapDatasets(
  payload: MapSourcePayload,
  initialUiState: PersistedUiState,
): Dataset[] {
  const datasets = sourceFeatures(payload).flatMap((feature) => {
    const asset = findRasterAsset(feature);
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
        supportsRgbVari: supportsVari,
        tileUrl: tileUrl(asset, kind, vegetationIndex, rgbRendering),
        usesVegetationScale: usesVegetationScale(asset, kind, rgbRendering),
        vegetationIndex,
      } satisfies Dataset,
    ];
  });
  return restoreRgbRenderings(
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
