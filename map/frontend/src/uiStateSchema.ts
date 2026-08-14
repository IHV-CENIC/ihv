/** Decode the public map's versioned browser UI-state schema. */

import { isVegetationIndex } from "./mapDatasetMetadata";
import { isRgbRendering } from "./mapRasterRendering";
import type {
  Basemap,
  DatasetGrouping,
  DatasetSort,
  DatasetSortDirection,
  OverlayCardPositions,
  PersistedUiState,
  RgbRendering,
  VegetationIndex,
  Viewport,
} from "./types";

export const UI_STATE_VERSION = 2;

/** Return an empty value that still identifies the current schema. */
export function emptyUiState(): PersistedUiState {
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

/** Decode only fields valid for the current storage schema and domain contracts. */
export function decodeUiState(value: unknown): PersistedUiState {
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
