/**
 * Check the Scout record revision controls with the Scout API replaced: the edit draft and its
 * trimmed save, the confirmed delete and restore, the history list, the busy state, and the
 * error message of a failed request.
 *
 * @vitest-environment jsdom
 */

import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ScoutRecordRevisionControls } from "@/components/ScoutRecordRevisionControls";
import type { ScoutRecord, ScoutRecordVersion } from "@/fieldCaptureContracts";
import * as scoutApi from "@/fieldCaptureScoutApi";

import { captionedField } from "../support/formFields";
import { scoutRecord } from "../support/scoutFixtures";

vi.mock("@/fieldCaptureScoutApi", () => ({
  deleteScoutRecord: vi.fn(async () => {}),
  editScoutRecord: vi.fn(async () => {}),
  listScoutRecordVersions: vi.fn(async () => []),
  restoreScoutRecordVersion: vi.fn(async () => {}),
}));

const api = vi.mocked(scoutApi);
let confirmAnswer = true;

beforeEach(() => {
  confirmAnswer = true;
  vi.spyOn(window, "confirm").mockImplementation(() => confirmAnswer);
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

const RECORD = scoutRecord({
  event_id: "event-9",
  revision: 3,
  transcript_draft: "Spoken note",
  visibility: "public",
});

function version(revision: number, extra: Partial<ScoutRecordVersion["snapshot"]> = {}) {
  return {
    changed_at: "2026-07-24T18:00:00Z",
    operation: revision === 1 ? "created" : "updated",
    revision,
    snapshot: {
      deleted_at: null,
      event_type: "scout_observation",
      latitude: 38.5,
      longitude: -122.25,
      observed_at: "2026-07-24T18:00:00Z",
      record: { metadata: { title: `Title ${revision}`, transcript_draft: null } },
      session_id: null,
      severity: "high",
      text: `Text ${revision}`,
      visibility: "private",
      ...extra,
    },
  } as ScoutRecordVersion;
}

function renderControls(record: ScoutRecord = RECORD) {
  const onChanged = vi.fn();
  render(<ScoutRecordRevisionControls onChanged={onChanged} record={record} />);
  return { onChanged, user: userEvent.setup() };
}

/** Return a control of the edit form by its caption. */
function field<T extends HTMLElement>(caption: string): T {
  const form = document.querySelector(".scout-record-edit");
  if (!form) throw new Error("no edit form");
  return captionedField<T>(caption, form);
}

function buttonNames(): string[] {
  return screen.getAllByRole("button").map((button) => button.textContent ?? "");
}

describe("ScoutRecordRevisionControls", () => {
  it("offers edit, delete, and history for a live record, and only history once deleted", () => {
    renderControls();
    expect(buttonNames()).toEqual(["Edit record", "Delete record", "View history"]);
    cleanup();
    renderControls({ ...RECORD, deleted_at: "2026-07-25T00:00:00Z" });
    expect(buttonNames()).toEqual(["View history"]);
  });

  it("opens the edit form with the record's values and closes it on cancel", async () => {
    const { user } = renderControls();
    await user.click(screen.getByRole("button", { name: "Edit record" }));
    expect([
      field<HTMLInputElement>("Title / source").value,
      field<HTMLTextAreaElement>("Note").value,
      field<HTMLTextAreaElement>("Editable transcript").value,
      field<HTMLSelectElement>("Record type").value,
      field<HTMLSelectElement>("Severity").value,
      field<HTMLSelectElement>("Visibility").value,
      field<HTMLInputElement>("Latitude").value,
      field<HTMLInputElement>("Longitude").value,
    ]).toEqual([
      "Row 12",
      "Leaf spots on row 12",
      "Spoken note",
      "note",
      "info",
      "public",
      "38.15",
      "-122.25",
    ]);
    await user.click(screen.getByRole("button", { name: "Cancel edit" }));
    expect(document.querySelector(".scout-record-edit")).toBeNull();
  });

  it("saves the trimmed draft against the current revision", async () => {
    const { onChanged, user } = renderControls();
    await user.click(screen.getByRole("button", { name: "Edit record" }));
    fireEvent.change(field("Title / source"), { target: { value: "  Row 13  " } });
    fireEvent.change(field("Note"), { target: { value: " Mildew " } });
    fireEvent.change(field("Editable transcript"), { target: { value: "  " } });
    fireEvent.change(field("Record type"), { target: { value: "scout_observation" } });
    fireEvent.change(field("Severity"), { target: { value: "critical" } });
    fireEvent.change(field("Visibility"), { target: { value: "private" } });
    fireEvent.change(field("Latitude"), { target: { value: "38.5" } });
    fireEvent.change(field("Longitude"), { target: { value: "-122.5" } });
    await user.click(screen.getByRole("button", { name: "Save changes" }));
    expect(api.editScoutRecord.mock.calls).toEqual([
      [
        "event-9",
        {
          event_type: "scout_observation",
          expected_revision: 3,
          latitude: 38.5,
          longitude: -122.5,
          severity: "critical",
          text: "Mildew",
          title: "Row 13",
          transcript_draft: "",
          visibility: "private",
        },
      ],
    ]);
    expect(onChanged).toHaveBeenCalledTimes(1);
    expect(document.querySelector(".scout-record-edit")).toBeNull();
  });

  it("blocks a save with a blank note", async () => {
    const { user } = renderControls();
    await user.click(screen.getByRole("button", { name: "Edit record" }));
    fireEvent.change(field("Note"), { target: { value: "   " } });
    expect(
      screen.getByRole<HTMLButtonElement>("button", { name: "Save changes" }).disabled,
    ).toBe(true);
  });

  it.each([
    [
      "the request's message",
      new Error("Revision 3 is out of date."),
      "Revision 3 is out of date.",
    ],
    ["a general message", "offline", "The record could not be changed."],
  ])("keeps the form open after a failed save and shows %s", async (_, failure, message) => {
    api.editScoutRecord.mockRejectedValueOnce(failure);
    const { onChanged, user } = renderControls();
    await user.click(screen.getByRole("button", { name: "Edit record" }));
    await user.click(screen.getByRole("button", { name: "Save changes" }));
    expect(screen.getByRole("alert").textContent).toBe(message);
    expect(document.querySelector(".scout-record-edit")).not.toBeNull();
    expect(onChanged).not.toHaveBeenCalled();
  });

  it("deletes only after confirmation, against the current revision", async () => {
    confirmAnswer = false;
    const { onChanged, user } = renderControls();
    await user.click(screen.getByRole("button", { name: "Delete record" }));
    expect(api.deleteScoutRecord).not.toHaveBeenCalled();
    confirmAnswer = true;
    await user.click(screen.getByRole("button", { name: "Delete record" }));
    expect(api.deleteScoutRecord.mock.calls).toEqual([["event-9", 3]]);
    expect(onChanged).toHaveBeenCalledTimes(1);
  });

  it("disables every action while a request runs", async () => {
    let finish = () => {};
    api.listScoutRecordVersions.mockImplementationOnce(
      () => new Promise((resolve) => (finish = () => resolve([]))),
    );
    const { user } = renderControls();
    await user.click(screen.getByRole("button", { name: "View history" }));
    expect(screen.getAllByRole<HTMLButtonElement>("button").map((b) => b.disabled)).toEqual([
      true,
      true,
      true,
    ]);
    finish();
    await screen.findByRole("heading", { name: "Record history" });
    expect(screen.getAllByRole<HTMLButtonElement>("button").map((b) => b.disabled)).toEqual([
      false,
      false,
      false,
    ]);
  });

  it("lists each retained version and offers restore only for older live versions", async () => {
    api.listScoutRecordVersions.mockResolvedValueOnce([
      version(1, {
        record: { metadata: { title: null, source: "drone", transcript_draft: "Old" } },
      }),
      version(2, { deleted_at: "2026-07-24T19:00:00Z" }),
      version(3),
    ]);
    const { user } = renderControls();
    await user.click(screen.getByRole("button", { name: "View history" }));
    expect(api.listScoutRecordVersions.mock.calls).toEqual([["event-9"]]);
    const items = await screen.findAllByRole("article");
    expect(items.map((item) => item.querySelector("strong")?.textContent)).toEqual([
      "Version 1 · created",
      "Version 2 · updated",
      "Version 3 · updated",
    ]);
    expect(within(items[0]).getByText("drone")).toBeTruthy();
    expect(within(items[0]).getByText("Transcript: Old")).toBeTruthy();
    expect(within(items[0]).getByText("Text 1")).toBeTruthy();
    expect(within(items[0]).getByText("scout observation · high · private")).toBeTruthy();
    expect(items.map((item) => within(item).queryByRole("button") !== null)).toEqual([
      true,
      false,
      false,
    ]);
  });

  it("restores a version only after confirmation, and closes the history", async () => {
    api.listScoutRecordVersions.mockResolvedValueOnce([version(1), version(3)]);
    confirmAnswer = false;
    const { onChanged, user } = renderControls();
    await user.click(screen.getByRole("button", { name: "View history" }));
    await user.click(await screen.findByRole("button", { name: "Restore this version" }));
    expect(api.restoreScoutRecordVersion).not.toHaveBeenCalled();
    confirmAnswer = true;
    await user.click(screen.getByRole("button", { name: "Restore this version" }));
    expect(api.restoreScoutRecordVersion.mock.calls).toEqual([["event-9", 1, 3]]);
    expect(onChanged).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("heading", { name: "Record history" })).toBeNull();
  });

  it("shows a failed history request", async () => {
    api.listScoutRecordVersions.mockRejectedValueOnce(new Error("History is unavailable."));
    const { user } = renderControls();
    await user.click(screen.getByRole("button", { name: "View history" }));
    expect((await screen.findByRole("alert")).textContent).toBe("History is unavailable.");
  });
});
