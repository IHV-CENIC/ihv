/**
 * Check the copy, fields, and actions of FieldCaptureAccountCard in each account mode, with
 * the account hook replaced by a fixed state.
 *
 * @vitest-environment jsdom
 */

import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { FieldCaptureAccountCard } from "@/components/FieldCaptureAccountCard";
import type { AccountMode, useFieldCaptureAccount } from "@/hooks/useFieldCaptureAccount";

type AccountState = ReturnType<typeof useFieldCaptureAccount>;

const hook = vi.hoisted(() => ({ state: undefined as AccountState | undefined }));

vi.mock("@/hooks/useFieldCaptureAccount", () => ({
  useFieldCaptureAccount: () => {
    if (!hook.state) throw new Error("no account state");
    return hook.state;
  },
}));

afterEach(() => {
  cleanup();
  hook.state = undefined;
});

function renderCard(accountMode: AccountMode, extra: Partial<AccountState> = {}) {
  const state: AccountState = {
    accountMode,
    actionError: null,
    actionMessage: null,
    email: "grower@example.test",
    isSubmittingAccount: false,
    name: "Field grower",
    password: "example-password",
    passwordConfirmation: "example-password",
    setEmail: vi.fn(),
    setName: vi.fn(),
    setPassword: vi.fn(),
    setPasswordConfirmation: vi.fn(),
    signInWithCilogon: vi.fn(async () => {}),
    submitAccount: vi.fn(async (event: { preventDefault(): void }) => event.preventDefault()),
    switchAccountMode: vi.fn(),
    ...extra,
  };
  hook.state = state;
  render(<FieldCaptureAccountCard onAuthenticated={async () => {}} />);
  return { state, user: userEvent.setup() };
}

/** Return the visible text of each field label in the form, in page order. */
function fieldLabels(): string[] {
  return [...document.querySelectorAll(".auth-field > span")].map(
    (span) => span.textContent ?? "",
  );
}

const button = (name: string | RegExp) => screen.getByRole("button", { name });
const hasButton = (name: string | RegExp) => screen.queryByRole("button", { name }) !== null;

describe("FieldCaptureAccountCard", () => {
  it.each([
    ["sign-in", "Sign in or create an account", "Sign in with email", ["Email", "Password"]],
    [
      "sign-up",
      "Sign in or create an account",
      "Create field account",
      ["Name", "Email", "Password", "Confirm password"],
    ],
    ["recover", "Recover your password", "Email reset link", ["Email"]],
    ["reset", "Set a new password", "Set new password", ["New password", "Confirm password"]],
  ] as const)(
    "shows the %s heading, fields, and submit label",
    (mode, title, submit, fields) => {
      renderCard(mode);
      expect(screen.getByText(title)).toBeTruthy();
      expect(fieldLabels()).toEqual(fields);
      expect(button(submit).getAttribute("type")).toBe("submit");
    },
  );

  it("shows the inbox notice and no form while the email waits for confirmation", () => {
    renderCard("verify-email");
    expect(screen.getByText("Confirm your email")).toBeTruthy();
    expect(screen.getByRole("status").textContent).toContain("Check your inbox");
    expect(document.querySelector("form")).toBeNull();
    expect(hasButton("Back to sign in")).toBe(true);
    expect(hasButton("Continue with CILogon")).toBe(false);
  });

  it.each([
    ["sign-in", true, true, false],
    ["sign-up", true, false, false],
    ["recover", false, false, true],
    ["reset", false, false, true],
  ] as const)(
    "offers in %s mode: mode toggle and CILogon %s, forgot password %s, back link %s",
    (mode, toggle, forgot, back) => {
      renderCard(mode);
      expect(screen.queryByRole("group", { name: "Account action" }) !== null).toBe(toggle);
      expect(hasButton("Continue with CILogon")).toBe(toggle);
      expect(hasButton("Forgot password?")).toBe(forgot);
      expect(hasButton("Back to sign in")).toBe(back);
    },
  );

  it("marks the current mode in the mode toggle", () => {
    renderCard("sign-up");
    expect(button("Sign in").getAttribute("aria-pressed")).toBe("false");
    expect(button("Create account").getAttribute("aria-pressed")).toBe("true");
  });

  it.each([
    ["sign-in", "Create account", "sign-up"],
    ["sign-up", "Sign in", "sign-in"],
    ["sign-in", "Forgot password?", "recover"],
    ["recover", "Back to sign in", "sign-in"],
    ["verify-email", "Back to sign in", "sign-in"],
  ] as const)("in %s mode, %s switches to %s", async (mode, label, next) => {
    const { state, user } = renderCard(mode);
    await user.click(button(label));
    expect(state.switchAccountMode).toHaveBeenCalledExactlyOnceWith(next);
  });

  it("starts CILogon sign-in", async () => {
    const { state, user } = renderCard("sign-in");
    await user.click(button("Continue with CILogon"));
    expect(state.signInWithCilogon).toHaveBeenCalledOnce();
  });

  it("requires each field and sends each typed value to its setter", async () => {
    const { state, user } = renderCard("sign-up", {
      email: "",
      name: "",
      password: "",
      passwordConfirmation: "",
    });
    const fields = document.querySelectorAll<HTMLInputElement>(".auth-field input");
    const [name, email, password, confirmation] = [...fields];
    expect([...fields].map((field) => field.required)).toEqual([true, true, true, true]);
    await user.type(name, "N");
    await user.type(email, "e");
    await user.type(password, "p");
    await user.type(confirmation, "c");
    expect(state.setName).toHaveBeenCalledWith("N");
    expect(state.setEmail).toHaveBeenCalledWith("e");
    expect(state.setPassword).toHaveBeenCalledWith("p");
    expect(state.setPasswordConfirmation).toHaveBeenCalledWith("c");
    expect(state.submitAccount).not.toHaveBeenCalled();
  });

  it("submits a complete form once", async () => {
    const { state, user } = renderCard("sign-in");
    await user.click(button("Sign in with email"));
    expect(state.submitAccount).toHaveBeenCalledOnce();
  });

  it("disables the submit button and shows progress while an account action runs", () => {
    renderCard("sign-in", { isSubmittingAccount: true });
    const submit = button("Working…") as HTMLButtonElement;
    expect(submit.disabled).toBe(true);
    expect(hasButton("Sign in with email")).toBe(false);
  });

  it("shows the action message and the action error", () => {
    renderCard("recover", { actionMessage: "Link sent", actionError: "Try again later" });
    expect(screen.getByText("Link sent").className).toContain("auth-success");
    expect(screen.getByText("Try again later").className).toContain("auth-error");
  });

  it("gives the sign-in password the current-password hint and an 8-character minimum", () => {
    renderCard("sign-in");
    const password = document.querySelector<HTMLInputElement>('input[type="password"]');
    expect(password?.autocomplete).toBe("current-password");
    expect(password?.minLength).toBe(8);
  });
});
