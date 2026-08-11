/** Present controls for geolocated field notes and media. */

import { Button } from "@/components/ui/button";

import { GpsCoordinatePicker } from "./GpsCoordinatePicker";
import {
  type CapturePosition,
  type EventType,
  type ScoutVisibility,
  type Severity,
} from "../fieldCaptureApi";
import { useFieldCaptureSubmission } from "../hooks/useFieldCaptureSubmission";

type FieldCaptureSubmissionFormProps = {
  captureSessionId?: string | null;
  trackedPosition?: CapturePosition | null;
};

/** Render standalone/session record controls backed by the direct submission lifecycle hook. */
export function FieldCaptureSubmissionForm({
  captureSessionId = null,
  trackedPosition = null,
}: FieldCaptureSubmissionFormProps) {
  const {
    eventType,
    files,
    isSubmitting,
    latitude,
    locationLockedToScoutTrack,
    longitude,
    message,
    note,
    recordScope,
    selectFiles,
    sessionId,
    setEventType,
    setLatitude,
    setLongitude,
    setNote,
    setPickedLocation,
    setRecordScope,
    setSeverity,
    setTitle,
    setTranscript,
    setVisibility,
    severity,
    submit,
    title,
    transcript,
    useCurrentLocation,
    visibility,
  } = useFieldCaptureSubmission(captureSessionId, trackedPosition);

  return (
    <form className="capture-composer" onSubmit={(event) => void submit(event)}>
      <div className="capture-composer-heading">
        <div>
          <h3>{sessionId ? "Session field record" : "Standalone field note"}</h3>
          <p>
            {sessionId
              ? "This record will use the active Scout session and its GPS context."
              : "Save a note and attachments without starting a GPS-tracking Scout session."}
          </p>
        </div>
      </div>
      <div className="capture-form-grid">
        {captureSessionId ? (
          <label className="auth-field">
            <span>Save as</span>
            <select
              onChange={(event) =>
                setRecordScope(event.target.value === "session" ? "session" : "standalone")
              }
              value={recordScope}
            >
              <option value="standalone">Standalone note</option>
              <option value="session">Active Scout session record</option>
            </select>
          </label>
        ) : null}
        <label className="auth-field">
          <span>Record type</span>
          <select
            onChange={(event) => setEventType(event.target.value as EventType)}
            value={eventType}
          >
            <option value="note">Note</option>
            <option value="scout_observation">Scout observation</option>
          </select>
        </label>
        <label className="auth-field">
          <span>Severity</span>
          <select
            onChange={(event) => setSeverity(event.target.value as Severity)}
            value={severity}
          >
            {(["info", "low", "medium", "high", "critical"] as Severity[]).map((value) => (
              <option key={value} value={value}>
                {value}
              </option>
            ))}
          </select>
        </label>
        <label className="auth-field">
          <span>Visibility</span>
          <select
            onChange={(event) => setVisibility(event.target.value as ScoutVisibility)}
            value={visibility}
          >
            <option value="private">Private — only you can view it</option>
            <option value="public">Public — share it on the map</option>
          </select>
        </label>
      </div>
      {visibility === "public" ? (
        <p className="workspace-status">
          Public records share this note, location, attachments, and a bounded nearby route
          with anyone who opens the map.
        </p>
      ) : null}
      <label className="auth-field">
        <span>Title / source</span>
        <input onChange={(event) => setTitle(event.target.value)} type="text" value={title} />
      </label>
      <label className="auth-field">
        <span>Note</span>
        <textarea
          onChange={(event) => setNote(event.target.value)}
          required={!transcript.trim()}
          value={note}
        />
      </label>
      <label className="auth-field">
        <span>Editable transcript</span>
        <textarea
          onChange={(event) => setTranscript(event.target.value)}
          required={!note.trim()}
          value={transcript}
        />
      </label>
      <div className="capture-location">
        <Button onClick={useCurrentLocation} type="button" variant="outline">
          Use current GPS
        </Button>
        <label className="auth-field">
          <span>Latitude</span>
          <input
            max="90"
            min="-90"
            onChange={(event) => setLatitude(event.target.value)}
            required
            step="any"
            type="number"
            value={latitude}
          />
        </label>
        <label className="auth-field">
          <span>Longitude</span>
          <input
            max="180"
            min="-180"
            onChange={(event) => setLongitude(event.target.value)}
            required
            step="any"
            type="number"
            value={longitude}
          />
        </label>
      </div>
      <GpsCoordinatePicker
        disabled={locationLockedToScoutTrack}
        latitude={latitude}
        longitude={longitude}
        onPositionChange={setPickedLocation}
      />
      {sessionId && trackedPosition ? (
        <p className="workspace-status">
          Scout mode keeps this record at the latest track point.
        </p>
      ) : null}
      <label className="auth-field">
        <span>Photos, audio, or video</span>
        <input
          accept="image/*,audio/*,video/*"
          multiple
          onChange={(event) => selectFiles(event.target.files)}
          type="file"
        />
      </label>
      {files.length ? (
        <ul className="capture-upload-status">
          {files.map(({ file, message, status }) => (
            <li data-status={status} key={`${file.name}-${file.lastModified}`}>
              <strong>{file.name}</strong>
              <span>{message}</span>
            </li>
          ))}
        </ul>
      ) : null}
      <Button disabled={isSubmitting} type="submit">
        {isSubmitting ? "Saving field record…" : "Save field record"}
      </Button>
      {message ? (
        <p aria-live="polite" className="workspace-status">
          {message}
        </p>
      ) : null}
    </form>
  );
}
