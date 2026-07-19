import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";

import { authClient, fieldCaptureToken } from "./authClient";

type CaptureSessionResponse = { session_id: string };
type AccountMode = "sign-in" | "sign-up";

async function createCaptureSession(): Promise<CaptureSessionResponse> {
  const token = await fieldCaptureToken();
  const response = await fetch("/field-capture-api/v1/sessions", {
    body: JSON.stringify({
      metadata: { client: "ihv-map-web" },
      started_at: new Date().toISOString(),
    }),
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
    },
    method: "POST",
  });
  if (!response.ok) {
    const payload = (await response.json().catch(() => null)) as { detail?: unknown } | null;
    throw new Error(
      typeof payload?.detail === "string" ? payload.detail : "Could not start field capture.",
    );
  }
  return (await response.json()) as CaptureSessionResponse;
}

export default function FieldCaptureWorkspace() {
  const { data: session, isPending, refetch } = authClient.useSession();
  const [accountMode, setAccountMode] = useState<AccountMode>("sign-in");
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [passwordConfirmation, setPasswordConfirmation] = useState("");
  const [actionError, setActionError] = useState<string | null>(null);
  const [captureSessionId, setCaptureSessionId] = useState<string | null>(null);
  const [isSubmittingAccount, setIsSubmittingAccount] = useState(false);
  const [isStartingCapture, setIsStartingCapture] = useState(false);

  function switchAccountMode(mode: AccountMode) {
    setAccountMode(mode);
    setActionError(null);
    setPassword("");
    setPasswordConfirmation("");
  }

  async function submitAccount(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setActionError(null);
    if (accountMode === "sign-up" && password !== passwordConfirmation) {
      setActionError("Passwords do not match.");
      return;
    }

    setIsSubmittingAccount(true);
    try {
      const result =
        accountMode === "sign-up"
          ? await authClient.signUp.email({
              callbackURL: "/field-capture",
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
      await refetch();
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
            <CardTitle>Sign in or create an account</CardTitle>
            <CardDescription>
              Create a field-workspace account with your email and password, or use CILogon.
              The public map does not require a session.
            </CardDescription>
          </CardHeader>
          <CardContent className="auth-card-actions">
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
              <label className="auth-field">
                <span>Password</span>
                <input
                  autoComplete={
                    accountMode === "sign-up" ? "new-password" : "current-password"
                  }
                  minLength={8}
                  onChange={(event) => setPassword(event.target.value)}
                  required
                  type="password"
                  value={password}
                />
              </label>
              {accountMode === "sign-up" ? (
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
                  ? accountMode === "sign-up"
                    ? "Creating account…"
                    : "Signing in…"
                  : accountMode === "sign-up"
                    ? "Create field account"
                    : "Sign in with email"}
              </Button>
            </form>
            <div className="auth-divider" role="separator">
              <span>or</span>
            </div>
            <Button onClick={() => void signInWithCilogon()} type="button" variant="outline">
              Continue with CILogon
            </Button>
            <a href="/">Back to the public map</a>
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
        <CardHeader>
          <p className="eyebrow">IHV field workspace</p>
          <CardTitle>Ready for field capture</CardTitle>
          <CardDescription>
            Signed in as {session.user.name || session.user.email}. Field records and media
            stay scoped to your account.
          </CardDescription>
        </CardHeader>
        <CardContent className="auth-card-actions">
          <Button
            disabled={isStartingCapture}
            onClick={() => void startCapture()}
            type="button"
          >
            {isStartingCapture ? "Starting capture…" : "Start a field session"}
          </Button>
          {captureSessionId ? (
            <p className="workspace-status">
              Field session active. The next note, scout, and media controls will use this
              session.
            </p>
          ) : null}
          {actionError ? <p className="auth-error">{actionError}</p> : null}
          <div className="workspace-links">
            <a href="/">Public map</a>
            <Button onClick={() => void signOut()} type="button" variant="outline">
              Sign out
            </Button>
          </div>
        </CardContent>
      </Card>
    </main>
  );
}
