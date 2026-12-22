/**
 * Check the field workspace with the auth client, capture API, Scout mode hook, and capture
 * components replaced by recording fakes: the session gate, the Scout session start, the props
 * each tool gets, the saved panel state, and sign-out.
 *
 * @vitest-environment jsdom
 */

import { act, cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import FieldCaptureWorkspace from "@/FieldCaptureWorkspace";
import type { CapturePosition } from "@/fieldCaptureContracts";
import type { ScoutMode } from "@/hooks/useScoutMode";

type SessionUser = { email: string; id: string; name?: string; role?: string };
type Session = {
  data: { user: SessionUser } | null;
  isPending: boolean;
  refetch: () => Promise<void>;
};

const fake = vi.hoisted(() => ({
  createCaptureSession: undefined as unknown as () => Promise<{ session_id: string }>,
  props: {} as Record<string, Record<string, unknown>>,
  scoutArgs: [] as (string | null)[],
  scoutMode: undefined as unknown as ScoutMode,
  session: undefined as unknown as Session,
  signOut: undefined as unknown as () => Promise<{ error: { message?: string } | null }>,
}));

vi.mock("@/authClient", () => ({
  authClient: {
    signOut: () => fake.signOut(),
    useSession: () => fake.session,
  },
}));
vi.mock("@/fieldCaptureCaptureApi", () => ({
  createCaptureSession: () => fake.createCaptureSession(),
}));
vi.mock("@/hooks/useScoutMode", () => ({
  useScoutMode: (captureSessionId: string | null) => {
    fake.scoutArgs.push(captureSessionId);
    return fake.scoutMode;
  },
}));
vi.mock("@/components/FieldCaptureAccountCard", () => ({
  FieldCaptureAccountCard: (props: Record<string, unknown>) => {
    fake.props.account = props;
    return <div data-testid="account-card" />;
  },
}));
vi.mock("@/components/FieldCaptureSubmissionForm", () => ({
  FieldCaptureSubmissionForm: (props: Record<string, unknown>) => {
    fake.props.form = props;
    return <div data-testid="submission-form" />;
  },
}));
vi.mock("@/components/ScoutModeControls", () => ({
  ScoutModeControls: (props: Record<string, unknown>) => {
    fake.props.scout = props;
    return <div data-testid="scout-controls" />;
  },
}));
vi.mock("@/components/ScoutRecordsPanel", () => ({
  ScoutRecordsPanel: (props: Record<string, unknown>) => {
    fake.props.records = props;
    return <div data-testid="records-panel" />;
  },
}));

const PANELS_KEY = "ihv-field-workspace-panels-v1";
const POSITION = { latitude: 38.5, longitude: -122.75 } as CapturePosition;

beforeEach(() => {
  window.localStorage.clear();
  fake.props = {};
  fake.scoutArgs = [];
  fake.scoutMode = {
    error: null,
    isActive: false,
    latestPosition: POSITION,
    recordingKind: null,
    start: vi.fn(),
    startRecording: vi.fn(async () => {}),
    status: null,
    stop: vi.fn(),
    stopRecording: vi.fn(),
    trackPointCount: 0,
  };
  fake.createCaptureSession = vi.fn(async () => ({ session_id: "session-1" }));
  fake.signOut = vi.fn(async () => ({ error: null }));
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function signedIn(user: Partial<SessionUser> = {}) {
  fake.session = {
    data: { user: { email: "scout@example.org", id: "user-1", name: "Ana", ...user } },
    isPending: false,
    refetch: vi.fn(async () => {}),
  };
  const view = render(<FieldCaptureWorkspace />);
  return { refetch: fake.session.refetch, user: userEvent.setup(), view };
}

function section(name: string): HTMLButtonElement {
  return screen.getByRole("button", { name }) as HTMLButtonElement;
}

function error(): string | null {
  return document.querySelector(".auth-error")?.textContent ?? null;
}

describe("FieldCaptureWorkspace", () => {
  it("shows a status while it checks the session", () => {
    fake.session = { data: null, isPending: true, refetch: vi.fn(async () => {}) };
    render(<FieldCaptureWorkspace />);
    expect(screen.getByRole("main").textContent).toBe(
      "Checking your field-workspace session…",
    );
  });

  it("shows the account card without a user, and reads the session again after sign-in", async () => {
    fake.session = { data: null, isPending: false, refetch: vi.fn(async () => {}) };
    render(<FieldCaptureWorkspace />);
    expect(screen.getByTestId("account-card")).toBeTruthy();
    expect(screen.queryByTestId("submission-form")).toBeNull();
    await act(() => (fake.props.account.onAuthenticated as () => Promise<void>)());
    expect(fake.session.refetch).toHaveBeenCalledTimes(1);
  });

  it("names the user, or the email without a name, and links back to the map", () => {
    signedIn();
    expect(screen.getByText(/^Signed in as Ana\./)).toBeTruthy();
    const close = screen.getByRole("link", { name: "Close workspace and return to map" });
    expect(close.getAttribute("href")).toBe("/");
    cleanup();
    signedIn({ name: "" });
    expect(screen.getByText(/^Signed in as scout@example\.org\./)).toBeTruthy();
  });

  it("marks the page body only while the workspace is mounted", () => {
    const { view } = signedIn();
    expect(document.body.classList.contains("field-capture-page")).toBe(true);
    view.unmount();
    expect(document.body.classList.contains("field-capture-page")).toBe(false);
  });

  it("gives the form no Scout session and the latest Scout position before a start", () => {
    signedIn();
    expect(fake.scoutArgs.at(-1)).toBeNull();
    expect(fake.props.form).toEqual({ captureSessionId: null, trackedPosition: POSITION });
    expect(screen.queryByTestId("scout-controls")).toBeNull();
  });

  it("starts a Scout session and gives it to Scout mode and the form", async () => {
    let finish!: (value: { session_id: string }) => void;
    fake.createCaptureSession = vi.fn(
      () => new Promise<{ session_id: string }>((resolve) => (finish = resolve)),
    );
    const { user } = signedIn();
    await user.click(screen.getByRole("button", { name: "Start a Scout session" }));
    const busy = screen.getByRole("button", {
      name: "Starting Scout session…",
    }) as HTMLButtonElement;
    expect(busy.disabled).toBe(true);

    await act(async () => finish({ session_id: "session-1" }));
    expect(fake.scoutArgs.at(-1)).toBe("session-1");
    expect(fake.props.form.captureSessionId).toBe("session-1");
    expect(fake.props.scout).toEqual({ scoutMode: fake.scoutMode });
    expect(screen.getByText(/^Scout session active\./)).toBeTruthy();
    expect(
      (screen.getByRole("button", { name: "Start a Scout session" }) as HTMLButtonElement)
        .disabled,
    ).toBe(false);
  });

  it("shows a failed start with its message, or a general message", async () => {
    fake.createCaptureSession = vi
      .fn()
      .mockRejectedValueOnce(new Error("Capture is offline."))
      .mockRejectedValueOnce("no reason");
    const { user } = signedIn();
    await user.click(screen.getByRole("button", { name: "Start a Scout session" }));
    expect(error()).toBe("Capture is offline.");
    await user.click(screen.getByRole("button", { name: "Start a Scout session" }));
    expect(error()).toBe("Could not start field capture.");
    expect(screen.queryByTestId("scout-controls")).toBeNull();
  });

  it("opens both panels by default and saves each change", async () => {
    const { user } = signedIn();
    expect(section("Standalone field note").getAttribute("aria-expanded")).toBe("true");
    expect(section("Scout records").getAttribute("aria-expanded")).toBe("true");
    expect(JSON.parse(window.localStorage.getItem(PANELS_KEY)!)).toEqual({
      note: true,
      records: true,
    });
    await user.click(section("Standalone field note"));
    expect(section("Standalone field note").getAttribute("aria-expanded")).toBe("false");
    expect(JSON.parse(window.localStorage.getItem(PANELS_KEY)!)).toEqual({
      note: false,
      records: true,
    });
  });

  it("restores saved panels, and opens a panel whose saved value is not a boolean", () => {
    window.localStorage.setItem(PANELS_KEY, JSON.stringify({ note: false, records: "no" }));
    signedIn();
    expect(section("Standalone field note").getAttribute("aria-expanded")).toBe("false");
    expect(section("Scout records").getAttribute("aria-expanded")).toBe("true");
  });

  it("opens both panels when the saved state is not JSON, and works when storage fails", () => {
    window.localStorage.setItem(PANELS_KEY, "{");
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("storage is off");
    });
    signedIn();
    expect(section("Standalone field note").getAttribute("aria-expanded")).toBe("true");
    expect(section("Scout records").getAttribute("aria-expanded")).toBe("true");
  });

  it.each([
    ["admin", true],
    ["user, admin", true],
    ["user", false],
    [undefined, false],
  ])("gives the records panel the user ID and the admin role for %s", (role, isAdmin) => {
    signedIn({ role });
    expect(fake.props.records).toEqual({ currentUserId: "user-1", isAdmin });
  });

  it("blocks sign-out while Scout mode runs", async () => {
    fake.scoutMode.isActive = true;
    const { refetch, user } = signedIn();
    await user.click(screen.getByRole("button", { name: "Sign out" }));
    expect(error()).toBe("Stop scout mode and wait for any media upload before signing out.");
    expect(fake.signOut).not.toHaveBeenCalled();
    expect(refetch).not.toHaveBeenCalled();
  });

  it("signs out, drops the Scout session, and reads the session again", async () => {
    const { refetch, user } = signedIn();
    await user.click(screen.getByRole("button", { name: "Start a Scout session" }));
    expect(fake.scoutArgs.at(-1)).toBe("session-1");
    await user.click(screen.getByRole("button", { name: "Sign out" }));
    expect(fake.signOut).toHaveBeenCalledTimes(1);
    expect(fake.scoutArgs.at(-1)).toBeNull();
    expect(refetch).toHaveBeenCalledTimes(1);
    expect(error()).toBeNull();
  });

  it("shows a failed sign-out with its message, or a general message", async () => {
    fake.signOut = vi
      .fn()
      .mockResolvedValueOnce({ error: { message: "Session expired." } })
      .mockResolvedValueOnce({ error: {} });
    const { refetch, user } = signedIn();
    await user.click(screen.getByRole("button", { name: "Sign out" }));
    expect(error()).toBe("Session expired.");
    await user.click(screen.getByRole("button", { name: "Sign out" }));
    expect(error()).toBe("Unable to sign out.");
    expect(refetch).not.toHaveBeenCalled();
  });
});
