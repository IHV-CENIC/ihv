/** Own unauthenticated Field Capture account state and Better Auth lifecycle commands. */

import { useState, type FormEvent } from "react";

import { authClient } from "../authClient";

export type AccountMode = "sign-in" | "sign-up" | "recover" | "reset" | "verify-email";

const EMAIL_VERIFICATION_PENDING_PATH = "/field-capture?registration=pending";

/** Coordinate URL-derived account modes, credential actions, and account-scoped messages. */
export function useFieldCaptureAccount(onAuthenticated: () => Promise<void>) {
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
  const [isSubmittingAccount, setIsSubmittingAccount] = useState(false);

  function clearPasswords() {
    setPassword("");
    setPasswordConfirmation("");
  }

  function switchAccountMode(mode: AccountMode) {
    if (mode === "sign-in" && registrationPending) {
      window.history.replaceState({}, "", "/field-capture");
    }
    setAccountMode(mode);
    setActionError(null);
    setActionMessage(null);
    clearPasswords();
  }

  async function requestPasswordRecovery() {
    const result = await authClient.requestPasswordReset({
      email: email.trim(),
      redirectTo: `${window.location.origin}/field-capture`,
    });
    if (result.error) {
      setActionError(result.error.message || "Unable to start password recovery.");
      return;
    }
    setActionMessage("If that address has an account, a password-reset link is on its way.");
  }

  async function resetAccountPassword() {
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
    clearPasswords();
    setAccountMode("sign-in");
    setActionMessage("Password updated. Sign in with your new password.");
  }

  async function submitNativeAccount(mode: "sign-in" | "sign-up") {
    const result =
      mode === "sign-up"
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
      if (mode === "sign-in" && result.error.code === "EMAIL_NOT_VERIFIED") {
        setActionMessage(
          "Check your inbox for a fresh verification link, then sign in again.",
        );
      }
      setActionError(
        result.error.message ||
          (mode === "sign-up"
            ? "Unable to create that field-workspace account."
            : "Unable to sign in with that email and password."),
      );
      return;
    }
    clearPasswords();
    if (mode === "sign-up") {
      window.history.replaceState({}, "", EMAIL_VERIFICATION_PENDING_PATH);
      setAccountMode("verify-email");
      return;
    }
    await onAuthenticated();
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
      if (accountMode === "recover") await requestPasswordRecovery();
      else if (accountMode === "reset") await resetAccountPassword();
      else if (accountMode === "sign-in" || accountMode === "sign-up") {
        await submitNativeAccount(accountMode);
      }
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
    const result = await authClient.signIn.social({
      callbackURL: "/field-capture",
      errorCallbackURL: "/field-capture",
      provider: "cilogon",
    });
    if (result.error) {
      setActionError(result.error.message || "Unable to start CILogon sign-in.");
    }
  }

  return {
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
  };
}
