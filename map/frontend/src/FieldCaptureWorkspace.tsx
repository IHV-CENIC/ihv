import { useEffect, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";

import { authClient } from "./authClient";
import { FieldCaptureSubmissionForm } from "./components/FieldCaptureSubmissionForm";
import { ScoutModeControls } from "./components/ScoutModeControls";
import { ScoutRecordsPanel } from "./components/ScoutRecordsPanel";
import { createCaptureSession } from "./fieldCaptureApi";
import { useScoutMode } from "./hooks/useScoutMode";

type AccountMode = "sign-in" | "sign-up" | "recover" | "reset" | "verify-email";

const EMAIL_VERIFICATION_PENDING_PATH = "/field-capture?registration=pending";

export default function FieldCaptureWorkspace() {
  const { data: session, isPending, refetch } = authClient.useSession();
  const searchParameters = new URLSearchParams(window.location.search);
  const resetToken = searchParameters.get("token");
  const registrationPending = searchParameters.get("registration") === "pending";
  const [accountMode, setAccountMode] = useState<AccountMode>(
    resetToken ? "reset" : registrationPending ? "verify-email" : "sign-in",
  );
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [passwordConfirmation, setPasswordConfirmation] = useState("");
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionMessage, setActionMessage] = useState<string | null>(null);
  const [captureSessionId, setCaptureSessionId] = useState<string | null>(null);
  const [isSubmittingAccount, setIsSubmittingAccount] = useState(false);
  const [isStartingCapture, setIsStartingCapture] = useState(false);
  const scoutMode = useScoutMode(captureSessionId);

  useEffect(() => {
    document.body.classList.add("field-capture-page");
    return () => document.body.classList.remove("field-capture-page");
  }, []);

  function switchAccountMode(mode: AccountMode) {
    if (mode === "sign-in" && registrationPending) {
      window.history.replaceState({}, "", "/field-capture");
    }
    setAccountMode(mode);
    setActionError(null);
    setActionMessage(null);
    setPassword("");
    setPasswordConfirmation("");
  }

  async function submitAccount(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setActionError(null);
    setActionMessage(null);
    if (
      (accountMode === "sign-up" || accountMode === "reset") &&
      password !== passwordConfirmation
    ) {
      setActionError("Passwords do not match.");
      return;
    }

    setIsSubmittingAccount(true);
    try {
      if (accountMode === "recover") {
        const result = await authClient.requestPasswordReset({
          email: email.trim(),
          redirectTo: `${window.location.origin}/field-capture`,
        });
        if (result.error) {
          setActionError(result.error.message || "Unable to start password recovery.");
          return;
        }
        setActionMessage(
          "If that address has an account, a password-reset link is on its way.",
        );
        return;
      }

      if (accountMode === "reset") {
        if (!resetToken) {
          setActionError("This password-reset link is missing its token. Request a new link.");
          return;
        }
        const result = await authClient.resetPassword({
          newPassword: password,
          token: resetToken,
        });
        if (result.error) {
          setActionError(
            result.error.message || "Unable to reset that password. Request a new link.",
          );
          return;
        }
        window.history.replaceState({}, "", "/field-capture");
        setPassword("");
        setPasswordConfirmation("");
        setAccountMode("sign-in");
        setActionMessage("Password updated. Sign in with your new password.");
        return;
      }

      const result =
        accountMode === "sign-up"
          ? await authClient.signUp.email({
              callbackURL: EMAIL_VERIFICATION_PENDING_PATH,
              email: email.trim(),
              name: name.trim(),
              password,
            })
          : await authClient.signIn.email({
              callbackURL: "/field-capture",
              email: email.trim(),
              password,
            });
      if (result.error) {
        if (accountMode === "sign-in" && result.error.code === "EMAIL_NOT_VERIFIED") {
          setActionMessage(
            "Check your inbox for a fresh verification link, then sign in again.",
          );
        }
        setActionError(
          result.error.message ||
            (accountMode === "sign-up"
              ? "Unable to create that field-workspace account."
              : "Unable to sign in with that email and password."),
        );
        return;
      }
      setPassword("");
      setPasswordConfirmation("");
      if (accountMode === "sign-up") {
        window.history.replaceState({}, "", EMAIL_VERIFICATION_PENDING_PATH);
        setAccountMode("verify-email");
        return;
      }
      await refetch();
    } catch (error) {
      setActionError(
        error instanceof Error ? error.message : "Unable to complete that account action.",
      );
    } finally {
      setIsSubmittingAccount(false);
    }
  }

  async function signInWithCilogon() {
    setActionError(null);
    const result = await authClient.signIn.oauth2({
      callbackURL: "/field-capture",
      errorCallbackURL: "/field-capture",
      providerId: "cilogon",
    });
    if (result.error)
      setActionError(result.error.message || "Unable to start CILogon sign-in.");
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
    return (
      <main className="auth-page">
        <Card className="auth-card">
          <CardHeader>
            <p className="eyebrow">IHV field workspace</p>
            <CardTitle>
              {accountMode === "recover"
                ? "Recover your password"
                : accountMode === "reset"
                  ? "Set a new password"
                  : accountMode === "verify-email"
                    ? "Confirm your email"
                    : "Sign in or create an account"}
            </CardTitle>
            <CardDescription>
              {accountMode === "recover"
                ? "We will email a one-time link if this address has a field-workspace account."
                : accountMode === "reset"
                  ? "Choose a new at-least-eight-character password for your field-workspace account."
                  : accountMode === "verify-email"
                    ? "Your account is ready. Open the verification link in your inbox, then return here to sign in."
                    : "Create a field-workspace account with your email and password, or use CILogon. The public map does not require a session."}
            </CardDescription>
          </CardHeader>
          <CardContent className="auth-card-actions">
            {accountMode === "sign-in" || accountMode === "sign-up" ? (
              <div aria-label="Account action" className="auth-mode-toggle" role="group">
                <Button
                  aria-pressed={accountMode === "sign-in"}
                  onClick={() => switchAccountMode("sign-in")}
                  type="button"
                  variant={accountMode === "sign-in" ? "default" : "outline"}
                >
                  Sign in
                </Button>
                <Button
                  aria-pressed={accountMode === "sign-up"}
                  onClick={() => switchAccountMode("sign-up")}
                  type="button"
                  variant={accountMode === "sign-up" ? "default" : "outline"}
                >
                  Create account
                </Button>
              </div>
            ) : null}
            {accountMode === "verify-email" ? (
              <div aria-live="polite" className="auth-confirmation" role="status">
                <strong>Check your inbox</strong>
                <span>
                  Confirm your address from the email we sent. After confirmation, return here
                  and sign in with your new account.
                </span>
              </div>
            ) : (
              <form className="auth-form" onSubmit={(event) => void submitAccount(event)}>
                {accountMode === "sign-up" ? (
                  <label className="auth-field">
                    <span>Name</span>
                    <input
                      autoComplete="name"
                      onChange={(event) => setName(event.target.value)}
                      required
                      type="text"
                      value={name}
                    />
                  </label>
                ) : null}
                {accountMode !== "reset" ? (
                  <label className="auth-field">
                    <span>Email</span>
                    <input
                      autoComplete="email"
                      onChange={(event) => setEmail(event.target.value)}
                      required
                      type="email"
                      value={email}
                    />
                  </label>
                ) : null}
                {accountMode !== "recover" ? (
                  <label className="auth-field">
                    <span>{accountMode === "reset" ? "New password" : "Password"}</span>
                    <input
                      autoComplete={
                        accountMode === "sign-in" ? "current-password" : "new-password"
                      }
                      minLength={8}
                      onChange={(event) => setPassword(event.target.value)}
                      required
                      type="password"
                      value={password}
                    />
                  </label>
                ) : null}
                {accountMode === "sign-up" || accountMode === "reset" ? (
                  <label className="auth-field">
                    <span>Confirm password</span>
                    <input
                      autoComplete="new-password"
                      minLength={8}
                      onChange={(event) => setPasswordConfirmation(event.target.value)}
                      required
                      type="password"
                      value={passwordConfirmation}
                    />
                  </label>
                ) : null}
                <Button disabled={isSubmittingAccount} type="submit">
                  {isSubmittingAccount
                    ? "Working…"
                    : accountMode === "sign-up"
                      ? "Create field account"
                      : accountMode === "recover"
                        ? "Email reset link"
                        : accountMode === "reset"
                          ? "Set new password"
                          : "Sign in with email"}
                </Button>
              </form>
            )}
            {accountMode === "sign-in" ? (
              <Button
                onClick={() => switchAccountMode("recover")}
                type="button"
                variant="link"
              >
                Forgot password?
              </Button>
            ) : null}
            {accountMode === "recover" ||
            accountMode === "reset" ||
            accountMode === "verify-email" ? (
              <Button
                onClick={() => switchAccountMode("sign-in")}
                type="button"
                variant="link"
              >
                Back to sign in
              </Button>
            ) : null}
            {accountMode === "sign-in" || accountMode === "sign-up" ? (
              <>
                <div className="auth-divider" role="separator">
                  <span>or</span>
                </div>
                <Button
                  onClick={() => void signInWithCilogon()}
                  type="button"
                  variant="outline"
                >
                  Continue with CILogon
                </Button>
              </>
            ) : null}
            <a href="/">Back to the public map</a>
            {actionMessage ? (
              <p aria-live="polite" className="auth-success">
                {actionMessage}
              </p>
            ) : null}
            {actionError ? (
              <p aria-live="polite" className="auth-error">
                {actionError}
              </p>
            ) : null}
          </CardContent>
        </Card>
      </main>
    );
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
            <Button onClick={() => void signOut()} type="button" variant="outline">
              Sign out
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
          <FieldCaptureSubmissionForm
            captureSessionId={captureSessionId}
            trackedPosition={scoutMode.latestPosition}
          />
          <ScoutRecordsPanel currentUserId={session.user.id} />
          {actionError ? <p className="auth-error">{actionError}</p> : null}
          <div className="workspace-links">
            <a href="/">Public map</a>
          </div>
        </CardContent>
      </Card>
    </main>
  );
}
