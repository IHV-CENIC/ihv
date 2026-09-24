/** Edit an owned Scout record and inspect or recover its retained versions. */

import { useState } from "react";

import { Button } from "@/components/ui/button";

import type {
  EventType,
  ScoutRecord,
  ScoutRecordEdit,
  ScoutRecordVersion,
  ScoutVisibility,
  Severity,
} from "../fieldCaptureContracts";
import {
  deleteScoutRecord,
  editScoutRecord,
  listScoutRecordVersions,
  restoreScoutRecordVersion,
} from "../fieldCaptureScoutApi";
import { scoutRecordLabel } from "../scoutRecordPresentation";

type Props = {
  onChanged: () => void;
  record: ScoutRecord;
};

function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : "The record could not be changed.";
}

/** Keep edit drafts local until their owner explicitly saves them. */
export function ScoutRecordRevisionControls({ onChanged, record }: Props) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState<ScoutRecordEdit>({
    expected_revision: record.revision,
    event_type: record.event_type,
    text: record.text,
    title: record.title || "",
    transcript_draft: record.transcript_draft || "",
    severity: record.severity,
    visibility: record.visibility,
    longitude: record.longitude,
    latitude: record.latitude,
  });
  const [versions, setVersions] = useState<ScoutRecordVersion[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function updateDraft<Key extends keyof ScoutRecordEdit>(
    key: Key,
    value: ScoutRecordEdit[Key],
  ) {
    setDraft((current) => ({ ...current, [key]: value }));
  }

  async function showVersions() {
    setError(null);
    setBusy(true);
    try {
      setVersions(await listScoutRecordVersions(record.event_id));
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function save() {
    setError(null);
    setBusy(true);
    try {
      await editScoutRecord(record.event_id, {
        ...draft,
        text: draft.text.trim(),
        title: draft.title.trim(),
        transcript_draft: draft.transcript_draft.trim(),
      });
      setEditing(false);
      setVersions(null);
      onChanged();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function hideRecord() {
    if (
      !window.confirm(
        "Hide this record from live views? Its full history will remain available.",
      )
    ) {
      return;
    }
    setError(null);
    setBusy(true);
    try {
      await deleteScoutRecord(record.event_id, record.revision);
      onChanged();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function restore(version: ScoutRecordVersion) {
    if (!window.confirm(`Restore version ${version.revision} as a new current version?`))
      return;
    setError(null);
    setBusy(true);
    try {
      await restoreScoutRecordVersion(record.event_id, version.revision, record.revision);
      setVersions(null);
      onChanged();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="scout-record-revisions">
      <div className="scout-record-actions">
        {!record.deleted_at ? (
          <>
            <Button
              disabled={busy}
              onClick={() => setEditing((current) => !current)}
              type="button"
              variant="outline"
            >
              {editing ? "Cancel edit" : "Edit record"}
            </Button>
            <Button
              disabled={busy}
              onClick={() => void hideRecord()}
              type="button"
              variant="outline"
            >
              Delete record
            </Button>
          </>
        ) : null}
        <Button
          disabled={busy}
          onClick={() => void showVersions()}
          type="button"
          variant="outline"
        >
          View history
        </Button>
      </div>
      {error ? (
        <p className="auth-error" role="alert">
          {error}
        </p>
      ) : null}
      {editing && !record.deleted_at ? (
        <form
          className="scout-record-edit"
          onSubmit={(event) => {
            event.preventDefault();
            void save();
          }}
        >
          <label className="auth-field">
            <span>Title / source</span>
            <input
              maxLength={255}
              onChange={(event) => updateDraft("title", event.target.value)}
              value={draft.title}
            />
          </label>
          <label className="auth-field">
            <span>Note</span>
            <textarea
              maxLength={10000}
              onChange={(event) => updateDraft("text", event.target.value)}
              required
              value={draft.text}
            />
          </label>
          <label className="auth-field">
            <span>Editable transcript</span>
            <textarea
              maxLength={10000}
              onChange={(event) => updateDraft("transcript_draft", event.target.value)}
              value={draft.transcript_draft}
            />
          </label>
          <div className="capture-form-grid">
            <label className="auth-field">
              <span>Record type</span>
              <select
                onChange={(event) =>
                  updateDraft("event_type", event.target.value as EventType)
                }
                value={draft.event_type}
              >
                <option value="note">Note</option>
                <option value="scout_observation">Scout observation</option>
              </select>
            </label>
            <label className="auth-field">
              <span>Severity</span>
              <select
                onChange={(event) => updateDraft("severity", event.target.value as Severity)}
                value={draft.severity}
              >
                {(["info", "low", "medium", "high", "critical"] as const).map((value) => (
                  <option key={value} value={value}>
                    {value}
                  </option>
                ))}
              </select>
            </label>
            <label className="auth-field">
              <span>Visibility</span>
              <select
                onChange={(event) =>
                  updateDraft("visibility", event.target.value as ScoutVisibility)
                }
                value={draft.visibility}
              >
                <option value="private">Private</option>
                <option value="public">Public</option>
              </select>
            </label>
            <label className="auth-field">
              <span>Latitude</span>
              <input
                max={90}
                min={-90}
                onChange={(event) => updateDraft("latitude", Number(event.target.value))}
                required
                step="any"
                type="number"
                value={draft.latitude}
              />
            </label>
            <label className="auth-field">
              <span>Longitude</span>
              <input
                max={180}
                min={-180}
                onChange={(event) => updateDraft("longitude", Number(event.target.value))}
                required
                step="any"
                type="number"
                value={draft.longitude}
              />
            </label>
          </div>
          <Button disabled={busy || !draft.text.trim()} type="submit">
            Save changes
          </Button>
        </form>
      ) : null}
      {versions ? (
        <div className="scout-version-list">
          <h5>Record history</h5>
          {versions.map((version) => (
            <article className="scout-version-item" key={version.revision}>
              <strong>
                Version {version.revision} · {version.operation}
              </strong>
              <span>{new Date(version.changed_at).toLocaleString()}</span>
              <span>
                {scoutRecordLabel({
                  title: version.snapshot.record.metadata?.title || null,
                  source: version.snapshot.record.metadata?.source || null,
                  event_type: version.snapshot.event_type,
                })}
              </span>
              <p>{version.snapshot.text}</p>
              <span>
                {version.snapshot.event_type.replaceAll("_", " ")} ·{" "}
                {version.snapshot.severity} · {version.snapshot.visibility}
              </span>
              <span>
                Observed {new Date(version.snapshot.observed_at).toLocaleString()} ·{" "}
                {version.snapshot.latitude}, {version.snapshot.longitude}
              </span>
              {version.snapshot.record.metadata?.transcript_draft ? (
                <p>Transcript: {version.snapshot.record.metadata.transcript_draft}</p>
              ) : null}
              <details>
                <summary>Complete stored state</summary>
                <pre>{JSON.stringify(version.snapshot, null, 2)}</pre>
              </details>
              {version.snapshot.deleted_at === null && version.revision !== record.revision ? (
                <Button
                  disabled={busy}
                  onClick={() => void restore(version)}
                  type="button"
                  variant="outline"
                >
                  Restore this version
                </Button>
              ) : null}
            </article>
          ))}
        </div>
      ) : null}
    </div>
  );
}
