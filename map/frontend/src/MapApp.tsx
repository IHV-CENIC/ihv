/** Compose the public map shell, focused control surfaces, and MapLibre lifecycle hooks. */

import { lazy, Suspense, useCallback, useRef, useState } from "react";
import { MapIcon, MapPinIcon, XIcon } from "lucide-react";

import { Button } from "@/components/ui/button";
import { ButtonGroup } from "@/components/ui/button-group";

import { BoundaryControls } from "./components/BoundaryControls";
import { ActiveLayerStack } from "./components/ActiveLayerStack";
import { ImageryControls } from "./components/ImageryControls";
import { MapOverlayCard } from "./components/MapOverlayCard";
import { ScoutPublicMapControls } from "./components/ScoutPublicMapControls";
import { SensorControls } from "./components/SensorControls";
import { SensorOverlayControls } from "./components/SensorOverlayControls";
import { SplatControls } from "./components/SplatControls";
import { TimelineControl } from "./components/TimelineControl";
import { VegetationIndexHelpDialog } from "./components/VegetationIndexHelpDialog";
import { useInitialMapFit } from "./hooks/useInitialMapFit";
import { useActiveLayerDisplay } from "./hooks/useActiveLayerDisplay";
import { useMapAppState } from "./hooks/useMapAppState";
import { useMapCatalogLayerSync } from "./hooks/useMapCatalogLayerSync";
import { useMapReferenceLayerSync } from "./hooks/useMapReferenceLayerSync";
import { useMapRuntime } from "./hooks/useMapRuntime";
import { useSensorOverlay } from "./hooks/useSensorOverlay";
import { useSensorHistoryMapClicks } from "./hooks/useSensorHistoryMapClicks";
import {
  overlayFromChart,
  type ChartedDeviceColors,
  type SensorOverlaySelection,
} from "./sensorView";
import { useMapVegetationScaleControl } from "./hooks/useMapVegetationScaleControl";
import { BASEMAPS } from "./mapBasemap";
import type { Basemap, SensorHistoryFocus } from "./types";

const SensorHistoryDialog = lazy(() => import("./components/SensorHistoryDialog"));

