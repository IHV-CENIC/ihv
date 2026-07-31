/** Synchronize catalog, boundary, and sensor state into the persistent MapLibre instance. */

import { useEffect, useRef, type RefObject } from "react";
import type * as MapLibre from "maplibre-gl";

import { catalogRasterLayer, catalogRasterSource } from "../mapCatalogRaster";
import { featureCollection, mapFeatureSource } from "../mapFeatureSources";
import { ugcsLabelFeatures } from "../mapUgcsLabels";
import {
  BOUNDARY_SOURCE_ID,
  REFERENCE_LAYER_IDS,
  SENSOR_SOURCE_ID,
  UGCS_LABEL_SOURCE_ID,
  addUgcsStipplePattern,
  boundaryLayers,
  sensorLayers,
} from "../mapReferenceLayers";
import { featureBounds } from "../mapFeatureState";
import { sensorLabelsVisibleAtScale } from "../mapSensorPresentation";
import type { Boundary, Dataset, Sensor, Viewport } from "../types";

type UseMapLayerSyncOptions = {
  boundaries: Boundary[];
  datasets: Dataset[];
  datasetsLoaded: boolean;
  mapReady: boolean;
  mapRef: RefObject<MapLibre.Map | null>;
  selectedDate: string | null;
  sensors: Sensor[];
  sensorsVisible: boolean;
  styleRevision: number;
  viewport: Viewport;
};

type TileSource = { setTiles: (tiles: string[]) => void };
type GeoJsonSource = { setData: (data: ReturnType<typeof featureCollection>) => void };

function isTileSource(source: object): source is TileSource {
  return "setTiles" in source && typeof source.setTiles === "function";
}

function isGeoJsonSource(source: object): source is GeoJsonSource {
  return "setData" in source && typeof source.setData === "function";
}

/** Keep visible source features, raster order, and first-load camera fit in sync with React. */
export function useMapLayerSync({
  boundaries,
  datasets,
  datasetsLoaded,
  mapReady,
  mapRef,
  selectedDate,
  sensors,
  sensorsVisible,
  styleRevision,
  viewport,
}: UseMapLayerSyncOptions) {
  const fittedToData = useRef(false);

  useEffect(() => {
    const map = mapRef.current;
    if (!mapReady || !map) return;
    for (const dataset of datasets) {
      const source = map.getSource(dataset.layerId);
      if (!source) {
        map.addSource(dataset.layerId, catalogRasterSource(dataset));
      } else if (isTileSource(source)) {
        source.setTiles([dataset.tileUrl]);
      }
      if (!map.getLayer(dataset.layerId)) {
        map.addLayer(catalogRasterLayer(dataset));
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
        dataset.enabled && (!selectedDate || dataset.date === selectedDate)
          ? "visible"
          : "none",
      );
    }
  }, [datasets, mapReady, mapRef, selectedDate, styleRevision]);

  useEffect(() => {
    const map = mapRef.current;
    if (!mapReady || !map || !boundaries.length) return;
    const visibleFeatures = boundaries
      .filter(({ enabled }) => enabled)
      .map(({ feature }) => feature);
    const allFeatures = boundaries.map(({ feature }) => feature);
    const source = map.getSource(BOUNDARY_SOURCE_ID);
    const labelSource = map.getSource(UGCS_LABEL_SOURCE_ID);
    if (source && isGeoJsonSource(source) && labelSource && isGeoJsonSource(labelSource)) {
      source.setData(featureCollection(visibleFeatures));
      labelSource.setData(featureCollection(ugcsLabelFeatures(visibleFeatures, allFeatures)));
      return;
    }
    map.addSource(BOUNDARY_SOURCE_ID, mapFeatureSource(visibleFeatures));
    map.addSource(
      UGCS_LABEL_SOURCE_ID,
      mapFeatureSource(ugcsLabelFeatures(visibleFeatures, allFeatures)),
    );
    addUgcsStipplePattern(map);
    for (const layer of boundaryLayers()) map.addLayer(layer);
  }, [boundaries, mapReady, mapRef, styleRevision]);

  useEffect(() => {
    const map = mapRef.current;
    if (!mapReady || !map || !sensors.length) return;
    const visibleFeatures = sensors
      .filter(({ enabled }) => enabled)
      .map(({ feature }) => feature);
    const source = map.getSource(SENSOR_SOURCE_ID);
    if (source && isGeoJsonSource(source)) {
      source.setData(featureCollection(visibleFeatures));
    } else {
      map.addSource(SENSOR_SOURCE_ID, mapFeatureSource(visibleFeatures));
      for (const layer of sensorLayers()) map.addLayer(layer);
    }
    const labelsVisible =
      sensorsVisible && sensorLabelsVisibleAtScale(map.getCenter().lat, map.getZoom());
    map.setLayoutProperty(
      "ihv-sensor-points",
      "visibility",
      sensorsVisible ? "visible" : "none",
    );
    map.setLayoutProperty(
      "ihv-sensor-labels",
      "visibility",
      labelsVisible ? "visible" : "none",
    );
  }, [mapReady, mapRef, sensors, sensorsVisible, styleRevision, viewport]);

  useEffect(() => {
    const map = mapRef.current;
    if (!mapReady || !map) return;
    const beforeLayerId = REFERENCE_LAYER_IDS.find((layerId) => map.getLayer(layerId));
    for (const dataset of [...datasets].reverse()) {
      if (!map.getLayer(dataset.layerId)) continue;
      map.moveLayer(dataset.layerId, beforeLayerId);
    }
  }, [boundaries, datasets, mapReady, mapRef, sensors, styleRevision]);

  useEffect(() => {
    const map = mapRef.current;
    if (!mapReady || !map || fittedToData.current || !datasetsLoaded) return;
    const bounds = datasets.map(({ feature }) => featureBounds(feature)).filter(Boolean) as [
      [number, number],
      [number, number],
    ][];
    if (bounds.length) {
      map.fitBounds(
        [
          [
            Math.min(...bounds.map((item) => item[0][0])),
            Math.min(...bounds.map((item) => item[0][1])),
          ],
          [
            Math.max(...bounds.map((item) => item[1][0])),
            Math.max(...bounds.map((item) => item[1][1])),
          ],
        ],
        { padding: 48, maxZoom: 15, duration: 0 },
      );
      fittedToData.current = true;
    } else if (boundaries.length) {
      const all = boundaries.map(({ feature }) => feature.geometry.coordinates).flat(4) as [
        number,
        number,
      ][];
      if (all.length) {
        map.fitBounds(
          [
            [Math.min(...all.map(([x]) => x)), Math.min(...all.map(([, y]) => y))],
            [Math.max(...all.map(([x]) => x)), Math.max(...all.map(([, y]) => y))],
          ],
          { padding: 48, maxZoom: 15, duration: 0 },
        );
        fittedToData.current = true;
      }
    }
  }, [boundaries, datasets, datasetsLoaded, mapReady, mapRef]);
}
