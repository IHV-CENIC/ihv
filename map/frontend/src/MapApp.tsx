import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type DragEvent,
  type PointerEvent as ReactPointerEvent,
  type ReactNode,
  type RefObject,
} from "react";
import type * as MapLibre from "maplibre-gl";
import { ChevronDownIcon, GripVerticalIcon } from "lucide-react";

import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion";
import { Button } from "@/components/ui/button";
import { ButtonGroup } from "@/components/ui/button-group";
import { Card, CardAction, CardContent, CardHeader } from "@/components/ui/card";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { Slider } from "@/components/ui/slider";
import { Switch } from "@/components/ui/switch";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";

import {
  BOUNDARY_GEOJSON_URL,
  DATASET_LABELS,
  STAC_SEARCH_URL,
  SENSOR_GEOJSON_URL,
  VEGETATION_INDEX_LABELS,
  VEGETATION_INDEX_OPTIONS,
  featureBounds,
  findRasterAsset,
  formatDatasetName,
  formatDate,
  datasetDate,
  datasetKind,
  reorderedDatasetItems,
  safeLayerId,
  sensorBlock,
  sensorLabelsVisibleAtScale,
  sensorName,
  tileUrl,
  usesVegetationScale,
  vegetationIndexFromFeature,
} from "./mapUtils";
import {
  BOUNDARY_DISPLAY_NAMES,
  UGCS_BOUNDARY_NAMES,
  displayBoundaryFeatures,
  ugcsLabelFeatures,
} from "./mapGeometry";
import {
  loadPersistedUiState,
  persistUiState,
  restoreDatasetOrder,
  restoreEnabledFeatures,
  restoreVegetationIndices,
} from "./uiState";
import type {
  Basemap,
  Boundary,
  Dataset,
  MapFeature,
  OverlayCardId,
  OverlayCardPosition,
  OverlayCardPositions,
  Sensor,
  VegetationIndex,
  Viewport,
} from "./types";

declare global {
  interface Window {
    maplibregl: typeof MapLibre;
  }
}

const maplibregl = window.maplibregl;

const DEFAULT_CENTER: [number, number] = [-122.9, 38.45];
const DEFAULT_ZOOM = 12;
const BASEMAP_SOURCE_ID = "ihv-basemap";
const BASEMAP_LAYER_ID = "ihv-basemap";
const BOUNDARY_SOURCE_ID = "ihv-boundaries";
const SENSOR_SOURCE_ID = "ihv-sensors";
const UGCS_LABEL_SOURCE_ID = "ihv-ugcs-labels";
const UGCS_STIPPLE_PATTERN_IMAGE_ID = "ihv-ugcs-stipple-pattern";
const REFERENCE_LAYER_IDS = [
  "ihv-ugcs-fill",
  "ihv-ugcs-stipple",
  "ihv-ugcs-boundary-lines",
  "ihv-boundary-fill",
  "ihv-boundary-lines",
  "ihv-boundary-labels",
  "ihv-ugcs-boundary-labels",
  "ihv-sensor-points",
  "ihv-sensor-labels",
];

const BASEMAPS: Record<
  Basemap,
  { attribution: string; label: string; tiles: string[] }
> = {
  street: {
    attribution: "© OpenStreetMap contributors",
    label: "Street",
    tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
  },
  topo: {
    attribution: "© OpenTopoMap (CC-BY-SA) · © OpenStreetMap contributors",
    label: "Topo",
    tiles: ["https://tile.opentopomap.org/{z}/{x}/{y}.png"],
  },
  satellite: {
    attribution: "Satellite tiles © Esri",
    label: "Satellite",
    tiles: [
      "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    ],
  },
};

function basemapStyle(basemap: Basemap): MapLibre.StyleSpecification {
  const definition = BASEMAPS[basemap];
  return {
    version: 8,
    sources: {
      [BASEMAP_SOURCE_ID]: {
        type: "raster",
        tiles: definition.tiles,
        tileSize: 256,
        attribution: definition.attribution,
      },
    },
    layers: [{ id: BASEMAP_LAYER_ID, type: "raster", source: BASEMAP_SOURCE_ID }],
  };
}

type Status = { message: string; state: "ready" | "error" };

function featureCollection(features: MapFeature[]) {
  return { type: "FeatureCollection" as const, features };
}

function addUgcsStipplePattern(map: maplibregl.Map) {
  if (map.hasImage(UGCS_STIPPLE_PATTERN_IMAGE_ID)) return;
  const size = 12;
  const data = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y += 1) {
    for (let x = 0; x < size; x += 1) {
      const distanceFromDot = Math.abs((x % 6) - 3) + Math.abs((y % 6) - 3);
      if (distanceFromDot > 1) continue;
      const index = (y * size + x) * 4;
      data[index] = 255;
      data[index + 1] = 255;
      data[index + 2] = 255;
      data[index + 3] = 208;
    }
  }
  map.addImage(UGCS_STIPPLE_PATTERN_IMAGE_ID, { width: size, height: size, data });
}

type MapOverlayCardProps = {
  action?: ReactNode;
  ariaLabel?: string;
  cardId: OverlayCardId;
  children: ReactNode;
  className: string;
  expanded: boolean;
  labelledBy?: string;
  mapPanelRef: RefObject<HTMLElement | null>;
  onExpandedChange: (expanded: boolean) => void;
  onPositionChange: (cardId: OverlayCardId, position: OverlayCardPosition) => void;
  position?: OverlayCardPosition;
  size?: "default" | "sm";
  title: ReactNode;
};

