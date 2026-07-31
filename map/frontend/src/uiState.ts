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
  RgbRendering,
  Sensor,
  VegetationIndex,
  Viewport,
} from "./types";
import { isVegetationIndex } from "./mapDatasetMetadata";
import { featureStateId } from "./mapFeatureState";
import { isRgbRendering } from "./mapRasterRendering";

export const UI_STATE_STORAGE_KEY = "ihv-map-ui-state-v2";
const UI_STATE_VERSION = 2;

function emptyUiState(): PersistedUiState {
  return { version: UI_STATE_VERSION };
}

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function stringArray(value: unknown): string[] | undefined {
  return Array.isArray(value) && value.every((item) => typeof item === "string")
    ? value
    : undefined;
}

function booleanRecord(value: unknown): Record<string, boolean> | undefined {
  if (!record(value) || !Object.values(value).every((item) => typeof item === "boolean")) {
    return undefined;
  }
  return value as Record<string, boolean>;
}

function basemap(value: unknown): Basemap | undefined {
  return value === "street" || value === "topo" || value === "satellite" ? value : undefined;
}

function datasetGrouping(value: unknown): DatasetGrouping | undefined {
  return value === "none" || value === "type" || value === "block" || value === "date"
    ? value
    : undefined;
}

function datasetSort(value: unknown): DatasetSort | undefined {
  return value === "type" || value === "block" || value === "date" ? value : undefined;
}

function datasetSortDirection(value: unknown): DatasetSortDirection | undefined {
  return value === "ascending" || value === "descending" ? value : undefined;
}

function vegetationIndexRecord(value: unknown): Record<string, VegetationIndex> | undefined {
  if (!record(value) || !Object.values(value).every(isVegetationIndex)) return undefined;
  return value as Record<string, VegetationIndex>;
}

function rgbRenderingRecord(value: unknown): Record<string, RgbRendering> | undefined {
  if (!record(value) || !Object.values(value).every(isRgbRendering)) return undefined;
  return value as Record<string, RgbRendering>;
}

function viewport(value: unknown): Viewport | undefined {
  if (!record(value) || !Array.isArray(value.center) || value.center.length !== 2)
    return undefined;
  const [longitude, latitude] = value.center;
  if (
    typeof longitude !== "number" ||
    typeof latitude !== "number" ||
    typeof value.zoom !== "number" ||
    !Number.isFinite(longitude) ||
    !Number.isFinite(latitude) ||
    !Number.isFinite(value.zoom)
  ) {
    return undefined;
  }
  return { center: [longitude, latitude], zoom: value.zoom };
}

function overlayCardPositions(value: unknown): OverlayCardPositions | undefined {
  if (!record(value)) return undefined;
  const next: OverlayCardPositions = {};
  for (const cardId of ["activeLayers"] as const) {
    const position = value[cardId];
    if (
      record(position) &&
      typeof position.x === "number" &&
      typeof position.y === "number" &&
      Number.isFinite(position.x) &&
      Number.isFinite(position.y)
    ) {
      next[cardId] = { x: position.x, y: position.y };
    }
  }
  return Object.keys(next).length ? next : undefined;
}

