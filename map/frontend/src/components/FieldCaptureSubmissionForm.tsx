/** Submit geolocated field notes and media through the private capture API. */

import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";

import { fieldCaptureToken } from "../authClient";

type FieldCaptureSubmissionFormProps = { captureSessionId: string };
type EventType = "note" | "scout_observation";
type Severity = "info" | "low" | "medium" | "high" | "critical";
type MediaKind = "photo" | "audio" | "video";
type UploadStatus = "pending" | "uploading" | "queued" | "failed";
type UploadItem = { file: File; message: string; status: UploadStatus };

type EventResponse = { event_id: string };
type PresignResponse = { media_id: string; upload_url: string };

async function privateJson<T>(path: string, body: object): Promise<T> {
  const token = await fieldCaptureToken();
  const response = await fetch(`/field-capture-api/v1${path}`, {
    body: JSON.stringify(body),
    headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
    method: "POST",
  });
  if (!response.ok) {
    const payload = (await response.json().catch(() => null)) as { detail?: unknown } | null;
    throw new Error(typeof payload?.detail === "string" ? payload.detail : "Request failed.");
  }
  return (await response.json()) as T;
}

function mediaKind(file: File): MediaKind | null {
  if (file.type.startsWith("image/")) return "photo";
  if (file.type.startsWith("audio/")) return "audio";
  if (file.type.startsWith("video/")) return "video";
  return null;
}

/** Capture one note or scout event, then upload attached media through short-lived PUT URLs. */
export function FieldCaptureSubmissionForm({
  captureSessionId,
}: FieldCaptureSubmissionFormProps) {
  const [eventType, setEventType] = useState<EventType>("note");
  const [severity, setSeverity] = useState<Severity>("info");
  const [title, setTitle] = useState("");
  const [note, setNote] = useState("");
  const [transcript, setTranscript] = useState("");
  const [latitude, setLatitude] = useState("");
  const [longitude, setLongitude] = useState("");
  const [files, setFiles] = useState<UploadItem[]>([]);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  function updateUpload(file: File, status: UploadStatus, message: string) {
    setFiles((current) =>
      current.map((item) => (item.file === file ? { ...item, status, message } : item)),
    );
  }

  function useCurrentLocation() {
    setMessage(null);
    if (!navigator.geolocation) {
      setMessage("This browser cannot provide a GPS location; enter coordinates manually.");
      return;
    }
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        setLatitude(String(coords.latitude));
        setLongitude(String(coords.longitude));
      },
      () => setMessage("Location access was unavailable; enter coordinates manually."),
      { enableHighAccuracy: true, maximumAge: 30_000, timeout: 15_000 },
    );
  }

  async function uploadFile(file: File, eventId: string) {
    const kind = mediaKind(file);
    if (!kind) {
      updateUpload(file, "failed", "Only photo, audio, and video files are supported.");
      return;
    }
    try {
      updateUpload(file, "uploading", "Requesting secure upload…");
      const upload = await privateJson<PresignResponse>("/media/presign", {
        content_length: file.size,
        content_type: file.type,
        event_id: eventId,
        filename: file.name,
        media_kind: kind,
        session_id: captureSessionId,
      });
      const response = await fetch(upload.upload_url, {
        body: file,
        headers: { "Content-Type": file.type },
        method: "PUT",
      });
      if (!response.ok) throw new Error(`Upload failed (${response.status}).`);
      await privateJson(`/media/${upload.media_id}/complete`, {});
      updateUpload(file, "queued", "Uploaded and queued for processing.");
    } catch (error) {
      updateUpload(file, "failed", error instanceof Error ? error.message : "Upload failed.");
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setMessage(null);
    const parsedLatitude = Number(latitude);
    const parsedLongitude = Number(longitude);
    if (!Number.isFinite(parsedLatitude) || !Number.isFinite(parsedLongitude)) {
      setMessage("Add a valid GPS location before submitting this field record.");
      return;
    }
    setIsSubmitting(true);
    try {
      const created = await privateJson<EventResponse>("/events", {
        event_type: eventType,
        latitude: parsedLatitude,
        longitude: parsedLongitude,
        metadata: {
          source: "ihv-map-web",
          title: title.trim() || null,
          transcript_draft: transcript.trim() || null,
        },
        observed_at: new Date().toISOString(),
        session_id: captureSessionId,
        severity,
        text: note.trim() || transcript.trim(),
      });
      await Promise.all(files.map(({ file }) => uploadFile(file, created.event_id)));
      setMessage(
        files.length
          ? "Field record saved; each attachment reports its upload status below."
          : "Field record saved.",
      );
      setTitle("");
      setNote("");
      setTranscript("");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not save the field record.");
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <form className="capture-composer" onSubmit={(event) => void submit(event)}>
      <div className="capture-form-grid">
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
      </div>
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
      <label className="auth-field">
        <span>Photos, audio, or video</span>
        <input
          accept="image/*,audio/*,video/*"
          multiple
          onChange={(event) =>
            setFiles(
              Array.from(event.target.files || []).map((file) => ({
                file,
                message: "Ready to upload.",
                status: "pending",
              })),
            )
          }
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
