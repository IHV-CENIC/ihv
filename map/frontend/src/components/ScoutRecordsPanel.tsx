/** Browse one signed-in user's private scout records, media, and route context. */

import { useEffect, useMemo, useState } from "react";

import { Button } from "@/components/ui/button";

import {
  listScoutRecords,
  scoutMediaDownload,
  scoutRouteContext,
  updateScoutRecordVisibility,
} from "../fieldCaptureScoutApi";
import type {
  ScoutMedia,
  ScoutRecord,
  ScoutRecordFilters,
  ScoutTrackPoint,
} from "../fieldCaptureContracts";
import { scoutRecordSources, type ScoutPlayback } from "../scoutRecordPresentation";
import {
  ScoutRecordFilterFields,
  ScoutRecordList,
  ScoutRecordMedia,
} from "./ScoutRecordBrowser";
import { ScoutRouteContext } from "./ScoutRouteContext";

type ScoutRecordsPanelProps = { currentUserId: string };

const EMPTY_FILTERS: Omit<ScoutRecordFilters, "userId"> = {
  dateFrom: "",
  dateTo: "",
  eventType: "",
  severity: "",
  source: "",
};

/** Keep an owner's personal scout records and visibility controls in the field workspace. */
export function ScoutRecordsPanel({ currentUserId }: ScoutRecordsPanelProps) {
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

  return (
    <section aria-labelledby="scout-records-heading" className="scout-records">
      <div className="scout-records-heading">
        <div>
          <h3 id="scout-records-heading">Scout records</h3>
          <p>
            Only your records are available here; you control each record's public visibility.
          </p>
        </div>
        <Button
          onClick={() => setFilters({ ...EMPTY_FILTERS, userId: currentUserId })}
          type="button"
          variant="outline"
        >
          Clear filters
        </Button>
      </div>
      <ScoutRecordFilterFields
        filters={filters}
        onFilterChange={updateFilter}
        sources={sources}
        userFilter={
          <label className="auth-field">
            <span>User</span>
            <select disabled value={filters.userId}>
              <option value={currentUserId}>Your records</option>
            </select>
          </label>
        }
      />
      <p aria-live="polite" className="workspace-status">
        {status}
      </p>
      {error ? <p className="auth-error">{error}</p> : null}
      <div className="scout-record-layout">
        <ScoutRecordList
          onSelect={(record) => {
            setSelected(record);
            setPlayback(null);
            setRoute(null);
          }}
          records={records}
          selectedEventId={selected?.event_id || null}
        />
        {selected ? (
          <article className="scout-record-detail">
            <h4>{selected.event_type.replaceAll("_", " ")}</h4>
            <p>{selected.text}</p>
            <p className="workspace-status">
              {selected.latitude.toFixed(6)}, {selected.longitude.toFixed(6)} ·{" "}
              {selected.source || "No source"} · {selected.severity} · {selected.visibility}
            </p>
            <p className="workspace-status">
              {selected.visibility === "public"
                ? "This record, its attachments, and its nearby route are visible on the public Scout map."
                : "This record is private. Making it public shares its note, location, attachments, and nearby route."}
            </p>
            <ScoutRecordMedia
              context={route ? <ScoutRouteContext event={selected} points={route} /> : null}
              leadingActions={
                <>
                  <Button
                    onClick={() => void toggleVisibility(selected)}
                    type="button"
                    variant="outline"
                  >
                    {selected.visibility === "public" ? "Make private" : "Make public"}
                  </Button>
                  <Button
                    onClick={() => void showRoute(selected)}
                    type="button"
                    variant="outline"
                  >
                    Show route context
                  </Button>
                </>
              }
              onShowPlayback={(media) => void showPlayback(media)}
              playback={playback}
              record={selected}
            />
          </article>
        ) : null}
      </div>
    </section>
  );
}
