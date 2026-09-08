import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";

import { useFieldCaptureAccount } from "../hooks/useFieldCaptureAccount";
import type { AccountMode } from "../hooks/useFieldCaptureAccount";

const SIGN_IN_COPY = {
  title: "Sign in or create an account",
  description:
    "Create a field-workspace account with your email and password, or use CILogon. The public map does not require a session.",
  submitLabel: "Sign in with email",
};

/** Keep each account mode's heading, explanation, and submit label together. */
const ACCOUNT_COPY = {
  "sign-in": SIGN_IN_COPY,
  "sign-up": { ...SIGN_IN_COPY, submitLabel: "Create field account" },
  recover: {
    title: "Recover your password",
    description:
      "We will email a one-time link if this address has a field-workspace account.",
    submitLabel: "Email reset link",
  },
  reset: {
    title: "Set a new password",
    description:
      "Choose a new at-least-eight-character password for your field-workspace account.",
    submitLabel: "Set new password",
  },
  "verify-email": {
    title: "Confirm your email",
    description:
      "Your account is ready. Open the verification link in your inbox, then return here to sign in.",
    submitLabel: "Sign in with email",
  },
} satisfies Record<AccountMode, { title: string; description: string; submitLabel: string }>;

/** Callbacks supplied by the authenticated workspace shell. */
interface FieldCaptureAccountCardProps {
  /** Refresh the parent session after a successful native sign-in. */
  onAuthenticated: () => Promise<void>;
}

/** Present the unauthenticated Field Capture account and verification forms. */
export function FieldCaptureAccountCard({ onAuthenticated }: FieldCaptureAccountCardProps) {
  const {
    accountMode,
    actionError,
    actionMessage,
    email,
    isSubmittingAccount,
    name,
    password,
    passwordConfirmation,
    setEmail,
    setName,
    setPassword,
    setPasswordConfirmation,
    signInWithCilogon,
    submitAccount,
    switchAccountMode,
  } = useFieldCaptureAccount(onAuthenticated);
  const copy = ACCOUNT_COPY[accountMode];

  return (
    <main className="auth-page">
      <Card className="auth-card">
        <CardHeader>
          <p className="eyebrow">IHV field workspace</p>
          <CardTitle>{copy.title}</CardTitle>
          <CardDescription>{copy.description}</CardDescription>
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
                {isSubmittingAccount ? "Working…" : copy.submitLabel}
              </Button>
            </form>
          )}
          {accountMode === "sign-in" ? (
            <Button onClick={() => switchAccountMode("recover")} type="button" variant="link">
              Forgot password?
            </Button>
          ) : null}
          {accountMode === "recover" ||
          accountMode === "reset" ||
          accountMode === "verify-email" ? (
            <Button onClick={() => switchAccountMode("sign-in")} type="button" variant="link">
              Back to sign in
            </Button>
          ) : null}
          {accountMode === "sign-in" || accountMode === "sign-up" ? (
            <>
              <div className="auth-divider" role="separator">
                <span>or</span>
              </div>
              <Button onClick={() => void signInWithCilogon()} type="button" variant="outline">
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
