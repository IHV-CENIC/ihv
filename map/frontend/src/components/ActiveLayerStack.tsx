/** Drag-and-drop rendering order controls for selected public-map raster layers. */

import { useState, type Dispatch, type DragEvent, type SetStateAction } from "react";

import { Card } from "@/components/ui/card";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";

import { formatCaptureTimestamp, formatDatasetName } from "../mapDatasetMetadata";
import { reorderedDatasetItems } from "../mapDatasetOrdering";
import { DATASET_LABELS, VEGETATION_INDEX_LABELS } from "../mapRasterRendering";
import type { Dataset } from "../types";

type ActiveLayerStackProps = {
  datasets: Dataset[];
  setDatasets: Dispatch<SetStateAction<Dataset[]>>;
};

/** Render enabled raster layers in their persisted, top-to-bottom MapLibre draw order. */
export function ActiveLayerStack({ datasets, setDatasets }: ActiveLayerStackProps) {
  const [draggedDatasetLayerId, setDraggedDatasetLayerId] = useState<string | null>(null);
  const [dropTargetLayerId, setDropTargetLayerId] = useState<string | null>(null);
  const activeDatasets = datasets.filter(({ enabled }) => enabled);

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

  if (!activeDatasets.length) return null;

  return (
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
                <span aria-label="Drag to change draw order" className="dataset-order-handle">
                  ⠿
                </span>
              </TooltipTrigger>
              <TooltipContent>Drag to change draw order</TooltipContent>
            </Tooltip>
            <span className="dataset-order-content">
              <span className="dataset-name">{formatDatasetName(dataset.feature)}</span>
              <span className="dataset-meta">
                {dataset.vegetationIndex
                  ? VEGETATION_INDEX_LABELS[dataset.vegetationIndex]
                  : dataset.rgbRendering === "vari"
                    ? "VARI"
                    : DATASET_LABELS[dataset.kind]}{" "}
                · {formatCaptureTimestamp(dataset.feature)}
              </span>
            </span>
          </Card>
        ))}
      </div>
    </section>
  );
}
