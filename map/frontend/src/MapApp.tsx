/** Compose the public map shell, focused control surfaces, and MapLibre lifecycle hooks. */

import { useCallback, useRef, useState } from "react";
import { MapIcon, MapPinIcon, XIcon } from "lucide-react";

import { Button } from "@/components/ui/button";
import { ButtonGroup } from "@/components/ui/button-group";

import { BoundaryControls } from "./components/BoundaryControls";
import { ActiveLayerStack } from "./components/ActiveLayerStack";
import { ImageryControls } from "./components/ImageryControls";
import { MapOverlayCard } from "./components/MapOverlayCard";
import { ScoutPublicMapControls } from "./components/ScoutPublicMapControls";
import { SensorControls } from "./components/SensorControls";
import { TimelineControl } from "./components/TimelineControl";
import { VegetationIndexHelpDialog } from "./components/VegetationIndexHelpDialog";
import { useInitialMapFit } from "./hooks/useInitialMapFit";
import { useMapAppState } from "./hooks/useMapAppState";
import { useMapCatalogLayerSync } from "./hooks/useMapCatalogLayerSync";
import { useMapReferenceLayerSync } from "./hooks/useMapReferenceLayerSync";
import { useMapRuntime } from "./hooks/useMapRuntime";
import { useMapVegetationScaleControl } from "./hooks/useMapVegetationScaleControl";
import { BASEMAPS } from "./mapBasemap";
import type { Basemap } from "./types";

export default function MapApp() {
  const mapElement = useRef<HTMLDivElement | null>(null);
  const mapPanelElement = useRef<HTMLElement | null>(null);
  const [basemapMenuOpen, setBasemapMenuOpen] = useState(false);
  const [vegetationHelpOpen, setVegetationHelpOpen] = useState(false);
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
    enabledDatasetCount,
    initialViewport,
    setViewport,
    showVegetationLegend,
    timeline: { dates, selectedDate, setSelectedDate },
    viewport,
  } = useMapAppState();
  const { mapReady, mapRef, styleRevision } = useMapRuntime({
    basemap,
    initialViewport,
    mapElement,
    onViewportChange: setViewport,
  });

  useMapCatalogLayerSync({
    datasets,
    mapReady,
    mapRef,
    selectedDate,
    styleRevision,
  });
  useMapReferenceLayerSync({
    boundaries,
    mapReady,
    mapRef,
    sensors,
    sensorsVisible,
    styleRevision,
    viewport,
  });
  useInitialMapFit({ boundaries, datasets, datasetsLoaded, mapReady, mapRef });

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
          <SensorControls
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
        {enabledDatasetCount > 0 &&
        overlayExpanded("overlay:active-layers-visible", enabledDatasetCount > 1) ? (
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
          <TimelineControl
            dates={dates}
            selectedDate={selectedDate}
            setSelectedDate={setSelectedDate}
          />
        ) : null}
        <VegetationIndexHelpDialog
          onOpenChange={setVegetationHelpOpen}
          open={vegetationHelpOpen}
        />
      </section>
    </main>
  );
}
