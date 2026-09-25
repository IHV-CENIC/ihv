/** Assemble current-schema UI-state snapshots from loaded public-map slices. */

import { featureStateId } from "./mapFeatureState";
import type {
  Basemap,
  Boundary,
  Dataset,
  DatasetGrouping,
  DatasetSort,
  DatasetSortDirection,
  MapFeature,
  OverlayCardPositions,
  PersistedUiState,
  Sensor,
  SensorGrouping,
  Viewport,
} from "./types";
import { UI_STATE_VERSION } from "./uiStateSchema";

export type UiStateSnapshotInput = {
  basemap?: Basemap;
  boundaries?: Boundary[];
  datasets?: Dataset[];
  disclosures: Record<string, boolean>;
  imageryGrouping?: DatasetGrouping;
  imagerySort?: DatasetSort;
  imagerySortDirection?: DatasetSortDirection;
  overlayCardPositions?: OverlayCardPositions;
  selectedDate?: string | null;
  sensors?: Sensor[];
  sensorGrouping?: SensorGrouping;
  sensorsVisible?: boolean;
  viewport?: Viewport;
};

function selectedFeatureIds(
  items: Array<{ enabled: boolean; feature: MapFeature }>,
): string[] {
  return items.flatMap((item) =>
    item.enabled && featureStateId(item.feature) ? [featureStateId(item.feature)!] : [],
  );
}

function featureIds(items: Array<{ feature: MapFeature }>): string[] {
  return items.flatMap(({ feature }) =>
    featureStateId(feature) ? [featureStateId(feature)!] : [],
  );
}

/** Merge loaded map slices into one current-schema browser-state snapshot. */
export function buildUiStateSnapshot(
  current: PersistedUiState,
  {
    basemap,
    boundaries,
    datasets,
    disclosures,
    imageryGrouping,
    imagerySort,
    imagerySortDirection,
    overlayCardPositions,
    selectedDate,
    sensors,
    sensorGrouping,
    sensorsVisible,
    viewport,
  }: UiStateSnapshotInput,
): PersistedUiState {
  const next: PersistedUiState = { ...current, disclosures, version: UI_STATE_VERSION };
  if (basemap) next.basemap = basemap;
  if (sensorGrouping) next.sensorGrouping = sensorGrouping;
  if (imageryGrouping) next.imageryGrouping = imageryGrouping;
  if (imagerySort) next.imagerySort = imagerySort;
  if (imagerySortDirection) next.imagerySortDirection = imagerySortDirection;
  if (overlayCardPositions) next.overlayCardPositions = overlayCardPositions;
  if (datasets) {
    next.enabledDatasetIds = selectedFeatureIds(datasets);
    next.knownDatasetIds = featureIds(datasets);
    next.orderedDatasetIds = featureIds(datasets);
    next.vegetationIndexByDatasetId = Object.fromEntries(
      datasets.flatMap(({ feature, vegetationIndex }) => {
        const id = featureStateId(feature);
        return id && vegetationIndex ? [[id, vegetationIndex]] : [];
      }),
    );
    next.rgbRenderingByDatasetId = Object.fromEntries(
      datasets.flatMap(({ feature, rgbRendering, supportsRgbVari }) => {
        const id = featureStateId(feature);
        return id && supportsRgbVari && rgbRendering ? [[id, rgbRendering]] : [];
      }),
    );
    next.rasterViewByDatasetId = Object.fromEntries(
      datasets.flatMap(({ feature, rasterViewId }) => {
        const id = featureStateId(feature);
        return id && rasterViewId !== "all" ? [[id, rasterViewId]] : [];
      }),
    );
    next.selectedDate = selectedDate || null;
  }
  if (boundaries) {
    next.enabledBoundaryIds = selectedFeatureIds(boundaries);
    next.knownBoundaryIds = featureIds(boundaries);
  }
  if (sensors) {
    next.enabledSensorIds = selectedFeatureIds(sensors);
    next.knownSensorIds = featureIds(sensors);
    next.sensorsVisible = sensorsVisible ?? true;
  }
  if (viewport) next.viewport = viewport;
  return next;
}