function MapOverlayCard({
  action,
  ariaLabel,
  cardId,
  children,
  className,
  expanded,
  labelledBy,
  mapPanelRef,
  onExpandedChange,
  onPositionChange,
  position,
  size = "default",
  title,
}: MapOverlayCardProps) {
  const cardRef = useRef<HTMLDivElement | null>(null);
  const dragRef = useRef<{
    cardHeight: number;
    cardWidth: number;
    pointerId: number;
    startClientX: number;
    startClientY: number;
    startPosition: OverlayCardPosition;
  } | null>(null);
  const [dragging, setDragging] = useState(false);

  const clampPosition = useCallback(
    (candidate: OverlayCardPosition, cardWidth: number, cardHeight: number) => {
      const panel = mapPanelRef.current;
      if (!panel) return candidate;
      return {
        x: Math.min(Math.max(0, candidate.x), Math.max(0, panel.clientWidth - cardWidth)),
        y: Math.min(Math.max(0, candidate.y), Math.max(0, panel.clientHeight - cardHeight)),
      };
    },
    [mapPanelRef],
  );

  useEffect(() => {
    if (!position) return;
    const card = cardRef.current;
    if (!card) return;
    const clamped = clampPosition(position, card.offsetWidth, card.offsetHeight);
    if (clamped.x !== position.x || clamped.y !== position.y)
      onPositionChange(cardId, clamped);
  }, [cardId, clampPosition, onPositionChange, position]);

  const finishDragging = (event: ReactPointerEvent<HTMLButtonElement>) => {
    if (dragRef.current?.pointerId !== event.pointerId) return;
    dragRef.current = null;
    setDragging(false);
    if (event.currentTarget.hasPointerCapture(event.pointerId)) {
      event.currentTarget.releasePointerCapture(event.pointerId);
    }
  };

  const startDragging = (event: ReactPointerEvent<HTMLButtonElement>) => {
    if (event.button !== 0) return;
    const panel = mapPanelRef.current;
    const card = cardRef.current;
    if (!panel || !card) return;
    event.preventDefault();
    const panelBounds = panel.getBoundingClientRect();
    const cardBounds = card.getBoundingClientRect();
    const startPosition = clampPosition(
      { x: cardBounds.left - panelBounds.left, y: cardBounds.top - panelBounds.top },
      cardBounds.width,
      cardBounds.height,
    );
    dragRef.current = {
      cardHeight: cardBounds.height,
      cardWidth: cardBounds.width,
      pointerId: event.pointerId,
      startClientX: event.clientX,
      startClientY: event.clientY,
      startPosition,
    };
    onPositionChange(cardId, startPosition);
    event.currentTarget.setPointerCapture(event.pointerId);
    setDragging(true);
  };

  const drag = (event: ReactPointerEvent<HTMLButtonElement>) => {
    const current = dragRef.current;
    if (!current || current.pointerId !== event.pointerId) return;
    event.preventDefault();
    onPositionChange(
      cardId,
      clampPosition(
        {
          x: current.startPosition.x + event.clientX - current.startClientX,
          y: current.startPosition.y + event.clientY - current.startClientY,
        },
        current.cardWidth,
        current.cardHeight,
      ),
    );
  };

  return (
    <div
      className={`map-overlay-card ${className}${dragging ? " is-dragging" : ""}`}
      ref={cardRef}
      style={
        position
          ? {
              bottom: "auto",
              left: `${position.x}px`,
              margin: 0,
              right: "auto",
              top: `${position.y}px`,
            }
          : undefined
      }
    >
      <Collapsible onOpenChange={onExpandedChange} open={expanded}>
        <Card
          aria-label={ariaLabel}
          aria-labelledby={labelledBy}
          className="map-overlay-card-surface"
          role="region"
          size={size}
        >
          <CardHeader>
            <CollapsibleTrigger asChild>
              <Button className="map-overlay-card-toggle" type="button" variant="ghost">
                {title}
                <ChevronDownIcon aria-hidden="true" data-slot="map-overlay-card-chevron" />
              </Button>
            </CollapsibleTrigger>
            <CardAction className="map-overlay-card-actions">
              {action}
              <Button
                aria-label={`Move ${ariaLabel || cardId}`}
                className="map-overlay-card-drag-handle"
                onPointerCancel={finishDragging}
                onPointerDown={startDragging}
                onPointerMove={drag}
                onPointerUp={finishDragging}
                size="icon-sm"
                type="button"
                variant="ghost"
              >
                <GripVerticalIcon aria-hidden="true" />
              </Button>
            </CardAction>
          </CardHeader>
          <CollapsibleContent>
            <CardContent>{children}</CardContent>
          </CollapsibleContent>
        </Card>
      </Collapsible>
    </div>
  );
}

function MapScaleLegend({
  expanded,
  mapPanelRef,
  onExpandedChange,
  onPositionChange,
  position,
}: {
  expanded: boolean;
  mapPanelRef: RefObject<HTMLElement | null>;
  onExpandedChange: (expanded: boolean) => void;
  onPositionChange: (cardId: OverlayCardId, position: OverlayCardPosition) => void;
  position?: OverlayCardPosition;
}) {
  return (
    <MapOverlayCard
      className="map-scale-legend map-react-scale-legend"
      aria-label="Vegetation index color scale"
      cardId="vegetation"
      expanded={expanded}
      mapPanelRef={mapPanelRef}
      onExpandedChange={onExpandedChange}
      onPositionChange={onPositionChange}
      position={position}
      size="sm"
      title={<strong className="map-scale-legend-title">Vegetation index</strong>}
    >
      <div className="map-scale-legend-ramp" aria-hidden="true" />
      <div className="map-scale-legend-labels">
        <span>Low −1</span>
        <span>0</span>
        <span>High +1</span>
      </div>
    </MapOverlayCard>
  );
}

