/** Render the explicit user controls for continuous private GPS and optional media streams. */

import { Button } from "@/components/ui/button";

import type { ScoutMode } from "../hooks/useScoutMode";

type ScoutModeControlsProps = { scoutMode: ScoutMode };

/** Keep a user's browser sensors off until they intentionally start a session-bound scout mode. */
export function ScoutModeControls({ scoutMode }: ScoutModeControlsProps) {
  const recordingLabel = scoutMode.recordingKind
    ? `Stop ${scoutMode.recordingKind} recording`
    : null;

  return (
    <section aria-labelledby="scout-mode-heading" className="scout-mode">
      <div className="scout-mode-heading">
        <div>
          <h3 id="scout-mode-heading">Scout mode</h3>
          <p>
            Records a private GPS track every five seconds. Audio or video creates a geolocated
            scout observation and queues its transcript after you stop recording.
          </p>
        </div>
        <Button onClick={scoutMode.isActive ? scoutMode.stop : scoutMode.start} type="button">
          {scoutMode.isActive ? "Stop scout mode" : "Start scout mode"}
        </Button>
      </div>
      {scoutMode.isActive ? (
        <div className="scout-mode-actions">
          <Button
            disabled={Boolean(scoutMode.recordingKind)}
            onClick={() => void scoutMode.startRecording("audio")}
            type="button"
            variant="outline"
          >
            Record audio
          </Button>
          <Button
            disabled={Boolean(scoutMode.recordingKind)}
            onClick={() => void scoutMode.startRecording("video")}
            type="button"
            variant="outline"
          >
            Record video
          </Button>
          {recordingLabel ? (
            <Button onClick={scoutMode.stopRecording} type="button" variant="destructive">
              {recordingLabel}
            </Button>
          ) : null}
        </div>
      ) : null}
      <p aria-live="polite" className="workspace-status">
        {scoutMode.status || `Saved track points: ${scoutMode.trackPointCount}.`}
      </p>
      {scoutMode.error ? <p className="auth-error">{scoutMode.error}</p> : null}
    </section>
  );
}
