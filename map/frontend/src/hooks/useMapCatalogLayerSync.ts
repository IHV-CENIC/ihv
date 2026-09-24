/** Synchronize catalog raster sources, visibility, and draw order with MapLibre. */

import { useEffect, type RefObject } from "react";
import type * as MapLibre from "maplibre-gl";

import { catalogRasterLayer, catalogRasterSource } from "../mapCatalogRaster";
import { REFERENCE_LAYER_IDS } from "../mapReferenceLayers";
import type { Dataset } from "../types";

type UseMapCatalogLayerSyncOptions = {
  datasets: Dataset[];
  isVisible: (id: string) => boolean;
  mapReady: boolean;
  mapRef: RefObject<MapLibre.Map | null>;
  selectedDate: string | null;
  opacity: (id: string) => number;
  styleRevision: number;
};

type TileSource = { setTiles: (tiles: string[]) => void };

function isTileSource(source: object): source is TileSource {
  return "setTiles" in source && typeof source.setTiles === "function";
}

/** Keep catalog raster definitions, date visibility, and above-basemap order synchronized. */
export function useMapCatalogLayerSync({
  datasets,
  isVisible,
  mapReady,
  mapRef,
  selectedDate,
  opacity,
  styleRevision,
}: UseMapCatalogLayerSyncOptions) {
  useEffect(() => {
    const map = mapRef.current;
    if (!mapReady || !map) return;
    const beforeLayerId = REFERENCE_LAYER_IDS.find((layerId) => map.getLayer(layerId));
    for (const dataset of datasets) {
      const source = map.getSource(dataset.layerId);
      if (!source) {
        map.addSource(dataset.layerId, catalogRasterSource(dataset));
      } else if (isTileSource(source)) {
        source.setTiles([dataset.tileUrl]);
      }
      if (!map.getLayer(dataset.layerId)) {
        map.addLayer(catalogRasterLayer(dataset), beforeLayerId);
      }
    }
  }, [datasets, mapReady, mapRef, styleRevision]);

  useEffect(() => {
    const map = mapRef.current;
    if (!mapReady || !map) return;
    for (const dataset of datasets) {
      map.setLayoutProperty(
        dataset.layerId,
        "visibility",
        dataset.enabled &&
          isVisible(dataset.layerId) &&
          (!selectedDate || dataset.date === selectedDate)
          ? "visible"
          : "none",
      );
      map.setPaintProperty(dataset.layerId, "raster-opacity", opacity(dataset.layerId) / 100);
    }
  }, [datasets, isVisible, mapReady, mapRef, opacity, selectedDate, styleRevision]);

  useEffect(() => {
    const map = mapRef.current;
    if (!mapReady || !map) return;
    const beforeLayerId = REFERENCE_LAYER_IDS.find((layerId) => map.getLayer(layerId));
    for (const dataset of [...datasets].reverse()) {
      if (!map.getLayer(dataset.layerId)) continue;
      map.moveLayer(dataset.layerId, beforeLayerId);
    }
  }, [datasets, mapReady, mapRef, styleRevision]);
}