export default function MapApp() {
  const initialUiState = useRef(loadPersistedUiState()).current;
  const mapElement = useRef<HTMLDivElement | null>(null);
  const mapPanelElement = useRef<HTMLElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const fittedToData = useRef(false);
  const [mapReady, setMapReady] = useState(false);
  const [styleRevision, setStyleRevision] = useState(0);
  const [status, setStatus] = useState<Status>({
    message: "Connecting to the map services…",
    state: "ready",
  });
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [boundaries, setBoundaries] = useState<Boundary[]>([]);
  const [sensors, setSensors] = useState<Sensor[]>([]);
  const [datasetsLoaded, setDatasetsLoaded] = useState(false);
  const [boundariesLoaded, setBoundariesLoaded] = useState(false);
  const [sensorsLoaded, setSensorsLoaded] = useState(false);
  const [selectedDate, setSelectedDate] = useState<string | null>(
    initialUiState.selectedDate || null,
  );
  const [sensorsVisible, setSensorsVisible] = useState(initialUiState.sensorsVisible ?? true);
  const [basemap, setBasemap] = useState<Basemap>(initialUiState.basemap || "street");
  const appliedBasemap = useRef(basemap);
  const [viewport, setViewport] = useState<Viewport>(
    initialUiState.viewport || {
      center: DEFAULT_CENTER,
      zoom: DEFAULT_ZOOM,
    },
  );
  const [disclosures, setDisclosures] = useState<Record<string, boolean>>(
    initialUiState.disclosures || {},
  );
  const [overlayCardPositions, setOverlayCardPositions] = useState<OverlayCardPositions>(
    initialUiState.overlayCardPositions || {},
  );
  const [draggedDatasetLayerId, setDraggedDatasetLayerId] = useState<string | null>(null);
  const [dropTargetLayerId, setDropTargetLayerId] = useState<string | null>(null);

  useEffect(() => {
    if (!mapElement.current) return;
    const map = new maplibregl.Map({
      container: mapElement.current,
      center: viewport.center,
      zoom: viewport.zoom,
      style: basemapStyle(basemap),
    });
    mapRef.current = map;
    map.addControl(new maplibregl.NavigationControl(), "top-right");
    map.addControl(
      new maplibregl.ScaleControl({ maxWidth: 120, unit: "metric" }),
      "bottom-left",
    );
    let animationFrame: number | undefined;
    const saveViewport = () => {
      if (animationFrame) return;
      animationFrame = window.requestAnimationFrame(() => {
        animationFrame = undefined;
        const center = map.getCenter();
        setViewport({ center: [center.lng, center.lat], zoom: map.getZoom() });
      });
    };
    map.on("move", saveViewport);
    map.on("resize", saveViewport);
    map.on("load", () => setMapReady(true));
    return () => {
      if (animationFrame) window.cancelAnimationFrame(animationFrame);
      map.remove();
      mapRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!mapReady || !map || appliedBasemap.current === basemap) return;
    appliedBasemap.current = basemap;
    map.once("style.load", () => setStyleRevision((revision) => revision + 1));
    map.setStyle(basemapStyle(basemap));
  }, [basemap, mapReady]);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      const errors: string[] = [];
      const [datasetResult, boundaryResult, sensorResult] = await Promise.allSettled([
        fetch(STAC_SEARCH_URL, {
          credentials: "omit",
          method: "POST",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({ limit: 100 }),
        }).then(async (response) => {
          if (!response.ok) throw new Error(`STAC search returned HTTP ${response.status}`);
          return response.json();
        }),
        fetch(BOUNDARY_GEOJSON_URL, { credentials: "omit" }).then(async (response) => {
          if (!response.ok) throw new Error(`Boundary layer returned HTTP ${response.status}`);
          return response.json();
        }),
        fetch(SENSOR_GEOJSON_URL, { credentials: "omit" }).then(async (response) => {
          if (!response.ok) throw new Error(`Sensor layer returned HTTP ${response.status}`);
          return response.json();
        }),
      ]);
      if (cancelled) return;

      if (datasetResult.status === "fulfilled") {
        const features = Array.isArray(datasetResult.value.features)
          ? datasetResult.value.features
          : [];
        const next = features
          .map((feature: MapFeature) => ({ feature, asset: findRasterAsset(feature) }))
          .filter(({ asset }: { asset: unknown }) => asset)
          .map(({ feature, asset }: { feature: MapFeature; asset: any }) => {
            const kind = datasetKind(feature);
            const vegetationIndex =
              kind === "multispectral" ? "ndvi" : vegetationIndexFromFeature(feature);
            return {
              feature,
              asset,
              kind,
              date: datasetDate(feature),
              enabled: true,
              layerId: safeLayerId(feature.id),
              tileUrl: tileUrl(asset, kind, vegetationIndex),
              usesVegetationScale: usesVegetationScale(asset, kind),
              vegetationIndex,
            } satisfies Dataset;
          });
        const restored = restoreVegetationIndices(
          restoreDatasetOrder(
            restoreEnabledFeatures(
              next,
              initialUiState.enabledDatasetIds,
              initialUiState.knownDatasetIds,
            ),
            initialUiState.orderedDatasetIds,
          ),
          initialUiState.vegetationIndexByDatasetId,
        ).map((dataset) => ({
          ...dataset,
          tileUrl: tileUrl(dataset.asset, dataset.kind, dataset.vegetationIndex),
        }));
        const dates = new Set(restored.map(({ date }) => date).filter(Boolean));
        setSelectedDate(
          dates.has(initialUiState.selectedDate || "")
            ? initialUiState.selectedDate || null
            : null,
        );
        setDatasets(restored);
        setDatasetsLoaded(true);
      } else {
        errors.push(datasetResult.reason.message);
      }

      if (
        boundaryResult.status === "fulfilled" &&
        Array.isArray(boundaryResult.value.features)
      ) {
        const next = displayBoundaryFeatures(boundaryResult.value.features)
          .map((feature: MapFeature) => ({ feature, enabled: true }))
          .sort((left: Boundary, right: Boundary) =>
            String(left.feature.properties?.boundary_name).localeCompare(
              String(right.feature.properties?.boundary_name),
              undefined,
              { numeric: true },
            ),
          );
        setBoundaries(
          restoreEnabledFeatures(
            next,
            initialUiState.enabledBoundaryIds,
            initialUiState.knownBoundaryIds,
          ),
        );
        setBoundariesLoaded(true);
      } else if (boundaryResult.status === "rejected") {
        errors.push(boundaryResult.reason.message);
      }

      if (sensorResult.status === "fulfilled" && Array.isArray(sensorResult.value.features)) {
        const next = sensorResult.value.features
          .map((feature: MapFeature) => ({ feature, enabled: true }))
          .sort((left: Sensor, right: Sensor) =>
            sensorName(left.feature).localeCompare(sensorName(right.feature), undefined, {
              numeric: true,
            }),
          );
        setSensors(
          restoreEnabledFeatures(
            next,
            initialUiState.enabledSensorIds,
            initialUiState.knownSensorIds,
          ),
        );
        setSensorsLoaded(true);
      } else if (sensorResult.status === "rejected") {
        errors.push(sensorResult.reason.message);
      }

      if (errors.length) {
        setStatus({ message: `Map layer warning: ${errors.join("; ")}`, state: "error" });
      } else {
        const rasterCount =
          datasetResult.status === "fulfilled" ? datasetResult.value.features.length : 0;
        const boundaryCount =
          boundaryResult.status === "fulfilled" ? boundaryResult.value.features.length : 0;
        const sensorCount =
          sensorResult.status === "fulfilled" ? sensorResult.value.features.length : 0;
        setStatus({
          message: `${rasterCount} published raster layer${rasterCount === 1 ? "" : "s"}, ${boundaryCount} vineyard boundaries, and ${sensorCount} sensor points ready.`,
          state: "ready",
        });
      }
    };
    void load();
    return () => {
      cancelled = true;
    };
  }, [initialUiState]);

  useEffect(() => {
    persistUiState({
      basemap,
      boundaries: boundariesLoaded ? boundaries : undefined,
      datasets: datasetsLoaded ? datasets : undefined,
      disclosures,
      overlayCardPositions,
      selectedDate,
      sensors: sensorsLoaded ? sensors : undefined,
      sensorsVisible,
      viewport,
    });
  }, [
    basemap,
    boundaries,
    boundariesLoaded,
    datasets,
    datasetsLoaded,
    disclosures,
    overlayCardPositions,
    selectedDate,
    sensors,
    sensorsLoaded,
    sensorsVisible,
    viewport,
  ]);

  useEffect(() => {
    const map = mapRef.current;
    if (!mapReady || !map) return;
    for (const dataset of datasets) {
      const source = map.getSource(dataset.layerId) as
        | { setTiles?: (tiles: string[]) => void }
        | undefined;
      if (!source) {
        map.addSource(dataset.layerId, {
          type: "raster",
          tiles: [dataset.tileUrl],
          tileSize: 256,
          attribution: "IHV imagery · TiTiler",
          ...(Array.isArray(dataset.feature.bbox) ? { bounds: dataset.feature.bbox } : {}),
        } as any);
      } else {
        source.setTiles?.([dataset.tileUrl]);
      }
      if (!map.getLayer(dataset.layerId)) {
        map.addLayer({
          id: dataset.layerId,
          type: "raster",
          source: dataset.layerId,
          paint: {
            "raster-opacity": dataset.kind === "vegetation_index" ? 0.8 : 0.72,
            "raster-fade-duration": 0,
          },
        });
      }
    }
  }, [datasets, mapReady, styleRevision]);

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
  }, [datasets, mapReady, selectedDate, styleRevision]);

  useEffect(() => {
    const map = mapRef.current;
    if (!mapReady || !map || !boundaries.length) return;
    const visibleFeatures = boundaries
      .filter(({ enabled }) => enabled)
      .map(({ feature }) => feature);
    const allFeatures = boundaries.map(({ feature }) => feature);
    const source = map.getSource(BOUNDARY_SOURCE_ID) as maplibregl.GeoJSONSource | undefined;
    if (source) {
      source.setData(featureCollection(visibleFeatures) as any);
      (map.getSource(UGCS_LABEL_SOURCE_ID) as maplibregl.GeoJSONSource).setData(
        featureCollection(ugcsLabelFeatures(visibleFeatures, allFeatures)) as any,
      );
      return;
    }
    map.addSource(BOUNDARY_SOURCE_ID, {
      type: "geojson",
      data: featureCollection(visibleFeatures) as any,
    });
    map.addSource(UGCS_LABEL_SOURCE_ID, {
      type: "geojson",
      data: featureCollection(
        ugcsLabelFeatures(visibleFeatures, allFeatures),
      ) as any,
    });
    addUgcsStipplePattern(map);
    map.addLayer({
      id: "ihv-ugcs-fill",
      type: "fill",
      source: BOUNDARY_SOURCE_ID,
      filter: ["==", ["get", "display_is_ugcs"], true],
      paint: {
        "fill-color": ["get", "display_color"],
        "fill-opacity": ["get", "display_fill_opacity"],
      },
    } as any);
    map.addLayer({
      id: "ihv-ugcs-stipple",
      type: "fill",
      source: BOUNDARY_SOURCE_ID,
      filter: ["==", ["get", "display_is_ugcs"], true],
      paint: { "fill-pattern": UGCS_STIPPLE_PATTERN_IMAGE_ID, "fill-opacity": 0.9 },
    } as any);
    map.addLayer({
      id: "ihv-ugcs-boundary-lines",
      type: "line",
      source: BOUNDARY_SOURCE_ID,
      filter: ["==", ["get", "display_is_ugcs"], true],
      paint: {
        "line-color": ["get", "display_color"],
        "line-opacity": 0.9,
        "line-width": 1.5,
      },
    } as any);
    map.addLayer({
      id: "ihv-boundary-fill",
      type: "fill",
      source: BOUNDARY_SOURCE_ID,
      filter: ["==", ["get", "display_is_ugcs"], false],
      paint: {
        "fill-color": ["get", "display_color"],
        "fill-opacity": ["get", "display_fill_opacity"],
      },
    } as any);
    map.addLayer({
      id: "ihv-boundary-lines",
      type: "line",
      source: BOUNDARY_SOURCE_ID,
      filter: ["==", ["get", "display_is_ugcs"], false],
      paint: {
        "line-color": ["get", "display_color"],
        "line-opacity": 0.9,
        "line-width": 1.5,
      },
    } as any);
    map.addLayer({
      id: "ihv-boundary-labels",
      type: "symbol",
      source: BOUNDARY_SOURCE_ID,
      filter: ["==", ["get", "display_is_ugcs"], false],
      layout: {
        "text-field": ["get", "display_name"],
        "text-size": 11,
        "text-allow-overlap": false,
      },
      paint: { "text-color": "#eef6ef", "text-halo-color": "#10231f", "text-halo-width": 1.5 },
    } as any);
    map.addLayer({
      id: "ihv-ugcs-boundary-labels",
      type: "symbol",
      source: UGCS_LABEL_SOURCE_ID,
      layout: {
        "text-field": ["get", "display_name"],
        "text-font": ["Open Sans Italic", "Arial Unicode MS Regular"],
        "text-size": 12,
        "text-anchor": ["get", "display_text_anchor"],
        "text-offset": ["get", "display_text_offset"],
        "text-allow-overlap": true,
      },
      paint: { "text-color": "#f7f0ff", "text-halo-color": "#10231f", "text-halo-width": 1.5 },
    } as any);
  }, [boundaries, mapReady, styleRevision]);

  useEffect(() => {
    const map = mapRef.current;
    if (!mapReady || !map || !sensors.length) return;
    const visibleFeatures = sensors
      .filter(({ enabled }) => enabled)
      .map(({ feature }) => feature);
    const source = map.getSource(SENSOR_SOURCE_ID) as maplibregl.GeoJSONSource | undefined;
    if (source) {
      source.setData(featureCollection(visibleFeatures) as any);
    } else {
      map.addSource(SENSOR_SOURCE_ID, {
        type: "geojson",
        data: featureCollection(visibleFeatures) as any,
      });
      map.addLayer({
        id: "ihv-sensor-points",
        type: "circle",
        source: SENSOR_SOURCE_ID,
        paint: {
          "circle-color": "#f6c453",
          "circle-opacity": 0.95,
          "circle-radius": 5,
          "circle-stroke-color": "#10231f",
          "circle-stroke-width": 1.5,
        },
      } as any);
      map.addLayer({
        id: "ihv-sensor-labels",
        type: "symbol",
        source: SENSOR_SOURCE_ID,
        layout: {
          "text-field": ["get", "label"],
          "text-size": 11,
          "text-offset": [0, 1.1],
          "text-anchor": "top",
          "text-allow-overlap": false,
        },
        paint: {
          "text-color": "#fff4c9",
          "text-halo-color": "#10231f",
          "text-halo-width": 1.5,
        },
      } as any);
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
  }, [mapReady, sensors, sensorsVisible, styleRevision, viewport]);

  useEffect(() => {
    const map = mapRef.current;
    if (!mapReady || !map) return;
    const beforeLayerId = REFERENCE_LAYER_IDS.find((layerId) => map.getLayer(layerId));
    for (const dataset of [...datasets].reverse()) {
      if (!map.getLayer(dataset.layerId)) continue;
      map.moveLayer(dataset.layerId, beforeLayerId);
    }
  }, [boundaries, datasets, mapReady, sensors, styleRevision]);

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
  }, [boundaries, datasets, datasetsLoaded, mapReady]);

  const dates = useMemo(
    () => [...new Set(datasets.map(({ date }) => date).filter(Boolean) as string[])].sort(),
    [datasets],
  );
  const activeDatasets = datasets.filter(({ enabled }) => enabled);
  const visibleDatasetCount = activeDatasets.length;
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
  const selectedBoundaryCount = boundaries.filter(({ enabled }) => enabled).length;
  const selectedSensorCount = sensors.filter(({ enabled }) => enabled).length;
  const showVegetationLegend = datasets.some(
    (dataset) =>
      dataset.enabled &&
      (!selectedDate || dataset.date === selectedDate) &&
      dataset.usesVegetationScale,
  );
  const groupedSensors = useMemo(() => {
    const groups = new Map<string, Sensor[]>();
    for (const sensor of sensors) {
      const block = sensorBlock(sensor.feature);
      groups.set(block, [...(groups.get(block) || []), sensor]);
    }
    return [...groups.entries()].sort(([left], [right]) =>
      left.localeCompare(right, undefined, { numeric: true }),
    );
  }, [sensors]);

  const accordion = (key: string, defaultExpanded = true) => ({
    collapsible: true,
    type: "single" as const,
    value: (disclosures[key] ?? defaultExpanded) ? key : "",
    onValueChange: (value: string) => {
      setDisclosures((current) => ({ ...current, [key]: value === key }));
    },
  });
  const topbarAccordion = (
    key: "panel:imagery" | "panel:boundaries" | "panel:sensors",
  ) => ({
    collapsible: true,
    type: "single" as const,
    value: (disclosures[key] ?? false) ? key : "",
    onValueChange: (value: string) => {
      const expanded = value === key;
      setDisclosures((current) => ({
        ...current,
        "panel:imagery": key === "panel:imagery" ? expanded : false,
        "panel:boundaries": key === "panel:boundaries" ? expanded : false,
        "panel:sensors": key === "panel:sensors" ? expanded : false,
      }));
    },
  });
  const overlayExpanded = (key: string, defaultExpanded = true) =>
    disclosures[key] ?? defaultExpanded;
  const setOverlayExpanded = (key: string, expanded: boolean) => {
    setDisclosures((current) => ({ ...current, [key]: expanded }));
  };
  const setOverlayCardPosition = useCallback(
    (cardId: OverlayCardId, position: OverlayCardPosition) => {
      setOverlayCardPositions((current) => {
        const previous = current[cardId];
        if (previous?.x === position.x && previous.y === position.y) return current;
        return { ...current, [cardId]: position };
      });
    },
    [],
  );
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
    <main className="app-shell">
      <header className="topbar">
        <div className="brand">
          <p className="eyebrow">IHV-CENIC Precision Agriculture Project</p>
          <p className="lede">Explore imagery and sensor data from the catalog.</p>
        </div>

        <nav className="topbar-menu" aria-label="Map layer controls">
          <Accordion className="panel filter-panel" {...topbarAccordion("panel:imagery")}>
            <AccordionItem className="border-none" value="panel:imagery">
              <AccordionTrigger className="panel-heading py-0 hover:no-underline">
                <span className="accordion-title">Imagery layers</span>
                <span className="count" aria-live="polite">
                  {visibleDatasetCount}/{datasets.length}
                </span>
              </AccordionTrigger>
              <AccordionContent className="filter-panel-content pb-0">
                <p className="status" role="status" data-state={status.state}>
                  {status.message}
                </p>
                <ButtonGroup
                  className="selection-actions imagery-selection-actions"
                  aria-label="Imagery selection actions"
                >
                  <Button
                    size="xs"
                    type="button"
                    variant="outline"
                    onClick={() =>
                      setDatasets((current) =>
                        current.map((dataset) => ({ ...dataset, enabled: true })),
                      )
                    }
                  >
                    All
                  </Button>
                  <Button
                    size="xs"
                    type="button"
                    variant="outline"
                    onClick={() =>
                      setDatasets((current) =>
                        current.map((dataset) => ({ ...dataset, enabled: false })),
                      )
                    }
                  >
                    None
                  </Button>
                  <Button
                    size="xs"
                    type="button"
                    variant="outline"
                    onClick={() =>
                      setDatasets((current) =>
                        current.map((dataset) => ({ ...dataset, enabled: !dataset.enabled })),
                      )
                    }
                  >
                    Invert
                  </Button>
                </ButtonGroup>
                {datasets.length ? (
                  <div className="dataset-groups">
                    {activeDatasets.length ? (
                      <section className="dataset-draw-order">
                        <p className="dataset-draw-order-heading">
                          Active Layers · top renders on top
                        </p>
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
                                    className="dataset-order-handle"
                                    aria-label="Drag to change draw order"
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
                          {...accordion(accordionKey)}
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
                                          updateDatasetEnabled(
                                            dataset.layerId,
                                            checked === true,
                                          )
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
                                                ({ value, label }) => (
                                                  <option key={value} value={value}>
                                                    {label}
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
                  </div>
                ) : (
                  <p className="empty-state">
                    No browser-loadable raster assets are registered yet.
                  </p>
                )}
              </AccordionContent>
            </AccordionItem>
          </Accordion>

          <Accordion className="panel filter-panel" {...topbarAccordion("panel:boundaries")}>
            <AccordionItem className="border-none" value="panel:boundaries">
              <AccordionTrigger className="panel-heading py-0 hover:no-underline">
                <span className="accordion-title">
                  <span>Boundaries</span>
                  <span className="count" aria-live="polite">
                    {selectedBoundaryCount}/{boundaries.length}
                  </span>
                </span>
              </AccordionTrigger>
              <AccordionContent className="filter-panel-content pb-0">
                <ButtonGroup
                  className="selection-actions boundary-selection-actions"
                  aria-label="Boundary selection actions"
                >
                        <Button
                          size="xs"
                          type="button"
                          variant="outline"
                          onClick={() =>
                            setBoundaries((current) =>
                              current.map((item) => ({ ...item, enabled: true })),
                            )
                          }
                        >
                          All
                        </Button>
                        <Button
                          size="xs"
                          type="button"
                          variant="outline"
                          onClick={() =>
                            setBoundaries((current) =>
                              current.map((item) => ({ ...item, enabled: false })),
                            )
                          }
                        >
                          None
                        </Button>
                        <Button
                          size="xs"
                          type="button"
                          variant="outline"
                          onClick={() =>
                            setBoundaries((current) =>
                              current.map((item) => ({ ...item, enabled: !item.enabled })),
                            )
                          }
                        >
                          Invert
                        </Button>
                </ButtonGroup>
                <div className="boundary-list">
                        {boundaries.filter(({ feature }) =>
                          UGCS_BOUNDARY_NAMES.has(feature.properties.boundary_name),
                        ).length > 0 && (
                          <Accordion
                            className="boundary-subgroup"
                            {...accordion("boundary-group:ugcs")}
                          >
                            <AccordionItem className="border-none" value="boundary-group:ugcs">
                              <AccordionTrigger className="hover:no-underline">
                                <span className="accordion-title">
                                  <span>UGCS</span>
                                  <span className="group-count">
                                    {
                                      boundaries.filter(({ feature }) =>
                                        UGCS_BOUNDARY_NAMES.has(
                                          feature.properties.boundary_name,
                                        ),
                                      ).length
                                    }
                                  </span>
                                </span>
                              </AccordionTrigger>
                              <AccordionContent className="pb-0">
                                <div className="boundary-list boundary-subgroup-list">
                                  {boundaries
                                    .filter(({ feature }) =>
                                      UGCS_BOUNDARY_NAMES.has(
                                        feature.properties.boundary_name,
                                      ),
                                    )
                                    .map((boundary) => {
                                      const controlId = `boundary-${String(boundary.feature.id).replace(/[^a-z0-9_-]/gi, "-")}`;
                                      return (
                                        <Label
                                          className="boundary-control"
                                          htmlFor={controlId}
                                          key={String(boundary.feature.id)}
                                        >
                                          <Checkbox
                                            checked={boundary.enabled}
                                            id={controlId}
                                            onCheckedChange={(checked) =>
                                              setBoundaries((current) =>
                                                current.map((item) =>
                                                  item.feature.id === boundary.feature.id
                                                    ? { ...item, enabled: checked === true }
                                                    : item,
                                                ),
                                              )
                                            }
                                          />
                                          <span>
                                            {boundary.feature.properties.display_name ||
                                              boundary.feature.properties.boundary_name}
                                          </span>
                                        </Label>
                                      );
                                    })}
                                </div>
                              </AccordionContent>
                            </AccordionItem>
                          </Accordion>
                        )}
                        {boundaries
                          .filter(
                            ({ feature }) =>
                              !UGCS_BOUNDARY_NAMES.has(feature.properties.boundary_name),
                          )
                          .map((boundary) => {
                            const controlId = `boundary-${String(boundary.feature.id).replace(/[^a-z0-9_-]/gi, "-")}`;
                            return (
                              <Label
                                className="boundary-control"
                                htmlFor={controlId}
                                key={String(boundary.feature.id)}
                              >
                                <Checkbox
                                  checked={boundary.enabled}
                                  id={controlId}
                                  onCheckedChange={(checked) =>
                                    setBoundaries((current) =>
                                      current.map((item) =>
                                        item.feature.id === boundary.feature.id
                                          ? { ...item, enabled: checked === true }
                                          : item,
                                      ),
                                    )
                                  }
                                />
                                <span>
                                  {boundary.feature.properties.display_name ||
                                    boundary.feature.properties.boundary_name}
                                </span>
                              </Label>
                            );
                          })}
                </div>
              </AccordionContent>
            </AccordionItem>
          </Accordion>

          <Accordion className="panel filter-panel" {...topbarAccordion("panel:sensors")}>
            <AccordionItem className="border-none" value="panel:sensors">
              <AccordionTrigger className="panel-heading py-0 hover:no-underline">
                <span className="accordion-title">
                  <span>Sensors</span>
                  <span className="count" aria-live="polite">
                    {selectedSensorCount}/{sensors.length}
                  </span>
                </span>
              </AccordionTrigger>
              <AccordionContent className="filter-panel-content pb-0">
                <ButtonGroup
                  className="selection-actions sensor-selection-actions"
                  aria-label="Sensor selection actions"
                >
                        <Button
                          size="xs"
                          type="button"
                          variant="outline"
                          onClick={() =>
                            setSensors((current) =>
                              current.map((item) => ({ ...item, enabled: true })),
                            )
                          }
                        >
                          All
                        </Button>
                        <Button
                          size="xs"
                          type="button"
                          variant="outline"
                          onClick={() =>
                            setSensors((current) =>
                              current.map((item) => ({ ...item, enabled: false })),
                            )
                          }
                        >
                          None
                        </Button>
                        <Button
                          size="xs"
                          type="button"
                          variant="outline"
                          onClick={() =>
                            setSensors((current) =>
                              current.map((item) => ({ ...item, enabled: !item.enabled })),
                            )
                          }
                        >
                          Invert
                        </Button>
                </ButtonGroup>
                <Label className="layer-control" htmlFor="show-selected-sensors">
                        <Switch
                          checked={sensorsVisible}
                          id="show-selected-sensors"
                          onCheckedChange={setSensorsVisible}
                        />
                        <span>
                          <span className="dataset-name">Show selected sensors</span>
                          <span className="dataset-meta">
                            {selectedSensorCount} of {sensors.length} sensors selected
                          </span>
                        </span>
                </Label>
                <div className="sensor-list">
                        {groupedSensors.map(([block, group]) => {
                          const key = `sensor-block:${block}`;
                          return (
                            <Accordion
                              className="sensor-subgroup"
                              key={block}
                              {...accordion(key)}
                            >
                              <AccordionItem className="border-none" value={key}>
                                <AccordionTrigger className="hover:no-underline">
                                  <span className="accordion-title">
                                    <span>{block}</span>
                                    <span className="group-count">
                                      {group.filter(({ enabled }) => enabled).length}/
                                      {group.length}
                                    </span>
                                  </span>
                                </AccordionTrigger>
                                <AccordionContent className="pb-0">
                                  <div className="sensor-list sensor-subgroup-list">
                                    {group.map((sensor) => {
                                      const controlId = `sensor-${String(sensor.feature.id).replace(/[^a-z0-9_-]/gi, "-")}`;
                                      return (
                                        <Label
                                          className="sensor-control"
                                          htmlFor={controlId}
                                          key={String(sensor.feature.id)}
                                        >
                                          <Checkbox
                                            checked={sensor.enabled}
                                            id={controlId}
                                            onCheckedChange={(checked) =>
                                              setSensors((current) =>
                                                current.map((item) =>
                                                  item.feature.id === sensor.feature.id
                                                    ? { ...item, enabled: checked === true }
                                                    : item,
                                                ),
                                              )
                                            }
                                          />
                                          <span>
                                            <span className="dataset-name">
                                              {sensorName(sensor.feature)}
                                            </span>
                                            <span className="dataset-meta">
                                              {sensor.feature.properties.description ||
                                                sensor.feature.properties.label ||
                                                ""}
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
              </AccordionContent>
            </AccordionItem>
          </Accordion>
        </nav>
      </header>

      <section
        className="map-panel"
        aria-label="Interactive vineyard map"
        ref={mapPanelElement}
      >
        <div className="map" ref={mapElement} />
        <div aria-label="Basemap" className="basemap-control" role="group">
          <span className="basemap-control-label">Basemap</span>
          <ButtonGroup aria-label="Basemap options">
            {(Object.entries(BASEMAPS) as [Basemap, (typeof BASEMAPS)[Basemap]][]).map(
              ([key, definition]) => (
                <Button
                  aria-pressed={basemap === key}
                  key={key}
                  onClick={() => setBasemap(key)}
                  size="xs"
                  type="button"
                  variant={basemap === key ? "default" : "outline"}
                >
                  {definition.label}
                </Button>
              ),
            )}
          </ButtonGroup>
        </div>
        {showVegetationLegend && (
          <MapScaleLegend
            expanded={overlayExpanded("overlay:vegetation")}
            mapPanelRef={mapPanelElement}
            onExpandedChange={(expanded) => setOverlayExpanded("overlay:vegetation", expanded)}
            onPositionChange={setOverlayCardPosition}
            position={overlayCardPositions.vegetation}
          />
        )}
        {dates.length > 0 && (
          <MapOverlayCard
            action={
              <Button
                onClick={() => setSelectedDate(null)}
                size="sm"
                type="button"
                variant="outline"
              >
                Show all dates
              </Button>
            }
            cardId="timeline"
            className="timeline"
            expanded={overlayExpanded("overlay:timeline")}
            labelledBy="timeline-heading"
            mapPanelRef={mapPanelElement}
            onExpandedChange={(expanded) => setOverlayExpanded("overlay:timeline", expanded)}
            onPositionChange={setOverlayCardPosition}
            position={overlayCardPositions.timeline}
            title={
              <div>
                <p className="eyebrow">Capture date</p>
                <h2 id="timeline-heading">Imagery timeline</h2>
              </div>
            }
          >
            <Slider
              aria-label="Select imagery date"
              max={dates.length - 1}
              min={0}
              onValueChange={(values) => {
                const dateIndex = values[0];
                if (dateIndex !== undefined) setSelectedDate(dates[dateIndex]);
              }}
              step={1}
              value={[selectedDate ? dates.indexOf(selectedDate) : dates.length - 1]}
            />
            <div className="timeline-dates">
              {dates.map((date) => (
                <span aria-label={`Imagery available ${date}`} key={date} title={date} />
              ))}
            </div>
            <p className="timeline-selection">
              {selectedDate
                ? `${selectedDate} · ${datasets.filter((dataset) => dataset.date === selectedDate).length} layer(s)`
                : `All ${dates.length} imagery dates`}
            </p>
          </MapOverlayCard>
        )}
        <div className="map-attribution">
          {BASEMAPS[basemap].attribution} · Imagery © IHV
        </div>
      </section>
    </main>
  );
}
