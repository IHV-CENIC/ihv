import { useEffect, useState } from "react";
import { X } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";

import { authClient } from "./authClient";
import { FieldCaptureAccountCard } from "./components/FieldCaptureAccountCard";
import { FieldCaptureSubmissionForm } from "./components/FieldCaptureSubmissionForm";
import { ScoutModeControls } from "./components/ScoutModeControls";
import { ScoutRecordsPanel } from "./components/ScoutRecordsPanel";
import { WorkspaceSection } from "./components/WorkspaceSection";
import { createCaptureSession } from "./fieldCaptureCaptureApi";
import { useScoutMode } from "./hooks/useScoutMode";

/** Gate the private workspace by session and compose authenticated capture tools. */
type WorkspacePanelState = { note: boolean; records: boolean };
const WORKSPACE_PANELS_KEY = "ihv-field-workspace-panels-v1";

function initialWorkspacePanels(): WorkspacePanelState {
  try {
    const saved = JSON.parse(window.localStorage.getItem(WORKSPACE_PANELS_KEY) || "null");
    return {
      note: typeof saved?.note === "boolean" ? saved.note : true,
      records: typeof saved?.records === "boolean" ? saved.records : true,
    };
  } catch {
    return { note: true, records: true };
  }
}

export default function FieldCaptureWorkspace() {
  const { data: session, isPending, refetch } = authClient.useSession();
  const [actionError, setActionError] = useState<string | null>(null);
  const [captureSessionId, setCaptureSessionId] = useState<string | null>(null);
  const [isStartingCapture, setIsStartingCapture] = useState(false);
  const [panels, setPanels] = useState(initialWorkspacePanels);
  const scoutMode = useScoutMode(captureSessionId);

  useEffect(() => {
    document.body.classList.add("field-capture-page");
    return () => document.body.classList.remove("field-capture-page");
  }, []);

  useEffect(() => {
    try {
      window.localStorage.setItem(WORKSPACE_PANELS_KEY, JSON.stringify(panels));
    } catch {
      // The workspace remains usable when browser storage is disabled.
    }
  }, [panels]);

  async function refreshSession() {
    await refetch();
  }

  async function signOut() {
    setActionError(null);
    if (scoutMode.isActive) {
      setActionError("Stop scout mode and wait for any media upload before signing out.");
      return;
    }
    const result = await authClient.signOut();
    if (result.error) {
      setActionError(result.error.message || "Unable to sign out.");
      return;
    }
    setCaptureSessionId(null);
    await refetch();
  }

  async function startCapture() {
    setActionError(null);
    setIsStartingCapture(true);
    try {
      const capture = await createCaptureSession();
      setCaptureSessionId(capture.session_id);
    } catch (error) {
      setActionError(
        error instanceof Error ? error.message : "Could not start field capture.",
      );
    } finally {
      setIsStartingCapture(false);
    }
  }

  if (isPending) {
    return <main className="auth-page">Checking your field-workspace session…</main>;
  }

  if (!session?.user) {
    return <FieldCaptureAccountCard onAuthenticated={refreshSession} />;
  }

  return (
    <main className="auth-page">
      <Card className="auth-card workspace-card">
        <CardHeader className="workspace-header">
          <div className="workspace-heading">
            <div>
              <p className="eyebrow">IHV field workspace</p>
              <CardTitle>Ready for field capture</CardTitle>
              <CardDescription>
                Signed in as {session.user.name || session.user.email}. Field records and media
                stay scoped to your account.
              </CardDescription>
            </div>
            <Button
              asChild
              aria-label="Close workspace and return to map"
              size="icon"
              variant="outline"
            >
              <a href="/" title="Close workspace and return to map">
                <X aria-hidden="true" />
              </a>
            </Button>
          </div>
        </CardHeader>
        <CardContent className="auth-card-actions">
          <p className="workspace-status">
            Save a standalone field note below whenever you do not need a GPS track. Start a
            Scout session only for live tracking, route context, or browser audio/video
            capture.
          </p>
          <Button
            disabled={isStartingCapture}
            onClick={() => void startCapture()}
            type="button"
          >
            {isStartingCapture ? "Starting Scout session…" : "Start a Scout session"}
          </Button>
          {captureSessionId ? (
            <>
              <p className="workspace-status">
                Scout session active. You can attach the form below to it or switch the form
                back to a standalone note.
              </p>
              <ScoutModeControls scoutMode={scoutMode} />
            </>
          ) : null}
          <WorkspaceSection
            id="field-note"
            onOpenChange={(open) => setPanels((current) => ({ ...current, note: open }))}
            open={panels.note}
            title="Standalone field note"
          >
            <FieldCaptureSubmissionForm
              captureSessionId={captureSessionId}
              trackedPosition={scoutMode.latestPosition}
            />
          </WorkspaceSection>
          <WorkspaceSection
            id="scout-records"
            onOpenChange={(open) => setPanels((current) => ({ ...current, records: open }))}
            open={panels.records}
            title="Scout records"
          >
            <ScoutRecordsPanel
              currentUserId={session.user.id}
              isAdmin={
                session.user.role?.split(",").some((role) => role.trim() === "admin") || false
              }
            />
          </WorkspaceSection>
          {actionError ? <p className="auth-error">{actionError}</p> : null}
          <div className="workspace-footer">
            <Button onClick={() => void signOut()} type="button" variant="outline">
              Sign out
            </Button>
          </div>
        </CardContent>
      </Card>
    </main>
  );
}