function parsedUiState(value: unknown): PersistedUiState {
  if (!record(value) || value.version !== UI_STATE_VERSION) return emptyUiState();
  const next = emptyUiState();
  const disclosures = booleanRecord(value.disclosures);
  const savedBasemap = basemap(value.basemap);
  const savedImageryGrouping = datasetGrouping(value.imageryGrouping);
  const savedImagerySort = datasetSort(value.imagerySort);
  const savedImagerySortDirection = datasetSortDirection(value.imagerySortDirection);
  const enabledBoundaryIds = stringArray(value.enabledBoundaryIds);
  const enabledDatasetIds = stringArray(value.enabledDatasetIds);
  const enabledSensorIds = stringArray(value.enabledSensorIds);
  const knownBoundaryIds = stringArray(value.knownBoundaryIds);
  const knownDatasetIds = stringArray(value.knownDatasetIds);
  const knownSensorIds = stringArray(value.knownSensorIds);
  const positions = overlayCardPositions(value.overlayCardPositions);
  const orderedDatasetIds = stringArray(value.orderedDatasetIds);
  const rgbRenderings = rgbRenderingRecord(value.rgbRenderingByDatasetId);
  const vegetationIndices = vegetationIndexRecord(value.vegetationIndexByDatasetId);
  const savedViewport = viewport(value.viewport);
  if (savedBasemap) next.basemap = savedBasemap;
  if (savedImageryGrouping) next.imageryGrouping = savedImageryGrouping;
  if (savedImagerySort) next.imagerySort = savedImagerySort;
  if (savedImagerySortDirection) next.imagerySortDirection = savedImagerySortDirection;
  if (disclosures) next.disclosures = disclosures;
  if (enabledBoundaryIds) next.enabledBoundaryIds = enabledBoundaryIds;
  if (enabledDatasetIds) next.enabledDatasetIds = enabledDatasetIds;
  if (enabledSensorIds) next.enabledSensorIds = enabledSensorIds;
  if (knownBoundaryIds) next.knownBoundaryIds = knownBoundaryIds;
  if (knownDatasetIds) next.knownDatasetIds = knownDatasetIds;
  if (knownSensorIds) next.knownSensorIds = knownSensorIds;
  if (positions) next.overlayCardPositions = positions;
  if (orderedDatasetIds) next.orderedDatasetIds = orderedDatasetIds;
  if (rgbRenderings) next.rgbRenderingByDatasetId = rgbRenderings;
  if (typeof value.selectedDate === "string" || value.selectedDate === null) {
    next.selectedDate = value.selectedDate;
  }
  if (typeof value.sensorsVisible === "boolean") next.sensorsVisible = value.sensorsVisible;
  if (vegetationIndices) next.vegetationIndexByDatasetId = vegetationIndices;
  if (savedViewport) next.viewport = savedViewport;
  return next;
}

export function loadPersistedUiState(): PersistedUiState {
  try {
    const serialized = window.localStorage.getItem(UI_STATE_STORAGE_KEY);
    if (!serialized) return emptyUiState();
    return parsedUiState(JSON.parse(serialized));
  } catch {
    return emptyUiState();
  }
}

export function restoreEnabledFeatures<T extends { enabled: boolean; feature: MapFeature }>(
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

export function restoreDatasetOrder(datasets: Dataset[], orderedIds: unknown): Dataset[] {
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

export function restoreVegetationIndices(
  datasets: Dataset[],
  vegetationIndexByDatasetId: unknown,
): Dataset[] {
  if (!record(vegetationIndexByDatasetId)) return datasets;
  return datasets.map((dataset) => {
    const stored = vegetationIndexByDatasetId[featureStateId(dataset.feature) || ""];
    if (dataset.kind !== "multispectral" || !isVegetationIndex(stored)) return dataset;
    return { ...dataset, vegetationIndex: stored };
  });
}

/** Restore RGB/VARI settings only for current RGB orthomosaics that expose that choice. */
export function restoreRgbRenderings(
  datasets: Dataset[],
  rgbRenderingByDatasetId: unknown,
): Dataset[] {
  if (!record(rgbRenderingByDatasetId)) return datasets;
  return datasets.map((dataset) => {
    const stored = rgbRenderingByDatasetId[featureStateId(dataset.feature) || ""];
    if (!dataset.supportsRgbVari || !isRgbRendering(stored)) return dataset;
    return { ...dataset, rgbRendering: stored };
  });
}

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

export function persistUiState({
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
  sensorsVisible,
  viewport,
}: {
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
  sensorsVisible?: boolean;
  viewport?: Viewport;
}): void {
  try {
    const current = loadPersistedUiState();
    const next: PersistedUiState = { ...current, disclosures, version: UI_STATE_VERSION };
    if (basemap) next.basemap = basemap;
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
    window.localStorage.setItem(UI_STATE_STORAGE_KEY, JSON.stringify(next));
  } catch {
    // Browser privacy settings can disable local storage without affecting map interaction.
  }
}
