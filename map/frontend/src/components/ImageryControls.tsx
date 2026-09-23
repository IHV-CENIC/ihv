/** Top-bar composition for catalog-wide and category-level imagery selection controls. */

import type { Dispatch, SetStateAction } from "react";

import { DATASET_GROUPING_OPTIONS, DATASET_SORT_OPTIONS } from "../mapDatasetBrowsing";
import type { Dataset, DatasetGrouping, DatasetSort, DatasetSortDirection } from "../types";
import { Button } from "./ui/button";
import { DatasetSelectionList } from "./DatasetSelectionList";
import { FeatureSelectionActions } from "./FeatureSelectionActions";
import { MapControlPanel } from "./MapControlPanel";

type ImageryControlsProps = {
  datasets: Dataset[];
  disclosures: Record<string, boolean>;
  grouping: DatasetGrouping;
  onShowActiveLayers: () => void;
  setDatasets: Dispatch<SetStateAction<Dataset[]>>;
  setDisclosures: Dispatch<SetStateAction<Record<string, boolean>>>;
  setGrouping: Dispatch<SetStateAction<DatasetGrouping>>;
  setSort: Dispatch<SetStateAction<DatasetSort>>;
  setSortDirection: Dispatch<SetStateAction<DatasetSortDirection>>;
  sort: DatasetSort;
  sortDirection: DatasetSortDirection;
  status: { message: string; state: "ready" | "error" };
};

/** Compose catalog-wide and category-level selection inside the public imagery menu. */
export function ImageryControls({
  datasets,
  disclosures,
  grouping,
  onShowActiveLayers,
  setDatasets,
  setDisclosures,
  setGrouping,
  setSort,
  setSortDirection,
  sort,
  sortDirection,
  status,
}: ImageryControlsProps) {
  const selectedDatasetCount = datasets.filter(({ enabled }) => enabled).length;

  return (
    <MapControlPanel
      disclosures={disclosures}
      heading={
        <>
          <span className="accordion-title">Imagery</span>
          <span
            className="count"
            aria-live="polite"
            title={`${selectedDatasetCount} selected of ${datasets.length} available imagery layers`}
          >
            {selectedDatasetCount}/{datasets.length}
          </span>
        </>
      }
      panelId="panel:imagery"
      setDisclosures={setDisclosures}
    >
      <div className="imagery-status-row">
        <p className="status" data-state={status.state} role="status">
          {status.message}
        </p>
        <Button asChild size="sm" variant="outline">
          <a href="/sources/" target="_blank" rel="noopener noreferrer">
            Sources
          </a>
        </Button>
      </div>
      <Button
        disabled={selectedDatasetCount === 0}
        onClick={onShowActiveLayers}
        size="sm"
        variant="outline"
      >
        Show active layers
      </Button>
      <div className="imagery-selection-toolbar">
        <FeatureSelectionActions
          ariaLabel="Imagery selection actions"
          className="imagery-selection-actions"
          onAll={() =>
            setDatasets((current) => current.map((dataset) => ({ ...dataset, enabled: true })))
          }
          onInvert={() =>
            setDatasets((current) =>
              current.map((dataset) => ({ ...dataset, enabled: !dataset.enabled })),
            )
          }
          onNone={() =>
            setDatasets((current) =>
              current.map((dataset) => ({ ...dataset, enabled: false })),
            )
          }
        />
        <label className="imagery-browse-control">
          <span>Group</span>
          <select
            aria-label="Group imagery layers"
            onChange={(event) => setGrouping(event.target.value as DatasetGrouping)}
            value={grouping}
          >
            {DATASET_GROUPING_OPTIONS.map(({ label, value }) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <div className="imagery-sort-control">
          <label className="imagery-browse-control">
            <span>Sort</span>
            <select
              aria-label="Sort imagery layers"
              onChange={(event) => setSort(event.target.value as DatasetSort)}
              value={sort}
            >
              {DATASET_SORT_OPTIONS.map(({ label, value }) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <Button
            aria-label={`Use ${sortDirection === "ascending" ? "descending" : "ascending"} imagery sort order`}
            aria-pressed={sortDirection === "descending"}
            className="imagery-sort-direction"
            data-sort-direction={sortDirection}
            onClick={() =>
              setSortDirection((current) =>
                current === "ascending" ? "descending" : "ascending",
              )
            }
            size="icon-xs"
            title={`Currently ${sortDirection}; activate to reverse`}
            type="button"
            variant="outline"
          >
            <span aria-hidden="true">{sortDirection === "ascending" ? "↑" : "↓"}</span>
            <span className="sr-only">{sortDirection}</span>
          </Button>
        </div>
      </div>
      {datasets.length ? (
        <div className="dataset-groups">
          <DatasetSelectionList
            datasets={datasets}
            disclosures={disclosures}
            grouping={grouping}
            setDatasets={setDatasets}
            setDisclosures={setDisclosures}
            sort={sort}
            sortDirection={sortDirection}
          />
        </div>
      ) : (
        <p className="empty-state">No browser-loadable raster assets are registered yet.</p>
      )}
    </MapControlPanel>
  );
}