export default function MapApp() {
  const mapElement = useRef<HTMLDivElement | null>(null);
  const mapPanelElement = useRef<HTMLElement | null>(null);
  const [basemapMenuOpen, setBasemapMenuOpen] = useState(false);
  // Undefined keeps the dialog closed. Null opens it without a map focus.
  const [sensorHistoryFocus, setSensorHistoryFocus] = useState<
    SensorHistoryFocus | null | undefined
  >(undefined);
  const [vegetationHelpOpen, setVegetationHelpOpen] = useState(false);
  const [sensorOverlaySelection, setSensorOverlaySelection] =
    useState<SensorOverlaySelection | null>(null);
  const {
    catalog: {
      boundaries,
      datasets,
      datasetsLoaded,
      sensors,
      setBoundaries,
      setDatasets,
      setSensors,
      status,
    },
    controls: {
      basemap,
      disclosures,
      imageryGrouping,
      imagerySort,
      imagerySortDirection,
      overlayCardPositions,
      overlayExpanded,
      sensorGrouping,
      sensorsVisible,
      setBasemap,
      setDisclosures,
      setImageryGrouping,
      setImagerySort,
      setImagerySortDirection,
      setOverlayCardPosition,
      setOverlayExpanded,
      setSensorGrouping,
      setSensorsVisible,
    },
    initialViewport,
    setViewport,
    showVegetationLegend,
    timeline: { dates, selectedDate, setSelectedDate },
    viewport,
  } = useMapAppState();
  const layerDisplay = useActiveLayerDisplay();
  const layerVisible = (id: string) =>
    id === "sensors" ? sensorsVisible : layerDisplay.isVisible(id);
  const setLayerVisibility = (id: string, visible: boolean) => {
    if (id === "sensors") setSensorsVisible(visible);
    else layerDisplay.setVisibility(id, visible);
  };
  const setAllLayerVisibility = (operation: "all" | "none" | "invert") => {
    layerDisplay.setManyVisible(
      [
        "scout",
        "boundaries",
        ...datasets.filter((dataset) => dataset.enabled).map((dataset) => dataset.layerId),
      ],
      operation,
    );
    setSensorsVisible((current) =>
      operation === "all" ? true : operation === "none" ? false : !current,
    );
  };
  const { mapReady, mapRef, styleRevision } = useMapRuntime({
    basemap,
    initialViewport,
    mapElement,
    onViewportChange: setViewport,
  });

  useMapCatalogLayerSync({
    datasets,
    isVisible: layerDisplay.isVisible,
    mapReady,
    mapRef,
    selectedDate,
    opacity: layerDisplay.opacity,
    styleRevision,
  });
  const sensorOverlay = useSensorOverlay(sensorOverlaySelection, sensors);
  // Chart colors of the devices in the last loaded history chart, by inventory device name.
  const [chartedDevices, setChartedDevices] = useState<ChartedDeviceColors>(() => new Map());
  useMapReferenceLayerSync({
    boundaries,
    boundariesVisible: layerDisplay.isVisible("boundaries"),
    boundaryOpacity: layerDisplay.opacity("boundaries"),
    mapReady,
    mapRef,
    sensors,
    sensorsVisible,
    chartedDevices,
    sensorOverlay: sensorOverlay.overlay,
    sensorOverlayBlocks: sensorOverlay.blocks,
    sensorOpacity: layerDisplay.opacity("sensors"),
    styleRevision,
    viewport,
  });
  useInitialMapFit({ boundaries, datasets, datasetsLoaded, mapReady, mapRef });
  useSensorHistoryMapClicks({
    blocksShaded: Boolean(sensorOverlay.blocks),
    mapReady,
    mapRef,
    onOpen: setSensorHistoryFocus,
    sensors,
  });

  const openVegetationHelp = useCallback(() => setVegetationHelpOpen(true), []);
  useMapVegetationScaleControl({
    helpOpen: vegetationHelpOpen,
    mapReady,
    mapRef,
    onOpenHelp: openVegetationHelp,
    visible: showVegetationLegend,
  });

  return (
    <main className="app-shell">
      <header className="topbar">
        <div className="brand">
          <div className="brand-copy">
            <p className="eyebrow">IHV-CENIC Precision Agriculture Project</p>
            <p className="lede">Explore imagery and sensor data from the catalog.</p>
          </div>
          <img
            alt="CENIC and Iron Horse Vineyards"
            className="co-brand-lockup"
            src="/cenic-iron-horse-dark-header.png"
          />
        </div>
        <nav aria-label="Map layer controls" className="topbar-menu">
          <Button asChild className="workspace-link" size="sm" variant="secondary">
            <a aria-label="Open Scout workspace" href="/field-capture">
              <MapPinIcon aria-hidden="true" />
              Workspace
            </a>
          </Button>
          <ScoutPublicMapControls
            disclosures={disclosures}
            mapReady={mapReady}
            mapRef={mapRef}
            setDisclosures={setDisclosures}
            styleRevision={styleRevision}
            visible={layerDisplay.isVisible("scout")}
            setVisible={(visible) => layerDisplay.setVisibility("scout", visible)}
            opacity={layerDisplay.opacity("scout")}
          />
          <ImageryControls
            datasets={datasets}
            disclosures={disclosures}
            grouping={imageryGrouping}
            onShowActiveLayers={() => {
              setOverlayExpanded("overlay:active-layers-visible", true);
              setOverlayExpanded("overlay:active-layers", true);
              setOverlayCardPosition("activeLayers", { x: 12, y: 12 });
            }}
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
          <SplatControls disclosures={disclosures} setDisclosures={setDisclosures} />
          <SensorControls
            hasChartedDevices={chartedDevices.size > 0}
            onClearChartedDevices={() => setChartedDevices(new Map())}
            onOpenHistory={setSensorHistoryFocus}
            overlayControls={
              <SensorOverlayControls
                selection={sensorOverlaySelection}
                setSelection={setSensorOverlaySelection}
                state={sensorOverlay}
              />
            }
            grouping={sensorGrouping}
            setGrouping={setSensorGrouping}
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
        {overlayExpanded("overlay:active-layers-visible", true) ? (
          <MapOverlayCard
            action={
              <Button
                aria-label="Hide active layers"
                onClick={() => setOverlayExpanded("overlay:active-layers-visible", false)}
                size="icon-sm"
                variant="ghost"
              >
                <XIcon aria-hidden="true" />
              </Button>
            }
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
            title={<h2 id="active-layers-heading">Active Layers</h2>}
          >
            <ActiveLayerStack
              datasets={datasets}
              isVisible={layerVisible}
              opacity={layerDisplay.opacity}
              onBulkVisibility={setAllLayerVisibility}
              onOpacityChange={layerDisplay.setOpacity}
              onVisibilityChange={setLayerVisibility}
              setDatasets={setDatasets}
            />
          </MapOverlayCard>
        ) : null}
        {dates.length ? (
          <TimelineControl
            dates={dates}
            selectedDate={selectedDate}
            setSelectedDate={setSelectedDate}
          />
        ) : null}
        {sensorHistoryFocus !== undefined ? (
          <Suspense
            fallback={
              <p role="status" className="sensor-history-opening">
                Opening sensor history…
              </p>
            }
          >
            <SensorHistoryDialog
              focus={sensorHistoryFocus}
              onChartDevices={setChartedDevices}
              onClose={() => setSensorHistoryFocus(undefined)}
              onShare={(chart) =>
                setSensorOverlaySelection((current) =>
                  overlayFromChart(current, chart, sensorOverlay.overlay),
                )
              }
              overlay={sensorOverlay.overlay}
              overlaySelection={sensorOverlaySelection}
            />
          </Suspense>
        ) : null}
        <VegetationIndexHelpDialog
          onOpenChange={setVegetationHelpOpen}
          open={vegetationHelpOpen}
        />
      </section>
    </main>
  );
}
