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

import {
  DATASET_LABELS,
  VEGETATION_INDEX_LABELS,
  VEGETATION_INDEX_OPTIONS,
  formatDatasetName,
  formatDate,
  tileUrl,
} from "../mapCatalogDatasets";
import type { Dataset, VegetationIndex } from "../types";
import { disclosureAccordion } from "./MapControlPanel";

type DatasetSelectionListProps = {
  datasets: Dataset[];
  disclosures: Record<string, boolean>;
  setDatasets: Dispatch<SetStateAction<Dataset[]>>;
  setDisclosures: Dispatch<SetStateAction<Record<string, boolean>>>;
};

type DatasetGroupKey = "rgb" | "multispectral";

type DatasetGroup = {
  datasets: Dataset[];
  key: DatasetGroupKey;
  label: string;
};

/** Split datasets into the catalog groups presented by the top-bar control. */
function groupedDatasets(datasets: Dataset[]): DatasetGroup[] {
  return [
    {
      key: "rgb",
      label: DATASET_LABELS.rgb,
      datasets: datasets.filter((dataset) => dataset.kind === "rgb"),
    },
    {
      key: "multispectral",
      label: DATASET_LABELS.multispectral,
      datasets: datasets.filter((dataset) => dataset.kind !== "rgb"),
    },
  ];
}

/** Render catalog groups and update each raster's visibility or selected vegetation index. */
export function DatasetSelectionList({
  datasets,
  disclosures,
  setDatasets,
  setDisclosures,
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
  const updateGroupEnabled = (groupKey: DatasetGroupKey, enabled: boolean) => {
    setDatasets((current) =>
      current.map((dataset) =>
        (groupKey === "rgb" ? dataset.kind === "rgb" : dataset.kind !== "rgb")
          ? { ...dataset, enabled }
          : dataset,
      ),
    );
  };

  return (
    <>
      {groupedDatasets(datasets).map(({ key: groupKey, label, datasets: group }) => {
        if (!group.length) return null;
        const accordionKey = `dataset-kind:${groupKey}`;
        const enabledCount = group.filter((dataset) => dataset.enabled).length;
        const groupChecked: boolean | "indeterminate" =
          enabledCount === 0 ? false : enabledCount === group.length ? true : "indeterminate";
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
                  id={`dataset-group-${groupKey}`}
                  onCheckedChange={(checked) => updateGroupEnabled(groupKey, checked === true)}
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
                <div className="dataset-list">
                  {group.map((dataset) => {
                    const controlId = `dataset-${dataset.layerId}`;
                    return (
                      <Label
                        className="dataset-card"
                        htmlFor={controlId}
                        key={dataset.layerId}
                      >
                        <Checkbox
                          checked={dataset.enabled}
                          id={controlId}
                          onCheckedChange={(checked) =>
                            updateDatasetEnabled(dataset.layerId, checked === true)
                          }
                        />
                        <span>
                          <span className="dataset-name">
                            {formatDatasetName(dataset.feature)}
                          </span>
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
                                {VEGETATION_INDEX_OPTIONS.map(
                                  ({ value, label: optionLabel }) => (
                                    <option key={value} value={value}>
                                      {optionLabel}
                                    </option>
                                  ),
                                )}
                              </select>
                            ) : dataset.vegetationIndex ? (
                              VEGETATION_INDEX_LABELS[dataset.vegetationIndex]
                            ) : (
                              DATASET_LABELS[dataset.kind]
                            )}{" "}
                            · {formatDate(dataset.feature)}
                          </span>
                        </span>
                      </Label>
                    );
                  })}
                </div>
              </AccordionContent>
            </AccordionItem>
          </Accordion>
        );
      })}
    </>
  );
}
