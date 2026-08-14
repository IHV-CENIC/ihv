/** Shared presentation for authenticated and deliberately public Scout record browsers. */

import type { ReactNode } from "react";

import { Button } from "@/components/ui/button";

import type { ScoutMedia, ScoutRecord, ScoutRecordFilters } from "../fieldCaptureContracts";

export type ScoutPlayback = { media: ScoutMedia; url: string } | null;

type FilterChange = <Key extends keyof ScoutRecordFilters>(
  key: Key,
  value: ScoutRecordFilters[Key],
) => void;

type ScoutRecordFilterFieldsProps = {
  filters: ScoutRecordFilters;
  onFilterChange: FilterChange;
  sources: string[];
  userFilter: ReactNode;
};

type ScoutRecordListProps = {
  onSelect: (record: ScoutRecord) => void;
  records: ScoutRecord[];
  selectedEventId: string | null;
};

type ScoutRecordMediaProps = {
  context?: ReactNode;
  leadingActions?: ReactNode;
  onShowPlayback: (media: ScoutMedia) => void;
  playback: ScoutPlayback;
  record: ScoutRecord;
};

/** Return the sorted, nonempty source names represented by Scout records. */
export function scoutRecordSources(records: ScoutRecord[]): string[] {
  return [
    ...new Set(
      records
        .map((record) => record.source)
        .filter((source): source is string => Boolean(source)),
    ),
  ].sort();
}

/** Render the filter fields shared by private and public Scout record browsers. */
export function ScoutRecordFilterFields({
  filters,
  onFilterChange,
  sources,
  userFilter,
}: ScoutRecordFilterFieldsProps) {
  return (
    <div className="scout-record-filters">
      <label className="auth-field">
        <span>From date</span>
        <input
          onChange={(event) => onFilterChange("dateFrom", event.target.value)}
          type="date"
          value={filters.dateFrom}
        />
      </label>
      <label className="auth-field">
        <span>To date</span>
        <input
          onChange={(event) => onFilterChange("dateTo", event.target.value)}
          type="date"
          value={filters.dateTo}
        />
      </label>
      {userFilter}
      <label className="auth-field">
        <span>Source</span>
        <select
          onChange={(event) => onFilterChange("source", event.target.value)}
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
            onFilterChange("eventType", event.target.value as ScoutRecordFilters["eventType"])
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
            onFilterChange("severity", event.target.value as ScoutRecordFilters["severity"])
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
  );
}

/** Render the stable record summary list shared by both Scout browsing surfaces. */
export function ScoutRecordList({ onSelect, records, selectedEventId }: ScoutRecordListProps) {
  return (
    <div className="scout-record-list" role="list">
      {records.map((record) => (
        <button
          className="scout-record-item"
          data-selected={selectedEventId === record.event_id}
          key={record.event_id}
          onClick={() => onSelect(record)}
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
  );
}

/** Render media actions, transcripts, and the selected Scout attachment player. */
export function ScoutRecordMedia({
  context,
  leadingActions,
  onShowPlayback,
  playback,
  record,
}: ScoutRecordMediaProps) {
  return (
    <>
      <div className="scout-record-actions">
        {leadingActions}
        {record.media.map((media) => (
          <Button
            disabled={media.processing_status === "awaiting_upload"}
            key={media.media_id}
            onClick={() => onShowPlayback(media)}
            type="button"
            variant="outline"
          >
            Play {media.filename || media.media_kind}
          </Button>
        ))}
      </div>
      {record.media.map((media) =>
        media.transcript ? (
          <p key={`${media.media_id}-transcript`}>{media.transcript}</p>
        ) : null,
      )}
      {context}
      {playback?.media.media_kind === "photo" ? (
        <img alt={playback.media.filename || "Scout photo"} src={playback.url} />
      ) : null}
      {playback?.media.media_kind === "audio" ? <audio controls src={playback.url} /> : null}
      {playback?.media.media_kind === "video" ? <video controls src={playback.url} /> : null}
    </>
  );
}
