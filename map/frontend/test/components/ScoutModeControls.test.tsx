/**
 * Check that ScoutModeControls starts and stops scout mode, offers audio and video only while
 * it runs, blocks a second recording, and shows the status, track count, and error.
 *
 * @vitest-environment jsdom
 */

import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ScoutModeControls } from "@/components/ScoutModeControls";
import type { ScoutMode } from "@/hooks/useScoutMode";

afterEach(cleanup);

function renderControls(extra: Partial<ScoutMode> = {}) {
  const scoutMode: ScoutMode = {
    error: null,
    isActive: false,
    latestPosition: null,
    recordingKind: null,
    start: vi.fn(),
    startRecording: vi.fn(async () => {}),
    status: null,
    stop: vi.fn(),
    stopRecording: vi.fn(),
    trackPointCount: 0,
    ...extra,
  };
  render(<ScoutModeControls scoutMode={scoutMode} />);
  return { scoutMode, user: userEvent.setup() };
}

function buttonNames(): string[] {
  return screen.getAllByRole("button").map((button) => button.textContent ?? "");
}

describe("ScoutModeControls", () => {
  it("offers only the start button before scout mode runs", async () => {
    const { scoutMode, user } = renderControls();
    expect(screen.getByRole("region", { name: "Scout mode" })).toBeTruthy();
    expect(buttonNames()).toEqual(["Start scout mode"]);
    await user.click(screen.getByRole("button", { name: "Start scout mode" }));
    expect(scoutMode.start).toHaveBeenCalledTimes(1);
    expect(scoutMode.stop).not.toHaveBeenCalled();
  });

  it("stops scout mode and starts each kind of recording while it runs", async () => {
    const { scoutMode, user } = renderControls({ isActive: true });
    expect(buttonNames()).toEqual(["Stop scout mode", "Record audio", "Record video"]);
    await user.click(screen.getByRole("button", { name: "Record audio" }));
    await user.click(screen.getByRole("button", { name: "Record video" }));
    await user.click(screen.getByRole("button", { name: "Stop scout mode" }));
    expect(vi.mocked(scoutMode.startRecording).mock.calls).toEqual([["audio"], ["video"]]);
    expect(scoutMode.stop).toHaveBeenCalledTimes(1);
    expect(scoutMode.start).not.toHaveBeenCalled();
  });

  it("blocks a second recording and offers to stop the current one", async () => {
    const { scoutMode, user } = renderControls({ isActive: true, recordingKind: "video" });
    expect(
      screen.getByRole<HTMLButtonElement>("button", { name: "Record audio" }).disabled,
    ).toBe(true);
    expect(
      screen.getByRole<HTMLButtonElement>("button", { name: "Record video" }).disabled,
    ).toBe(true);
    await user.click(screen.getByRole("button", { name: "Stop video recording" }));
    expect(scoutMode.stopRecording).toHaveBeenCalledTimes(1);
  });

  it("shows the saved track count until a status replaces it", () => {
    renderControls({ trackPointCount: 12 });
    expect(screen.getByText("Saved track points: 12.")).toBeTruthy();
    cleanup();
    renderControls({ trackPointCount: 12, status: "Uploading audio." });
    expect(screen.getByText("Uploading audio.")).toBeTruthy();
    expect(screen.queryByText("Saved track points: 12.")).toBeNull();
  });

  it("shows an error only when there is one", () => {
    renderControls();
    expect(document.querySelector(".auth-error")).toBeNull();
    cleanup();
    renderControls({ error: "Location permission was denied." });
    expect(document.querySelector(".auth-error")?.textContent).toBe(
      "Location permission was denied.",
    );
  });
});
