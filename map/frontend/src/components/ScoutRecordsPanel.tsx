/** Browse one signed-in user's private scout records, media, and route context. */

import { Button } from "@/components/ui/button";

import { useScoutPrivateRecords } from "../hooks/useScoutPrivateRecords";
import { scoutRecordLabel } from "../scoutRecordPresentation";
import {
  ScoutRecordFilterFields,
  ScoutRecordList,
  ScoutRecordMedia,
} from "./ScoutRecordBrowser";
import { ScoutRouteContext } from "./ScoutRouteContext";
import { ScoutRecordRevisionControls } from "./ScoutRecordRevisionControls";

type ScoutRecordsPanelProps = { currentUserId: string; isAdmin: boolean };

/** Keep an owner's personal scout records and visibility controls in the field workspace. */
export function ScoutRecordsPanel({ currentUserId, isAdmin }: ScoutRecordsPanelProps) {
  const {
    clearFilters,
    deletedOnly,
    error,
    filters,
    playback,
    records,
    owners,
    refresh,
    route,
    selected,
    selectRecord,
    showPlayback,
    showRoute,
    sources,
    status,
    setDeletedOnly,
    toggleVisibility,
    updateFilter,
  } = useScoutPrivateRecords(currentUserId, isAdmin);

  return (
    <section aria-label="Scout record browser" className="scout-records">
      <div className="scout-records-heading">
        <div>
          <p>Review your notes, edit them, or recover a past version.</p>
        </div>
        <div className="scout-record-actions">
          <Button onClick={() => setDeletedOnly(!deletedOnly)} type="button" variant="outline">
            {deletedOnly ? "Show live records" : "Show deleted records"}
          </Button>
          <Button onClick={clearFilters} type="button" variant="outline">
            Clear filters
          </Button>
        </div>
      </div>
      <ScoutRecordFilterFields
        filters={filters}
        onFilterChange={updateFilter}
        sources={sources}
        userFilter={
          isAdmin ? (
            <label className="auth-field">
              <span>User</span>
              <select
                onChange={(event) => updateFilter("userId", event.target.value)}
                value={filters.userId}
              >
                <option value="">All users</option>
                {owners.map((owner) => (
                  <option key={owner} value={owner}>
                    {owner === currentUserId ? "Your records" : owner}
                  </option>
                ))}
              </select>
            </label>
          ) : null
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
            <h4>{scoutRecordLabel(selected)}</h4>
            <p>{selected.text}</p>
            <p className="workspace-status">
              {selected.latitude.toFixed(6)}, {selected.longitude.toFixed(6)} ·{" "}
              {selected.source || "No source"} · {selected.severity} · {selected.visibility} ·
              version {selected.revision}
            </p>
            <p className="workspace-status">
              {selected.deleted_at
                ? "This record is hidden from live views. Its history and attachments remain retained."
                : selected.visibility === "public"
                  ? "This record, its attachments, and its nearby route are visible on the public Scout map."
                  : "This record is private. Making it public shares its note, location, attachments, and nearby route."}
            </p>
            {selected.owner_id === currentUserId ? (
              <ScoutRecordRevisionControls
                key={`${selected.event_id}-${selected.revision}`}
                onChanged={refresh}
                record={selected}
              />
            ) : (
              <p className="workspace-status">
                Only this record's owner can edit or recover it.
              </p>
            )}
            {!selected.deleted_at && selected.owner_id === currentUserId ? (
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
            ) : null}
          </article>
        ) : null}
      </div>
    </section>
  );
}
