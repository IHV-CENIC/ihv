/** Top-bar controls for raster selection, vegetation display, and draw ordering. */

import { useState, type Dispatch, type DragEvent, type SetStateAction } from "react";

import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion";
import { Button } from "@/components/ui/button";
import { ButtonGroup } from "@/components/ui/button-group";
import { Card } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";

import {
  DATASET_LABELS,
  VEGETATION_INDEX_LABELS,
  VEGETATION_INDEX_OPTIONS,
  formatDatasetName,
  formatDate,
  reorderedDatasetItems,
  tileUrl,
} from "../mapUtils";
import type { Dataset, VegetationIndex } from "../types";
import { disclosureAccordion, MapControlPanel } from "./MapControlPanel";

type ImageryControlsProps = {
  datasets: Dataset[];
  disclosures: Record<string, boolean>;
  setDatasets: Dispatch<SetStateAction<Dataset[]>>;
  setDisclosures: Dispatch<SetStateAction<Record<string, boolean>>>;
  status: { message: string; state: "ready" | "error" };
};

/** Manage catalog raster visibility, vegetation expressions, and persistent draw order. */
export function ImageryControls({
  datasets,
  disclosures,
  setDatasets,
  setDisclosures,
  status,
}: ImageryControlsProps) {
  const [draggedDatasetLayerId, setDraggedDatasetLayerId] = useState<string | null>(null);
  const [dropTargetLayerId, setDropTargetLayerId] = useState<string | null>(null);
  const activeDatasets = datasets.filter(({ enabled }) => enabled);
  const datasetGroups = [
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
  const reorderDataset = (targetLayerId: string, event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    const draggedLayerId = draggedDatasetLayerId || event.dataTransfer.getData("text/plain");
    const bounds = event.currentTarget.getBoundingClientRect();
    const reordered = reorderedDatasetItems(
      datasets,
      draggedLayerId,
      targetLayerId,
      event.clientY > bounds.top + bounds.height / 2,
    );
    if (reordered) setDatasets(reordered);
    setDropTargetLayerId(null);
    setDraggedDatasetLayerId(null);
  };

  return (
    <MapControlPanel
      disclosures={disclosures}
      heading={
        <>
          <span className="accordion-title">Imagery layers</span>
          <span className="count" aria-live="polite">
            {activeDatasets.length}/{datasets.length}
          </span>
        </>
      }
      panelId="panel:imagery"
      setDisclosures={setDisclosures}
    >
      <p className="status" data-state={status.state} role="status">
        {status.message}
      </p>
      <ButtonGroup
        aria-label="Imagery selection actions"
        className="selection-actions imagery-selection-actions"
      >
        <Button
          onClick={() =>
            setDatasets((current) => current.map((dataset) => ({ ...dataset, enabled: true })))
          }
          size="xs"
          type="button"
          variant="outline"
        >
          All
        </Button>
        <Button
          onClick={() =>
            setDatasets((current) =>
              current.map((dataset) => ({ ...dataset, enabled: false })),
            )
          }
          size="xs"
          type="button"
          variant="outline"
        >
          None
        </Button>
        <Button
          onClick={() =>
            setDatasets((current) =>
              current.map((dataset) => ({ ...dataset, enabled: !dataset.enabled })),
            )
          }
          size="xs"
          type="button"
          variant="outline"
        >
          Invert
        </Button>
      </ButtonGroup>
      {datasets.length ? (
        <div className="dataset-groups">
          {activeDatasets.length ? (
            <section className="dataset-draw-order">
              <p className="dataset-draw-order-heading">Active Layers · top renders on top</p>
              <div className="dataset-order-list">
                {activeDatasets.map((dataset) => (
                  <Card
                    className={`dataset-order-card${draggedDatasetLayerId === dataset.layerId ? " is-dragging" : ""}${dropTargetLayerId === dataset.layerId ? " is-drop-target" : ""}`}
                    draggable
                    key={dataset.layerId}
                    onDragEnd={() => {
                      setDraggedDatasetLayerId(null);
                      setDropTargetLayerId(null);
                    }}
                    onDragLeave={() => setDropTargetLayerId(null)}
                    onDragOver={(event) => {
                      event.preventDefault();
                      setDropTargetLayerId(dataset.layerId);
                    }}
                    onDragStart={(event) => {
                      setDraggedDatasetLayerId(dataset.layerId);
                      event.dataTransfer.setData("text/plain", dataset.layerId);
                      event.dataTransfer.effectAllowed = "move";
                    }}
                    onDrop={(event) => reorderDataset(dataset.layerId, event)}
                  >
                    <Tooltip>
                      <TooltipTrigger asChild>
                        <span
                          aria-label="Drag to change draw order"
                          className="dataset-order-handle"
                        >
                          ⠿
                        </span>
                      </TooltipTrigger>
                      <TooltipContent>Drag to change draw order</TooltipContent>
                    </Tooltip>
                    <span className="dataset-order-content">
                      <span className="dataset-name">
                        {formatDatasetName(dataset.feature)}
                      </span>
                      <span className="dataset-meta">
                        {dataset.vegetationIndex
                          ? VEGETATION_INDEX_LABELS[dataset.vegetationIndex]
                          : DATASET_LABELS[dataset.kind]}{" "}
                        · {formatDate(dataset.feature)}
                      </span>
                    </span>
                  </Card>
                ))}
              </div>
            </section>
          ) : null}
          {datasetGroups.map(({ key: groupKey, label, datasets: group }) => {
            if (!group.length) return null;
            const accordionKey = `dataset-kind:${groupKey}`;
            return (
              <Accordion
                className="layer-group"
                key={accordionKey}
                {...disclosureAccordion(disclosures, setDisclosures, accordionKey)}
              >
                <AccordionItem className="border-none" value={accordionKey}>
                  <AccordionTrigger className="hover:no-underline">
                    <span className="accordion-title">
                      <span>{label}</span>
                      <span className="group-count">{group.length}</span>
                    </span>
                  </AccordionTrigger>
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
                                    {VEGETATION_INDEX_OPTIONS.map(({ value, label }) => (
                                      <option key={value} value={value}>
                                        {label}
                                      </option>
                                    ))}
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
        </div>
      ) : (
        <p className="empty-state">No browser-loadable raster assets are registered yet.</p>
      )}
    </MapControlPanel>
  );
}
