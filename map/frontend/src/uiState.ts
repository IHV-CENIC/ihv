import type {
  Boundary,
  Dataset,
  MapFeature,
  OverlayCardPositions,
  PersistedUiState,
  Sensor,
  Viewport,
} from "./types";
import { featureStateId } from "./mapUtils";

export const UI_STATE_STORAGE_KEY = "ihv-map-ui-state-v1";

export function loadPersistedUiState(): PersistedUiState {
  try {
    const serialized = window.localStorage.getItem(UI_STATE_STORAGE_KEY);
    if (!serialized) return { version: 1 };
    const parsed = JSON.parse(serialized) as PersistedUiState;
    return parsed?.version === 1 ? parsed : { version: 1 };
  } catch {
    return { version: 1 };
  }
}

export function restoreEnabledFeatures<T extends { enabled: boolean; feature: MapFeature }>(
  items: T[],
  selectedIds: string[] | undefined,
): T[] {
  if (!selectedIds) return items;
  const selected = new Set(selectedIds.map(String));
  return items.map((item) => {
    const id = featureStateId(item.feature);
    return { ...item, enabled: id !== null && selected.has(id) };
  });
}

export function restoreDatasetOrder(
  datasets: Dataset[],
  orderedIds: string[] | undefined,
): Dataset[] {
  if (!orderedIds) return datasets;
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

function selectedFeatureIds(
  items: Array<{ enabled: boolean; feature: MapFeature }>,
): string[] {
  return items.flatMap((item) =>
    item.enabled && featureStateId(item.feature) ? [featureStateId(item.feature)!] : [],
  );
}

export function persistUiState({
  boundaries,
  datasets,
  disclosures,
  overlayCardPositions,
  selectedDate,
  sensors,
  sensorsVisible,
  viewport,
}: {
  boundaries?: Boundary[];
  datasets?: Dataset[];
  disclosures: Record<string, boolean>;
  overlayCardPositions?: OverlayCardPositions;
  selectedDate?: string | null;
  sensors?: Sensor[];
  sensorsVisible?: boolean;
  viewport?: Viewport;
}): void {
  try {
    const current = loadPersistedUiState();
    const next: PersistedUiState = { ...current, disclosures, version: 1 };
    if (overlayCardPositions) next.overlayCardPositions = overlayCardPositions;
    if (datasets) {
      next.enabledDatasetIds = selectedFeatureIds(datasets);
      next.orderedDatasetIds = datasets.flatMap(({ feature }) =>
        featureStateId(feature) ? [featureStateId(feature)!] : [],
      );
      next.selectedDate = selectedDate || null;
    }
    if (boundaries) next.enabledBoundaryIds = selectedFeatureIds(boundaries);
    if (sensors) {
      next.enabledSensorIds = selectedFeatureIds(sensors);
      next.sensorsVisible = sensorsVisible ?? true;
    }
    if (viewport) next.viewport = viewport;
    window.localStorage.setItem(UI_STATE_STORAGE_KEY, JSON.stringify(next));
  } catch {
    // Browser privacy settings can disable local storage without affecting map interaction.
  }
}
