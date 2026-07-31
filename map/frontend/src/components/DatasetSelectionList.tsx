/** Catalog browsing controls for selecting imagery layers and vegetation expressions. */

import type { Dispatch, SetStateAction } from "react";

import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";

import { formatCaptureTimestamp, formatDatasetName } from "../mapDatasetMetadata";
import {
  DATASET_LABELS,
  RGB_RENDERING_OPTIONS,
  VEGETATION_INDEX_LABELS,
  VEGETATION_INDEX_OPTIONS,
  tileUrl,
  usesVegetationScale,
} from "../mapRasterRendering";
import { browserDatasetGroups } from "../mapDatasetBrowsing";
import type {
  Dataset,
  DatasetGrouping,
  DatasetSort,
  DatasetSortDirection,
  RgbRendering,
  VegetationIndex,
} from "../types";
import { disclosureAccordion } from "./MapControlPanel";

type DatasetSelectionListProps = {
  datasets: Dataset[];
  disclosures: Record<string, boolean>;
  grouping: DatasetGrouping;
  setDatasets: Dispatch<SetStateAction<Dataset[]>>;
  setDisclosures: Dispatch<SetStateAction<Record<string, boolean>>>;
  sort: DatasetSort;
  sortDirection: DatasetSortDirection;
};

/** Render catalog groups and update each raster's visibility or selected vegetation index. */
export function DatasetSelectionList({
  datasets,
  disclosures,
  grouping,
  setDatasets,
  setDisclosures,
  sort,
  sortDirection,
}: DatasetSelectionListProps) {
  const updateDatasetEnabled = (layerId: string, enabled: boolean) => {
    setDatasets((current) =>
      current.map((dataset) =>
        dataset.layerId === layerId ? { ...dataset, enabled } : dataset,
      ),
    );
  };
  const updateDatasetVegetationIndex = (layerId: string, vegetationIndex: VegetationIndex) => {
    setDatasets((current) =>
      current.map((dataset) =>
        dataset.layerId === layerId
          ? {
              ...dataset,
              vegetationIndex,
              tileUrl: tileUrl(dataset.asset, dataset.kind, vegetationIndex),
            }
          : dataset,
      ),
    );
  };
  const updateDatasetRgbRendering = (layerId: string, rgbRendering: RgbRendering) => {
    setDatasets((current) =>
      current.map((dataset) =>
        dataset.layerId === layerId
          ? {
              ...dataset,
              rgbRendering,
              tileUrl: tileUrl(
                dataset.asset,
                dataset.kind,
                dataset.vegetationIndex,
                rgbRendering,
              ),
              usesVegetationScale: usesVegetationScale(
                dataset.asset,
                dataset.kind,
                rgbRendering,
              ),
            }
          : dataset,
      ),
    );
  };
  const updateGroupEnabled = (layerIds: string[], enabled: boolean) => {
    const layerIdSet = new Set(layerIds);
    setDatasets((current) =>
      current.map((dataset) =>
        layerIdSet.has(dataset.layerId) ? { ...dataset, enabled } : dataset,
      ),
    );
  };
  const controls = (items: Dataset[]) =>
    items.map((dataset) => {
      const controlId = `dataset-${dataset.layerId}`;
      return (
        <Label className="dataset-card" htmlFor={controlId} key={dataset.layerId}>
          <Checkbox
            checked={dataset.enabled}
            id={controlId}
            onCheckedChange={(checked) =>
              updateDatasetEnabled(dataset.layerId, checked === true)
            }
          />
          <span>
            <span className="dataset-name">{formatDatasetName(dataset.feature)}</span>
            <span className="dataset-meta">
              {dataset.kind === "multispectral" ? (
                <select
                  aria-label={`Vegetation index for ${formatDatasetName(dataset.feature)}`}
                  className="dataset-index-select"
                  onChange={(event) =>
                    updateDatasetVegetationIndex(
                      dataset.layerId,
                      event.target.value as VegetationIndex,
                    )
                  }
                  onClick={(event) => event.stopPropagation()}
                  value={dataset.vegetationIndex || "ndvi"}
                >
                  {VEGETATION_INDEX_OPTIONS.map(({ value, label: optionLabel }) => (
                    <option key={value} value={value}>
                      {optionLabel}
                    </option>
                  ))}
                </select>
              ) : dataset.supportsRgbVari ? (
                <select
                  aria-label={`RGB rendering for ${formatDatasetName(dataset.feature)}`}
                  className="dataset-index-select"
                  onChange={(event) =>
                    updateDatasetRgbRendering(
                      dataset.layerId,
                      event.target.value as RgbRendering,
                    )
                  }
                  onClick={(event) => event.stopPropagation()}
                  value={dataset.rgbRendering || "rgb"}
                >
                  {RGB_RENDERING_OPTIONS.map(({ value, label: optionLabel }) => (
                    <option key={value} value={value}>
                      {optionLabel}
                    </option>
                  ))}
                </select>
              ) : dataset.vegetationIndex ? (
                VEGETATION_INDEX_LABELS[dataset.vegetationIndex]
              ) : (
                DATASET_LABELS[dataset.kind]
              )}{" "}
              · {formatCaptureTimestamp(dataset.feature)}
            </span>
          </span>
        </Label>
      );
    });

  return (
    <>
      {browserDatasetGroups(datasets, grouping, sort, sortDirection).map(
        ({ key, label, datasets: group }) => {
          if (!group.length) return null;
          if (!label) {
            return (
              <div className="dataset-list" key={key}>
                {controls(group)}
              </div>
            );
          }
          const accordionKey = `dataset-group:${key}`;
          const enabledCount = group.filter((dataset) => dataset.enabled).length;
          const groupChecked: boolean | "indeterminate" =
            enabledCount === 0
              ? false
              : enabledCount === group.length
                ? true
                : "indeterminate";
          const groupId = `dataset-group-${key.replace(/[^a-z0-9_-]/gi, "-")}`;
          return (
            <Accordion
              className="layer-group"
              key={accordionKey}
              {...disclosureAccordion(disclosures, setDisclosures, accordionKey)}
            >
              <AccordionItem className="border-none" value={accordionKey}>
                <div className="layer-group-heading">
                  <Checkbox
                    aria-label={`Toggle ${label} imagery`}
                    checked={groupChecked}
                    id={groupId}
                    onCheckedChange={(checked) =>
                      updateGroupEnabled(
                        group.map((dataset) => dataset.layerId),
                        checked === true,
                      )
                    }
                  />
                  <AccordionTrigger className="hover:no-underline">
                    <span className="accordion-title">
                      <span>{label}</span>
                      <span className="group-count">
                        {enabledCount}/{group.length}
                      </span>
                    </span>
                  </AccordionTrigger>
                </div>
                <AccordionContent className="pb-0">
                  <div className="dataset-list">{controls(group)}</div>
                </AccordionContent>
              </AccordionItem>
            </Accordion>
          );
        },
      )}
    </>
  );
}
