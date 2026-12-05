/** Synchronize vineyard boundary and sensor reference overlays with MapLibre. */

import { useEffect, type RefObject } from "react";
import type * as MapLibre from "maplibre-gl";

import { BASEMAP_LAYER_ID } from "../mapBasemap";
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
import {
  sensorOverlayBasemapSaturation,
  sensorOverlayBoundaries,
  sensorOverlayFeatures,
  type SensorOverlay,
  type SensorOverlayBlocks,
} from "../sensorOverlay";
import { chartedDeviceFeatures, type ChartedDeviceColors } from "../sensorView";
import type { Boundary, Sensor, Viewport } from "../types";

type UseMapReferenceLayerSyncOptions = {
  boundaries: Boundary[];
  boundariesVisible: boolean;
  boundaryOpacity: number;
  chartedDevices: ChartedDeviceColors;
  mapReady: boolean;
  mapRef: RefObject<MapLibre.Map | null>;
  sensors: Sensor[];
  sensorsVisible: boolean;
  sensorOverlay: SensorOverlay | null;
  sensorOverlayBlocks: SensorOverlayBlocks | null;
  sensorOpacity: number;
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
  boundariesVisible,
  boundaryOpacity,
  chartedDevices,
  mapReady,
  mapRef,
  sensors,
  sensorsVisible,
  sensorOverlay,
  sensorOverlayBlocks,
  sensorOpacity,
  styleRevision,
  viewport,
}: UseMapReferenceLayerSyncOptions) {
  useEffect(() => {
    const map = mapRef.current;
    if (!mapReady || !map || !boundaries.length) return;
    const visibleFeatures = sensorOverlayBoundaries(
      boundaries.filter(({ enabled }) => enabled).map(({ feature }) => feature),
      sensorOverlayBlocks,
    );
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
  }, [boundaries, mapReady, mapRef, sensorOverlayBlocks, styleRevision]);

  useEffect(() => {
    const map = mapRef.current;
    if (!mapReady || !map) return;
    const alpha = boundaryOpacity / 100;
    for (const id of [
      "ihv-ugcs-fill",
      "ihv-ugcs-stipple",
      "ihv-ugcs-boundary-lines",
      "ihv-boundary-fill",
      "ihv-boundary-lines",
      "ihv-boundary-labels",
      "ihv-ugcs-boundary-labels",
    ]) {
      if (map.getLayer(id))
        map.setLayoutProperty(id, "visibility", boundariesVisible ? "visible" : "none");
    }
    for (const id of ["ihv-ugcs-fill", "ihv-boundary-fill"]) {
      if (map.getLayer(id))
        map.setPaintProperty(id, "fill-opacity", [
          "*",
          ["get", "display_fill_opacity"],
          alpha,
        ]);
    }
    if (map.getLayer("ihv-ugcs-stipple"))
      map.setPaintProperty("ihv-ugcs-stipple", "fill-opacity", 0.9 * alpha);
    for (const id of ["ihv-ugcs-boundary-lines", "ihv-boundary-lines"]) {
      if (map.getLayer(id)) map.setPaintProperty(id, "line-opacity", 0.9 * alpha);
    }
    for (const id of ["ihv-boundary-labels", "ihv-ugcs-boundary-labels"]) {
      if (map.getLayer(id)) map.setPaintProperty(id, "text-opacity", alpha);
    }
  }, [boundaries, boundariesVisible, boundaryOpacity, mapReady, mapRef, styleRevision]);

  useEffect(() => {
    const map = mapRef.current;
    if (!mapReady || !map || !sensors.length) return;
    const visibleFeatures = chartedDeviceFeatures(
      sensorOverlayFeatures(
        sensors.filter(({ enabled }) => enabled).map(({ feature }) => feature),
        sensorOverlay,
      ),
      chartedDevices,
    );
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
    if (map.getLayer("ihv-sensor-points")) {
      map.setPaintProperty(
        "ihv-sensor-points",
        "circle-opacity",
        (0.95 * sensorOpacity) / 100,
      );
    }
    if (map.getLayer("ihv-sensor-labels")) {
      map.setPaintProperty("ihv-sensor-labels", "text-opacity", sensorOpacity / 100);
    }
  }, [
    chartedDevices,
    mapReady,
    mapRef,
    sensors,
    sensorsVisible,
    sensorOverlay,
    sensorOpacity,
    styleRevision,
    viewport,
  ]);

  useEffect(() => {
    const map = mapRef.current;
    if (!mapReady || !map?.getLayer(BASEMAP_LAYER_ID)) return;
    map.setPaintProperty(
      BASEMAP_LAYER_ID,
      "raster-saturation",
      sensorOverlayBasemapSaturation(sensorOverlay),
    );
  }, [mapReady, mapRef, sensorOverlay, styleRevision]);
}
