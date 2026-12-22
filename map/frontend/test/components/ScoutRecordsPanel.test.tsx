/**
 * Check the private Scout panel with its records hook replaced by a fixed state: the live and
 * deleted switch, the admin user filter, the selected record's summary and notice, and which
 * edit, sharing, route, and media actions its owner and other readers get.
 *
 * @vitest-environment jsdom
 */

import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ScoutRecordsPanel } from "@/components/ScoutRecordsPanel";
import type { ScoutRecord } from "@/fieldCaptureContracts";
import type { useScoutPrivateRecords } from "@/hooks/useScoutPrivateRecords";

import { scoutMedia, scoutRecord } from "../support/scoutFixtures";

type PrivateState = ReturnType<typeof useScoutPrivateRecords>;
type RevisionProps = { onChanged: () => void; record: ScoutRecord };

const hook = vi.hoisted(() => ({
  args: [] as unknown[],
  revision: undefined as RevisionProps | undefined,
  state: undefined as PrivateState | undefined,
}));

vi.mock("@/hooks/useScoutPrivateRecords", () => ({
  useScoutPrivateRecords: (...args: unknown[]) => {
    hook.args = args;
    if (!hook.state) throw new Error("no records state");
    return hook.state;
  },
}));

vi.mock("@/components/ScoutRecordRevisionControls", () => ({
  ScoutRecordRevisionControls: (props: RevisionProps) => {
    hook.revision = props;
    return <p>Revision controls</p>;
  },
}));

afterEach(() => {
  cleanup();
  hook.args = [];
  hook.revision = undefined;
  hook.state = undefined;
});

const OWN = scoutRecord({
  event_id: "own",
  latitude: 38.1234567,
  longitude: -122.7654321,
  media: [scoutMedia("photo-1")],
  revision: 3,
  text: "Mildew on row 12",
});

function renderPanel(extra: Partial<PrivateState> = {}, isAdmin = false) {
  const state = {
    clearFilters: vi.fn(),
    deletedOnly: false,
    error: null,
    filters: { dateFrom: "", dateTo: "", eventType: "", severity: "", source: "", userId: "" },
    owners: [],
    playback: null,
    records: [OWN],
    refresh: vi.fn(),
    route: null,
    selectRecord: vi.fn(),
    selected: null,
    setDeletedOnly: vi.fn(),
    showPlayback: vi.fn(async () => {}),
    showRoute: vi.fn(async () => {}),
    sources: [],
    status: "1 record",
    toggleVisibility: vi.fn(async () => {}),
    updateFilter: vi.fn(),
    ...extra,
  } as PrivateState;
  hook.state = state;
  render(<ScoutRecordsPanel currentUserId="user-1" isAdmin={isAdmin} />);
  return { state, user: userEvent.setup() };
}

function detail(): HTMLElement {
  const article = document.querySelector<HTMLElement>(".scout-record-detail");
  if (!article) throw new Error("no record detail");
  return article;
}

function statusLines(): string[] {
  return [...detail().querySelectorAll(".workspace-status")].map(
    (line) => line.textContent ?? "",
  );
}

