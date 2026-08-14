/** Own public Scout filtering, request, selection, playback, and map-projection lifecycle. */

import { useCallback, useEffect, useMemo, useRef, useState, type RefObject } from "react";
import type * as MapLibre from "maplibre-gl";

import type {
  ScoutMedia,
  ScoutRecord,
  ScoutRecordFilters,
  ScoutTrackPoint,
} from "../fieldCaptureContracts";
import {
  listPublicScoutRecords,
  publicScoutMediaDownload,
  publicScoutRouteContext,
} from "../fieldCaptureScoutApi";
import { scoutRecordSources, type ScoutPlayback } from "../scoutRecordPresentation";
import { useScoutPublicMapLayer } from "./useScoutPublicMapLayer";

const EMPTY_FILTERS: ScoutRecordFilters = {
  dateFrom: "",
  dateTo: "",
  eventType: "",
  severity: "",
  source: "",
  userId: "",
};

type UseScoutPublicRecordsOptions = {
  mapReady: boolean;
  mapRef: RefObject<MapLibre.Map | null>;
  styleRevision: number;
};

/** Coordinate the public Scout collection while keeping the control component presentational. */
export function useScoutPublicRecords({
  mapReady,
  mapRef,
  styleRevision,
}: UseScoutPublicRecordsOptions) {
  const [filters, setFilters] = useState<ScoutRecordFilters>(EMPTY_FILTERS);
  const [records, setRecords] = useState<ScoutRecord[]>([]);
  const [selected, setSelected] = useState<ScoutRecord | null>(null);
  const [route, setRoute] = useState<ScoutTrackPoint[] | null>(null);
  const [playback, setPlayback] = useState<ScoutPlayback>(null);
  const [visible, setVisible] = useState(true);
  const [status, setStatus] = useState("Loading public Scout records…");
  const [error, setError] = useState<string | null>(null);
  const selectionVersion = useRef(0);

  useEffect(() => {
    let cancelled = false;
    setError(null);
    setStatus("Loading public Scout records…");
    void listPublicScoutRecords(filters)
      .then(({ events }) => {
        if (cancelled) return;
        setRecords(events);
        setSelected((current) =>
          current ? events.find((event) => event.event_id === current.event_id) || null : null,
        );
        setStatus(
          events.length
            ? `${events.length} public Scout records.`
            : "No public Scout records match.",
        );
      })
      .catch((requestError: unknown) => {
        if (cancelled) return;
        setError(
          requestError instanceof Error
            ? requestError.message
            : "Could not load public Scout records.",
        );
        setStatus("Public Scout records are unavailable.");
      });
    return () => {
      cancelled = true;
    };
  }, [filters]);

  const sources = useMemo(() => scoutRecordSources(records), [records]);

  const selectRecord = useCallback(async (record: ScoutRecord) => {
    const selection = selectionVersion.current + 1;
    selectionVersion.current = selection;
    setSelected(record);
    setPlayback(null);
    setRoute(null);
    setError(null);
    try {
      const points = await publicScoutRouteContext(record.event_id);
      if (selectionVersion.current === selection) setRoute(points);
    } catch (requestError) {
      if (selectionVersion.current !== selection) return;
      setError(
        requestError instanceof Error ? requestError.message : "Could not load route context.",
      );
    }
  }, []);

  useScoutPublicMapLayer({
    events: records,
    mapReady,
    mapRef,
    onSelect: (eventId) => {
      const record = records.find((event) => event.event_id === eventId);
      if (record) void selectRecord(record);
    },
    route,
    styleRevision,
    visible,
  });

  function updateFilter<Key extends keyof ScoutRecordFilters>(
    key: Key,
    value: ScoutRecordFilters[Key],
  ) {
    setFilters((current) => ({ ...current, [key]: value }));
  }

  async function showPlayback(media: ScoutMedia) {
    setError(null);
    try {
      setPlayback({ media, url: await publicScoutMediaDownload(media.media_id) });
    } catch (requestError) {
      setError(
        requestError instanceof Error ? requestError.message : "Could not open this media.",
      );
    }
  }

  return {
    clearFilters: () => setFilters(EMPTY_FILTERS),
    error,
    filters,
    playback,
    records,
    route,
    selected,
    selectRecord,
    setVisible,
    showPlayback,
    sources,
    status,
    updateFilter,
    visible,
  };
}
