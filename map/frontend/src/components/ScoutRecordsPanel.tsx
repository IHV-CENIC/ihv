/** Browse one signed-in user's private scout records, media, and route context. */

import { useEffect, useMemo, useState } from "react";

import { Button } from "@/components/ui/button";

import {
  listScoutRecords,
  scoutMediaDownload,
  scoutRouteContext,
  updateScoutRecordVisibility,
  type ScoutMedia,
  type ScoutRecord,
  type ScoutRecordFilters,
  type ScoutTrackPoint,
} from "../fieldCaptureApi";
import { ScoutRouteContext } from "./ScoutRouteContext";

type ScoutRecordsPanelProps = { currentUserId: string };
type Playback = { media: ScoutMedia; url: string } | null;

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
  const [playback, setPlayback] = useState<Playback>(null);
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
          events.length
            ? `${events.length} scout records.`
            : "No scout records match.",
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

  const sources = useMemo(
    () =>
      [
        ...new Set(
          records
            .map((record) => record.source)
            .filter((source): source is string => Boolean(source)),
        ),
      ].sort(),
    [records],
  );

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
          <p>Only your records are available here; you control each record's public visibility.</p>
        </div>
        <Button
          onClick={() => setFilters({ ...EMPTY_FILTERS, userId: currentUserId })}
          type="button"
          variant="outline"
        >
          Clear filters
        </Button>
      </div>
      <div className="scout-record-filters">
        <label className="auth-field">
          <span>From date</span>
          <input
            onChange={(event) => updateFilter("dateFrom", event.target.value)}
            type="date"
            value={filters.dateFrom}
          />
        </label>
        <label className="auth-field">
          <span>To date</span>
          <input
            onChange={(event) => updateFilter("dateTo", event.target.value)}
            type="date"
            value={filters.dateTo}
          />
        </label>
        <label className="auth-field">
          <span>User</span>
          <select disabled value={filters.userId}>
            <option value={currentUserId}>Your records</option>
          </select>
        </label>
        <label className="auth-field">
          <span>Source</span>
          <select
            onChange={(event) => updateFilter("source", event.target.value)}
            value={filters.source}
          >
            <option value="">All sources</option>
            {sources.map((source) => (
              <option key={source} value={source}>
                {source}
              </option>
            ))}
          </select>
        </label>
        <label className="auth-field">
          <span>Event type</span>
          <select
            onChange={(event) =>
              updateFilter("eventType", event.target.value as ScoutRecordFilters["eventType"])
            }
            value={filters.eventType}
          >
            <option value="">All event types</option>
            <option value="note">Note</option>
            <option value="scout_observation">Scout observation</option>
          </select>
        </label>
        <label className="auth-field">
          <span>Severity</span>
          <select
            onChange={(event) =>
              updateFilter("severity", event.target.value as ScoutRecordFilters["severity"])
            }
            value={filters.severity}
          >
            <option value="">All severities</option>
            {(["info", "low", "medium", "high", "critical"] as const).map((severity) => (
              <option key={severity} value={severity}>
                {severity}
              </option>
            ))}
          </select>
        </label>
      </div>
      <p aria-live="polite" className="workspace-status">
        {status}
      </p>
      {error ? <p className="auth-error">{error}</p> : null}
      <div className="scout-record-layout">
        <div className="scout-record-list" role="list">
          {records.map((record) => (
            <button
              className="scout-record-item"
              data-selected={selected?.event_id === record.event_id}
              key={record.event_id}
              onClick={() => {
                setSelected(record);
                setPlayback(null);
                setRoute(null);
              }}
              type="button"
            >
              <strong>{record.event_type.replaceAll("_", " ")}</strong>
              <span>{new Date(record.observed_at).toLocaleString()}</span>
              <span>
                {record.source || "No source"} · {record.severity}
              </span>
            </button>
          ))}
        </div>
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
            <div className="scout-record-actions">
              <Button
                onClick={() => void toggleVisibility(selected)}
                type="button"
                variant="outline"
              >
                {selected.visibility === "public" ? "Make private" : "Make public"}
              </Button>
              <Button onClick={() => void showRoute(selected)} type="button" variant="outline">
                Show route context
              </Button>
              {selected.media.map((media) => (
                <Button
                  disabled={media.processing_status === "awaiting_upload"}
                  key={media.media_id}
                  onClick={() => void showPlayback(media)}
                  type="button"
                  variant="outline"
                >
                  Play {media.filename || media.media_kind}
                </Button>
              ))}
            </div>
            {selected.media.map((media) =>
              media.transcript ? (
                <p key={`${media.media_id}-transcript`}>{media.transcript}</p>
              ) : null,
            )}
            {route ? <ScoutRouteContext event={selected} points={route} /> : null}
            {playback?.media.media_kind === "photo" ? (
              <img alt={playback.media.filename || "Scout photo"} src={playback.url} />
            ) : null}
            {playback?.media.media_kind === "audio" ? (
              <audio controls src={playback.url} />
            ) : null}
            {playback?.media.media_kind === "video" ? (
              <video controls src={playback.url} />
            ) : null}
          </article>
        ) : null}
      </div>
    </section>
  );
}
