/** Derive the public imagery browser's grouping and stable catalog sort order. */

import { datasetBoundaryLabel, datasetDate, formatDatasetName } from "./mapDatasetMetadata";
import { DATASET_LABELS } from "./mapRasterRendering";
import type { Dataset, DatasetGrouping, DatasetSort, DatasetSortDirection } from "./types";

export const DATASET_GROUPING_OPTIONS: ReadonlyArray<{
  label: string;
  value: DatasetGrouping;
}> = [
  { value: "none", label: "No groups" },
  { value: "type", label: "Type" },
  { value: "block", label: "Boundary" },
  { value: "date", label: "Date" },
];

export const DATASET_SORT_OPTIONS: ReadonlyArray<{
  label: string;
  value: DatasetSort;
}> = [
  { value: "type", label: "Type" },
  { value: "block", label: "Boundary" },
  { value: "date", label: "Date" },
];

export type DatasetBrowserGroup = {
  datasets: Dataset[];
  key: string;
  label: string | null;
};

const collator = new Intl.Collator("en", { numeric: true, sensitivity: "base" });

function typeLabel(dataset: Dataset): string {
  return dataset.kind === "rgb" ? DATASET_LABELS.rgb : DATASET_LABELS.multispectral;
}

function sortValue(dataset: Dataset, sort: DatasetSort): string {
  if (sort === "type") return typeLabel(dataset);
  if (sort === "block") return datasetBoundaryLabel(dataset.feature);
  return dataset.date || "9999-12-31";
}

/** Sort catalog items predictably while retaining readable name and layer-ID tie breakers. */
export function sortedDatasets(
  datasets: Dataset[],
  sort: DatasetSort,
  direction: DatasetSortDirection = "ascending",
): Dataset[] {
  const multiplier = direction === "descending" ? -1 : 1;
  return [...datasets].sort((left, right) => {
    const comparison =
      collator.compare(sortValue(left, sort), sortValue(right, sort)) ||
      collator.compare(formatDatasetName(left.feature), formatDatasetName(right.feature)) ||
      collator.compare(left.layerId, right.layerId);
    return comparison * multiplier;
  });
}

function groupDefinition(dataset: Dataset, grouping: Exclude<DatasetGrouping, "none">) {
  if (grouping === "type") {
    const label = typeLabel(dataset);
    return { key: `type:${label.toLowerCase()}`, label };
  }
  if (grouping === "block") {
    const block = datasetBoundaryLabel(dataset.feature);
    return { key: `block:${block}`, label: block };
  }
  const date = datasetDate(dataset.feature) || "Date unknown";
  return { key: `date:${date}`, label: date === "Date unknown" ? date : `Captured ${date}` };
}

function compareBrowserGroups(
  left: DatasetBrowserGroup,
  right: DatasetBrowserGroup,
  grouping: Exclude<DatasetGrouping, "none">,
  direction: DatasetSortDirection,
): number {
  let comparison: number;
  if (grouping === "type") {
    const typeOrder = (group: DatasetBrowserGroup) => (group.key === "type:rgb" ? 0 : 1);
    comparison = typeOrder(left) - typeOrder(right);
  } else {
    comparison = collator.compare(left.label || "", right.label || "");
  }
  return direction === "descending" ? -comparison : comparison;
}

/** Group a sorted catalog list for the imagery chooser without changing map draw order. */
export function browserDatasetGroups(
  datasets: Dataset[],
  grouping: DatasetGrouping,
  sort: DatasetSort,
  direction: DatasetSortDirection = "ascending",
): DatasetBrowserGroup[] {
  const sorted = sortedDatasets(datasets, sort, direction);
  if (grouping === "none") return [{ key: "all", label: null, datasets: sorted }];

  const groups = new Map<string, DatasetBrowserGroup>();
  for (const dataset of sorted) {
    const { key, label } = groupDefinition(dataset, grouping);
    const group = groups.get(key) || { key, label, datasets: [] };
    group.datasets.push(dataset);
    groups.set(key, group);
  }
  return [...groups.values()].sort((left, right) =>
    compareBrowserGroups(left, right, grouping, direction),
  );
}
