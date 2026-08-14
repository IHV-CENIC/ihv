/** Load and persist the public map's versioned browser UI state. */

import type { PersistedUiState } from "./types";
import { decodeUiState, emptyUiState } from "./uiStateSchema";
import { buildUiStateSnapshot, type UiStateSnapshotInput } from "./uiStateSnapshot";

const UI_STATE_STORAGE_KEY = "ihv-map-ui-state-v2";

/** Load current-schema browser state, returning an empty state when storage is unavailable. */
export function loadPersistedUiState(): PersistedUiState {
  try {
    const serialized = window.localStorage.getItem(UI_STATE_STORAGE_KEY);
    if (!serialized) return emptyUiState();
    return decodeUiState(JSON.parse(serialized));
  } catch {
    return emptyUiState();
  }
}

/** Merge loaded map slices and persist one current-schema browser-state snapshot. */
export function persistUiState(input: UiStateSnapshotInput): void {
  try {
    const next = buildUiStateSnapshot(loadPersistedUiState(), input);
    window.localStorage.setItem(UI_STATE_STORAGE_KEY, JSON.stringify(next));
  } catch {
    // Browser privacy settings can disable local storage without affecting map interaction.
  }
}
