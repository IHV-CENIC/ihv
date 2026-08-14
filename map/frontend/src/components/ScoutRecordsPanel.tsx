/** Browse one signed-in user's private scout records, media, and route context. */

import { Button } from "@/components/ui/button";

import { useScoutPrivateRecords } from "../hooks/useScoutPrivateRecords";
import {
  ScoutRecordFilterFields,
  ScoutRecordList,
  ScoutRecordMedia,
} from "./ScoutRecordBrowser";
import { ScoutRouteContext } from "./ScoutRouteContext";

type ScoutRecordsPanelProps = { currentUserId: string };

/** Keep an owner's personal scout records and visibility controls in the field workspace. */
export function ScoutRecordsPanel({ currentUserId }: ScoutRecordsPanelProps) {
  const {
    clearFilters,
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
  } = useScoutPrivateRecords(currentUserId);

  return (
    <section aria-labelledby="scout-records-heading" className="scout-records">
      <div className="scout-records-heading">
        <div>
          <h3 id="scout-records-heading">Scout records</h3>
          <p>
            Only your records are available here; you control each record's public visibility.
          </p>
        </div>
        <Button onClick={clearFilters} type="button" variant="outline">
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
          onSelect={selectRecord}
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
