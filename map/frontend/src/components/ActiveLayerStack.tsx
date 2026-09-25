/** Drag-and-drop rendering order controls for selected public-map raster layers. */

import { useState, type Dispatch, type DragEvent, type SetStateAction } from "react";
import { Eye, EyeOff } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";

import { formatCaptureTimestamp, formatDatasetName } from "../mapDatasetMetadata";
import { reorderedDatasetItems } from "../mapDatasetOrdering";
import { DATASET_LABELS, VEGETATION_INDEX_LABELS } from "../mapRasterRendering";
import type { Dataset } from "../types";

type ActiveLayerStackProps = {
  datasets: Dataset[];
  isVisible: (id: string) => boolean;
  opacity: (id: string) => number;
  onBulkVisibility: (operation: "all" | "none" | "invert") => void;
  onOpacityChange: (id: string, value: number) => void;
  onVisibilityChange: (id: string, visible: boolean) => void;
  setDatasets: Dispatch<SetStateAction<Dataset[]>>;
};

function LayerActions({
  id,
  isVisible,
  opacity,
  onOpacityChange,
  onVisibilityChange,
}: {
  id: string;
  isVisible: boolean;
  opacity: number;
  onOpacityChange: (id: string, value: number) => void;
  onVisibilityChange: (id: string, visible: boolean) => void;
}) {
  return (
    <span className="active-layer-actions">
      <Button
        aria-label={`${isVisible ? "Hide" : "Show"} ${id} layer`}
        aria-pressed={isVisible}
        onClick={() => onVisibilityChange(id, !isVisible)}
        size="icon-sm"
        title={isVisible ? "Hide layer" : "Show layer"}
        type="button"
        variant="ghost"
      >
        {isVisible ? <Eye aria-hidden="true" /> : <EyeOff aria-hidden="true" />}
      </Button>
      <label className="active-layer-opacity">
        <span className="sr-only">{id} opacity</span>
        <select
          aria-label={`${id} opacity`}
          onChange={(event) => onOpacityChange(id, Number(event.target.value))}
          value={opacity}
        >
          {Array.from({ length: 10 }, (_, index) => 100 - index * 10).map((value) => (
            <option key={value} value={value}>
              {value}%
            </option>
          ))}
        </select>
      </label>
    </span>
  );
}

/** Render enabled raster layers in their persisted, top-to-bottom MapLibre draw order. */
export function ActiveLayerStack({
  datasets,
  isVisible,
  opacity,
  onBulkVisibility,
  onOpacityChange,
  onVisibilityChange,
  setDatasets,
}: ActiveLayerStackProps) {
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

  return (
    <section className="dataset-draw-order">
      <div aria-label="Layer visibility actions" className="active-layer-bulk">
        {(["all", "none", "invert"] as const).map((operation) => (
          <Button
            key={operation}
            onClick={() => onBulkVisibility(operation)}
            size="sm"
            type="button"
            variant="outline"
          >
            {operation[0].toUpperCase() + operation.slice(1)}
          </Button>
        ))}
      </div>
      <div className="dataset-order-list">
        {(["Scout", "Boundaries", "Sensors"] as const).map((label) => {
          const id = label.toLowerCase();
          return (
            <Card className="dataset-order-card active-layer-reference" key={id}>
              <span className="dataset-order-content">
                <span className="dataset-name">{label}</span>
              </span>
              <LayerActions
                id={id}
                isVisible={isVisible(id)}
                opacity={opacity(id)}
                onOpacityChange={onOpacityChange}
                onVisibilityChange={onVisibilityChange}
              />
            </Card>
          );
        })}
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
              {dataset.rasterViews.length > 1 ? (
                <span className="dataset-meta">
                  {dataset.rasterViews.find(({ id }) => id === dataset.rasterViewId)?.label ||
                    "All"}
                </span>
              ) : null}
              <span className="dataset-meta">
                {dataset.vegetationIndex
                  ? VEGETATION_INDEX_LABELS[dataset.vegetationIndex]
                  : dataset.rgbRendering === "vari"
                    ? "VARI"
                    : DATASET_LABELS[dataset.kind]}{" "}
                · {formatCaptureTimestamp(dataset.feature)}
              </span>
            </span>
            <LayerActions
              id={dataset.layerId}
              isVisible={isVisible(dataset.layerId)}
              opacity={opacity(dataset.layerId)}
              onOpacityChange={onOpacityChange}
              onVisibilityChange={onVisibilityChange}
            />
          </Card>
        ))}
      </div>
    </section>
  );
}
