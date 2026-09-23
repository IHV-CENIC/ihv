/** Own the public map's persisted React state and catalog lifecycle. */

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { DEFAULT_CENTER, DEFAULT_ZOOM } from "../mapBasemap";
import type {
  Basemap,
  DatasetGrouping,
  DatasetSort,
  DatasetSortDirection,
  OverlayCardId,
  OverlayCardPosition,
  OverlayCardPositions,
  Viewport,
  SensorGrouping,
} from "../types";
import { loadPersistedUiState, persistUiState } from "../uiStateStorage";
import { useMapCatalogData } from "./useMapCatalogData";

/**
 * Restore, update, and persist the state shared by the public map shell and its controls.
 *
 * Catalog records are loaded through their focused lifecycle hook, while this owner keeps the
 * persisted browser preferences, timeline validity, overlay placement, and derived display
 * gates synchronized around those records.
 */
export function useMapAppState() {
  const initialUiState = useRef(loadPersistedUiState()).current;
  const initialViewport = useRef<Viewport>(
    initialUiState.viewport || { center: DEFAULT_CENTER, zoom: DEFAULT_ZOOM },
  ).current;
  const [selectedDate, setSelectedDate] = useState<string | null>(
    initialUiState.selectedDate || null,
  );
  const [sensorGrouping, setSensorGrouping] = useState<SensorGrouping>(
    initialUiState.sensorGrouping || "block",
  );
  const [sensorsVisible, setSensorsVisible] = useState(initialUiState.sensorsVisible ?? true);
  const [basemap, setBasemap] = useState<Basemap>(initialUiState.basemap || "street");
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
      sensorGrouping,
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
    sensorGrouping,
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

  const overlayExpanded = useCallback(
    (key: string, defaultExpanded = true) => disclosures[key] ?? defaultExpanded,
    [disclosures],
  );
  const setOverlayExpanded = useCallback((key: string, expanded: boolean) => {
    setDisclosures((current) => ({ ...current, [key]: expanded }));
  }, []);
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

  const enabledDatasetCount = datasets.filter(({ enabled }) => enabled).length;
  const showVegetationLegend = datasets.some(
    (dataset) =>
      dataset.enabled &&
      (!selectedDate || dataset.date === selectedDate) &&
      dataset.usesVegetationScale,
  );

  return {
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
  };
}
