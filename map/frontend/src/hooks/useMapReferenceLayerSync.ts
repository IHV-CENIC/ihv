/** Synchronize vineyard boundary and sensor reference overlays with MapLibre. */

import { useEffect, type RefObject } from "react";
import type * as MapLibre from "maplibre-gl";

import { featureCollection, mapFeatureSource } from "../mapFeatureSources";
import { ugcsLabelFeatures } from "../mapUgcsLabels";
import {
  BOUNDARY_SOURCE_ID,
  SENSOR_SOURCE_ID,
  UGCS_LABEL_SOURCE_ID,
  addUgcsStipplePattern,
  boundaryLayers,
  sensorLayers,
} from "../mapReferenceLayers";
import { sensorLabelsVisibleAtScale } from "../mapSensorPresentation";
import type { Boundary, Sensor, Viewport } from "../types";

type UseMapReferenceLayerSyncOptions = {
  boundaries: Boundary[];
  mapReady: boolean;
  mapRef: RefObject<MapLibre.Map | null>;
  sensors: Sensor[];
  sensorsVisible: boolean;
  styleRevision: number;
  viewport: Viewport;
};

type GeoJsonSource = { setData: (data: ReturnType<typeof featureCollection>) => void };

function isGeoJsonSource(source: object): source is GeoJsonSource {
  return "setData" in source && typeof source.setData === "function";
}

/** Keep boundary geometry, UGCS labels, and scale-aware sensor layers synchronized. */
export function useMapReferenceLayerSync({
  boundaries,
  mapReady,
  mapRef,
  sensors,
  sensorsVisible,
  styleRevision,
  viewport,
}: UseMapReferenceLayerSyncOptions) {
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
}