describe("ScoutRecordsPanel", () => {
  it("reads the records of the signed-in user", () => {
    renderPanel({}, true);
    expect(hook.args).toEqual(["user-1", true]);
    expect(screen.getByRole("region", { name: "Scout record browser" })).toBeTruthy();
    expect(screen.getByText("1 record")).toBeTruthy();
  });

  it.each([
    [false, "Show deleted records", true],
    [true, "Show live records", false],
  ])("switches from deleted-only %s", async (deletedOnly, label, next) => {
    const { state, user } = renderPanel({ deletedOnly });
    await user.click(screen.getByRole("button", { name: label }));
    expect(vi.mocked(state.setDeletedOnly).mock.calls).toEqual([[next]]);
  });

  it("clears the filters", async () => {
    const { state, user } = renderPanel();
    await user.click(screen.getByRole("button", { name: "Clear filters" }));
    expect(state.clearFilters).toHaveBeenCalledTimes(1);
  });

  it("lets an admin filter by owner and names the admin's own records", async () => {
    const { state, user } = renderPanel({ owners: ["user-1", "user-2"] }, true);
    const select = screen.getByRole<HTMLSelectElement>("combobox", { name: "User" });
    expect([...select.options].map((option) => [option.value, option.textContent])).toEqual([
      ["", "All users"],
      ["user-1", "Your records"],
      ["user-2", "user-2"],
    ]);
    await user.selectOptions(select, "user-2");
    expect(vi.mocked(state.updateFilter).mock.calls).toEqual([["userId", "user-2"]]);
  });

  it("offers no owner filter to other users", () => {
    renderPanel({ owners: ["user-1"] });
    expect(screen.queryByRole("combobox", { name: "User" })).toBeNull();
  });

  it("shows an error only when there is one", () => {
    renderPanel();
    expect(document.querySelector(".auth-error")).toBeNull();
    cleanup();
    renderPanel({ error: "The records did not load." });
    expect(document.querySelector(".auth-error")?.textContent).toBe(
      "The records did not load.",
    );
  });

  it("shows no detail until a record is selected, then selects from the list", async () => {
    const { state, user } = renderPanel();
    expect(document.querySelector(".scout-record-detail")).toBeNull();
    await user.click(screen.getByRole("button", { name: /^Row 12/ }));
    expect(vi.mocked(state.selectRecord).mock.calls).toEqual([[OWN]]);
  });

  it("summarizes a private record of its owner and gives the owner every action", async () => {
    const { state, user } = renderPanel({ selected: OWN });
    expect(screen.getByRole("heading", { name: "Row 12" })).toBeTruthy();
    expect(screen.getByText("Mildew on row 12")).toBeTruthy();
    expect(statusLines()).toEqual([
      "38.123457, -122.765432 · No source · info · private · version 3",
      "This record is private. Making it public shares its note, location, attachments, and nearby route.",
    ]);
    expect(hook.revision).toEqual({ onChanged: state.refresh, record: OWN });
    await user.click(screen.getByRole("button", { name: "Make public" }));
    await user.click(screen.getByRole("button", { name: "Show route context" }));
    await user.click(screen.getByRole("button", { name: "Play photo-1.jpg" }));
    expect(vi.mocked(state.toggleVisibility).mock.calls).toEqual([[OWN]]);
    expect(vi.mocked(state.showRoute).mock.calls).toEqual([[OWN]]);
    expect(vi.mocked(state.showPlayback).mock.calls).toEqual([[OWN.media[0]]]);
  });

  it("offers to make a public record private and draws its route", () => {
    const record = { ...OWN, source: "drone", visibility: "public" as const };
    renderPanel({
      route: [
        { accuracy_meters: 4, latitude: 38, longitude: -122, observed_at: OWN.observed_at },
      ],
      selected: record,
    });
    expect(screen.getByRole("button", { name: "Make private" })).toBeTruthy();
    expect(statusLines()[0]).toContain(" · drone · ");
    expect(statusLines()[1]).toBe(
      "This record, its attachments, and its nearby route are visible on the public Scout map.",
    );
    expect(screen.getByRole("img", { name: "Route context" })).toBeTruthy();
  });

  it("keeps the edit controls of a deleted record and hides its sharing and media", () => {
    renderPanel({ selected: { ...OWN, deleted_at: "2026-07-25T00:00:00Z" } });
    expect(statusLines()[1]).toBe(
      "This record is hidden from live views. Its history and attachments remain retained.",
    );
    expect(screen.getByText("Revision controls")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Make public" })).toBeNull();
    expect(screen.queryByRole("button", { name: /^Play / })).toBeNull();
  });

  it("gives an admin no edit, sharing, or media actions on another user's record", () => {
    renderPanel({ selected: { ...OWN, owner_id: "user-2" } }, true);
    expect(screen.getByText("Only this record's owner can edit or recover it.")).toBeTruthy();
    expect(hook.revision).toBeUndefined();
    expect(screen.queryByRole("button", { name: "Make public" })).toBeNull();
    expect(screen.queryByRole("button", { name: /^Play / })).toBeNull();
  });
});
