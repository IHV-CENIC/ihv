/** Compose the public map's persisted state, focused control surfaces, and MapLibre hooks. */

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Slider } from "@mui/base/Slider";
import { MapIcon } from "lucide-react";

import { Button } from "@/components/ui/button";
import { ButtonGroup } from "@/components/ui/button-group";

import { BoundaryControls } from "./components/BoundaryControls";
import { ActiveLayerStack } from "./components/ActiveLayerStack";
import { ImageryControls } from "./components/ImageryControls";
import { MapOverlayCard } from "./components/MapOverlayCard";
import { SensorControls } from "./components/SensorControls";
import { DEFAULT_CENTER, DEFAULT_ZOOM, BASEMAPS } from "./mapConfig";
import { useMapCatalogData } from "./hooks/useMapCatalogData";
import { useMapLayerSync } from "./hooks/useMapLayerSync";
import { useMapRuntime } from "./hooks/useMapRuntime";
import { useMapVegetationScaleControl } from "./hooks/useMapVegetationScaleControl";
import type {
  Basemap,
  DatasetGrouping,
  DatasetSort,
  DatasetSortDirection,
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
  const [basemapMenuOpen, setBasemapMenuOpen] = useState(false);
  const [viewport, setViewport] = useState<Viewport>(initialViewport);
  const [disclosures, setDisclosures] = useState<Record<string, boolean>>(
    initialUiState.disclosures || {},
  );
  const [imageryGrouping, setImageryGrouping] = useState<DatasetGrouping>(
    initialUiState.imageryGrouping || "type",
  );
  const [imagerySort, setImagerySort] = useState<DatasetSort>(
    initialUiState.imagerySort || "date",
  );
  const [imagerySortDirection, setImagerySortDirection] = useState<DatasetSortDirection>(
    initialUiState.imagerySortDirection || "ascending",
  );
  const [overlayCardPositions, setOverlayCardPositions] = useState<OverlayCardPositions>(
    initialUiState.overlayCardPositions || {},
  );
  const {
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
    persistUiState({
      basemap,
      boundaries: boundariesLoaded ? boundaries : undefined,
      datasets: datasetsLoaded ? datasets : undefined,
      disclosures,
      imageryGrouping,
      imagerySort,
      imagerySortDirection,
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
    imageryGrouping,
    imagerySort,
    imagerySortDirection,
    overlayCardPositions,
    selectedDate,
    sensors,
    sensorsLoaded,
    sensorsVisible,
    viewport,
  ]);

  const dates = useMemo(
    () =>
      [
        ...new Set(
          datasets.filter((dataset) => dataset.enabled).map((dataset) => dataset.date),
        ),
      ]
        .filter((date): date is string => Boolean(date))
        .sort(),
    [datasets],
  );
  useEffect(() => {
    if (!datasetsLoaded) return;
    setSelectedDate((currentDate) => {
      const savedDate = currentDate || initialUiState.selectedDate;
      return savedDate && dates.includes(savedDate) ? savedDate : (dates.at(-1) ?? null);
    });
  }, [datasetsLoaded, dates, initialUiState.selectedDate]);
  const showVegetationLegend = datasets.some(
    (dataset) =>
      dataset.enabled &&
      (!selectedDate || dataset.date === selectedDate) &&
      dataset.usesVegetationScale,
  );
  useMapVegetationScaleControl({
    mapReady,
    mapRef,
    visible: showVegetationLegend,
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

  return (
    <main className="app-shell">
      <header className="topbar">
        <div className="brand">
          <p className="eyebrow">IHV-CENIC Precision Agriculture Project</p>
          <p className="lede">Explore imagery and sensor data from the catalog.</p>
        </div>
        <nav aria-label="Map layer controls" className="topbar-menu">
          <a className="workspace-link" href="/field-capture">
            Field workspace
          </a>
          <ImageryControls
            datasets={datasets}
            disclosures={disclosures}
            grouping={imageryGrouping}
            setDatasets={setDatasets}
            setDisclosures={setDisclosures}
            setGrouping={setImageryGrouping}
            setSort={setImagerySort}
            setSortDirection={setImagerySortDirection}
            sort={imagerySort}
            sortDirection={imagerySortDirection}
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
        <div className="basemap-control">
          <Button
            aria-controls="basemap-options"
            aria-expanded={basemapMenuOpen}
            aria-label="Choose basemap"
            className="basemap-control-toggle"
            onClick={() => setBasemapMenuOpen((open) => !open)}
            size="icon"
            title="Choose basemap"
            type="button"
            variant="outline"
          >
            <MapIcon aria-hidden="true" />
          </Button>
          {basemapMenuOpen ? (
            <ButtonGroup
              aria-label="Basemap options"
              className="basemap-control-options"
              id="basemap-options"
              orientation="vertical"
            >
              {(Object.entries(BASEMAPS) as [Basemap, (typeof BASEMAPS)[Basemap]][]).map(
                ([key, definition]) => (
                  <Button
                    aria-pressed={basemap === key}
                    className="basemap-control-option"
                    key={key}
                    onClick={() => {
                      setBasemap(key);
                      setBasemapMenuOpen(false);
                    }}
                    size="sm"
                    type="button"
                    variant="outline"
                  >
                    {definition.label}
                  </Button>
                ),
              )}
            </ButtonGroup>
          ) : null}
        </div>
        {datasets.some((dataset) => dataset.enabled) ? (
          <MapOverlayCard
            ariaLabel="Active layers draw order"
            cardId="activeLayers"
            className="active-layers"
            expanded={overlayExpanded("overlay:active-layers")}
            labelledBy="active-layers-heading"
            mapPanelRef={mapPanelElement}
            onExpandedChange={(expanded) =>
              setOverlayExpanded("overlay:active-layers", expanded)
            }
            onPositionChange={setOverlayCardPosition}
            position={overlayCardPositions.activeLayers}
            title={
              <div>
                <p className="eyebrow">Imagery draw order</p>
                <h2 id="active-layers-heading">Active Layers</h2>
              </div>
            }
          >
            <ActiveLayerStack datasets={datasets} setDatasets={setDatasets} />
          </MapOverlayCard>
        ) : null}
        {dates.length ? (
          <MapOverlayCard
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
              aria-valuetext={selectedDate || dates.at(-1)}
              max={dates.length - 1}
              min={0}
              onChange={(_, value) => {
                const dateIndex = Array.isArray(value) ? value[0] : value;
                const date = dateIndex === undefined ? undefined : dates[dateIndex];
                if (date) setSelectedDate(date);
              }}
              step={1}
              value={selectedDate ? dates.indexOf(selectedDate) : dates.length - 1}
            />
            <div className="timeline-dates">
              {dates.map((date) => (
                <span
                  aria-label={`Enabled imagery available ${date}`}
                  key={date}
                  title={date}
                />
              ))}
            </div>
            <p className="timeline-selection">
              {selectedDate
                ? `${selectedDate} · ${datasets.filter((dataset) => dataset.enabled && dataset.date === selectedDate).length} enabled layer(s)`
                : "No enabled imagery dates"}
            </p>
          </MapOverlayCard>
        ) : null}
      </section>
    </main>
  );
}
