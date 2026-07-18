/** Reorder catalog datasets while preserving their full persisted collection. */

import type { Dataset } from "./types";

/** Move one dataset before or after another, or return null when the collection cannot change. */
export function reorderedDatasetItems(
  datasets: Dataset[],
  draggedLayerId: string,
  targetLayerId: string,
  placeAfter: boolean,
): Dataset[] | null {
  const ordered = [...datasets];
  const draggedIndex = ordered.findIndex(({ layerId }) => layerId === draggedLayerId);
  const targetIndex = ordered.findIndex(({ layerId }) => layerId === targetLayerId);
  if (draggedIndex < 0 || targetIndex < 0 || draggedIndex === targetIndex) return null;
  const [draggedDataset] = ordered.splice(draggedIndex, 1);
  const currentTargetIndex = ordered.findIndex(({ layerId }) => layerId === targetLayerId);
  ordered.splice(currentTargetIndex + (placeAfter ? 1 : 0), 0, draggedDataset);
  return ordered;
}
