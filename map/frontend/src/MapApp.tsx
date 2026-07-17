/** Compose the public map's persisted state, focused control surfaces, and MapLibre hooks. */

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { ButtonGroup } from "@/components/ui/button-group";
import { Slider } from "@/components/ui/slider";

import { BoundaryControls } from "./components/BoundaryControls";
import { ImageryControls } from "./components/ImageryControls";
import { MapOverlayCard, MapScaleLegend } from "./components/MapOverlayCard";
import { SensorControls } from "./components/SensorControls";
import { DEFAULT_CENTER, DEFAULT_ZOOM, BASEMAPS } from "./mapConfig";
import { useMapCatalogData } from "./hooks/useMapCatalogData";
import { useMapLayerSync } from "./hooks/useMapLayerSync";
import { useMapRuntime } from "./hooks/useMapRuntime";
import type {
  Basemap,
  OverlayCardId,
  OverlayCardPosition,
  OverlayCardPositions,
  Viewport,
} from "./types";
import { loadPersistedUiState, persistUiState } from "./uiState";

export default function MapApp() {
  const initialUiState = useRef(loadPersistedUiState()).current;
  const initialViewport = useRef<Viewport>(
    initialUiState.viewport || { center: DEFAULT_CENTER, zoom: DEFAULT_ZOOM },
  ).current;
  const mapElement = useRef<HTMLDivElement | null>(null);
  const mapPanelElement = useRef<HTMLElement | null>(null);
  const [selectedDate, setSelectedDate] = useState<string | null>(
    initialUiState.selectedDate || null,
  );
  const [sensorsVisible, setSensorsVisible] = useState(initialUiState.sensorsVisible ?? true);
  const [basemap, setBasemap] = useState<Basemap>(initialUiState.basemap || "street");
  const [viewport, setViewport] = useState<Viewport>(initialViewport);
  const [disclosures, setDisclosures] = useState<Record<string, boolean>>(
    initialUiState.disclosures || {},
  );
  const [overlayCardPositions, setOverlayCardPositions] = useState<OverlayCardPositions>(
    initialUiState.overlayCardPositions || {},
  );
  const {
    availableDates,
    boundaries,
    boundariesLoaded,
    datasets,
    datasetsLoaded,
    sensors,
    sensorsLoaded,
    setBoundaries,
    setDatasets,
    setSensors,
    status,
  } = useMapCatalogData(initialUiState);
  const { mapReady, mapRef, styleRevision } = useMapRuntime({
    basemap,
    initialViewport,
    mapElement,
    onViewportChange: setViewport,
  });

  useMapLayerSync({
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
  });

  useEffect(() => {
    if (!datasetsLoaded) return;
    const savedDate = initialUiState.selectedDate || "";
    setSelectedDate(availableDates.has(savedDate) ? savedDate : null);
  }, [availableDates, datasetsLoaded, initialUiState.selectedDate]);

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

  const dates = useMemo(() => [...availableDates].sort(), [availableDates]);
  const showVegetationLegend = datasets.some(
    (dataset) =>
      dataset.enabled &&
      (!selectedDate || dataset.date === selectedDate) &&
      dataset.usesVegetationScale,
  );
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

  return (
    <main className="app-shell">
      <header className="topbar">
        <div className="brand">
          <p className="eyebrow">IHV-CENIC Precision Agriculture Project</p>
          <p className="lede">Explore imagery and sensor data from the catalog.</p>
        </div>
        <nav aria-label="Map layer controls" className="topbar-menu">
          <ImageryControls
            datasets={datasets}
            disclosures={disclosures}
            setDatasets={setDatasets}
            setDisclosures={setDisclosures}
            status={status}
          />
          <BoundaryControls
            boundaries={boundaries}
            disclosures={disclosures}
            setBoundaries={setBoundaries}
            setDisclosures={setDisclosures}
          />
          <SensorControls
            disclosures={disclosures}
            sensors={sensors}
            sensorsVisible={sensorsVisible}
            setDisclosures={setDisclosures}
            setSensors={setSensors}
            setSensorsVisible={setSensorsVisible}
          />
        </nav>
      </header>

      <section
        aria-label="Interactive vineyard map"
        className="map-panel"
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
        {showVegetationLegend ? (
          <MapScaleLegend
            expanded={overlayExpanded("overlay:vegetation")}
            mapPanelRef={mapPanelElement}
            onExpandedChange={(expanded) => setOverlayExpanded("overlay:vegetation", expanded)}
            onPositionChange={setOverlayCardPosition}
            position={overlayCardPositions.vegetation}
          />
        ) : null}
        {dates.length ? (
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
        ) : null}
        <div className="map-attribution">{BASEMAPS[basemap].attribution} · Imagery © IHV</div>
      </section>
    </main>
  );
}
