import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";

import { useFieldCaptureAccount } from "../hooks/useFieldCaptureAccount";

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
