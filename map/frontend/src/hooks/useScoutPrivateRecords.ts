/** Own authenticated Scout record filtering, selection, playback, route, and visibility state. */

import { useEffect, useMemo, useState } from "react";

import type {
  ScoutMedia,
  ScoutRecord,
  ScoutRecordFilters,
  ScoutTrackPoint,
} from "../fieldCaptureContracts";
import {
  listScoutRecords,
  scoutMediaDownload,
  scoutRouteContext,
  updateScoutRecordVisibility,
} from "../fieldCaptureScoutApi";
import { scoutRecordSources, type ScoutPlayback } from "../scoutRecordPresentation";

const EMPTY_FILTERS: Omit<ScoutRecordFilters, "userId"> = {
  dateFrom: "",
  dateTo: "",
  eventType: "",
  severity: "",
  source: "",
};

/** Coordinate one owner's Scout collection while keeping the panel component presentational. */
export function useScoutPrivateRecords(currentUserId: string) {
  const [filters, setFilters] = useState<ScoutRecordFilters>({
    ...EMPTY_FILTERS,
    userId: currentUserId,
  });
  const [records, setRecords] = useState<ScoutRecord[]>([]);
  const [selected, setSelected] = useState<ScoutRecord | null>(null);
  const [playback, setPlayback] = useState<ScoutPlayback>(null);
  const [route, setRoute] = useState<ScoutTrackPoint[] | null>(null);
  const [status, setStatus] = useState("Loading your scout records…");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setFilters((current) => ({ ...current, userId: currentUserId }));
  }, [currentUserId]);

  useEffect(() => {
    let cancelled = false;
    setError(null);
    setStatus("Loading your scout records…");
    void listScoutRecords(filters)
      .then(({ events }) => {
        if (cancelled) return;
        setRecords(events);
        setSelected((current) =>
          current && events.some((event) => event.event_id === current.event_id)
            ? current
            : null,
        );
        setPlayback(null);
        setRoute(null);
        setStatus(
          events.length ? `${events.length} scout records.` : "No scout records match.",
        );
      })
      .catch((requestError: unknown) => {
        if (cancelled) return;
        setError(
          requestError instanceof Error
            ? requestError.message
            : "Could not load scout records.",
        );
        setStatus("Scout records are unavailable.");
      });
    return () => {
      cancelled = true;
    };
  }, [filters]);

  const sources = useMemo(() => scoutRecordSources(records), [records]);

  function updateFilter<Key extends keyof ScoutRecordFilters>(
    key: Key,
    value: ScoutRecordFilters[Key],
  ) {
    setFilters((current) => ({ ...current, [key]: value }));
  }

  function selectRecord(record: ScoutRecord) {
    setSelected(record);
    setPlayback(null);
    setRoute(null);
  }

  async function showPlayback(media: ScoutMedia) {
    setError(null);
    try {
      setPlayback({ media, url: await scoutMediaDownload(media.media_id) });
    } catch (requestError) {
      setError(
        requestError instanceof Error ? requestError.message : "Could not open this media.",
      );
    }
  }

  async function showRoute(record: ScoutRecord) {
    if (!record.session_id) {
      setRoute([]);
      return;
    }
    setError(null);
    try {
      setRoute(await scoutRouteContext(record.session_id, record.observed_at));
    } catch (requestError) {
      setError(
        requestError instanceof Error ? requestError.message : "Could not load route context.",
      );
    }
  }

  async function toggleVisibility(record: ScoutRecord) {
    const visibility = record.visibility === "public" ? "private" : "public";
    setError(null);
    try {
      const updatedVisibility = await updateScoutRecordVisibility(record.event_id, visibility);
      const updated = { ...record, visibility: updatedVisibility };
      setRecords((current) =>
        current.map((event) => (event.event_id === updated.event_id ? updated : event)),
      );
      setSelected((current) => (current?.event_id === updated.event_id ? updated : current));
      setStatus(
        updatedVisibility === "public"
          ? "Record is now visible on the public Scout map."
          : "Record is now private and removed from the public Scout map.",
      );
    } catch (requestError) {
      setError(
        requestError instanceof Error ? requestError.message : "Could not change visibility.",
      );
    }
  }

  return {
    clearFilters: () => setFilters({ ...EMPTY_FILTERS, userId: currentUserId }),
    error,
    filters,
    playback,
    records,
    route,
    selected,
    selectRecord,
    showPlayback,
    showRoute,
    sources,
    status,
    toggleVisibility,
    updateFilter,
  };
}
