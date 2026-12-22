/**
 * Check the public Scout menu with its records hook replaced by a fixed state: the hook inputs,
 * the record count, the layer switch and filters, and a selected record's public summary with
 * no owner actions.
 *
 * @vitest-environment jsdom
 */

import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createRef } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ScoutPublicMapControls } from "@/components/ScoutPublicMapControls";
import type { useScoutPublicRecords } from "@/hooks/useScoutPublicRecords";

import { scoutMedia, scoutRecord } from "../support/scoutFixtures";

type PublicState = ReturnType<typeof useScoutPublicRecords>;

const hook = vi.hoisted(() => ({
  args: [] as unknown[],
  state: undefined as PublicState | undefined,
}));

vi.mock("@/hooks/useScoutPublicRecords", () => ({
  useScoutPublicRecords: (...args: unknown[]) => {
    hook.args = args;
    if (!hook.state) throw new Error("no public records state");
    return hook.state;
  },
}));

afterEach(() => {
  cleanup();
  hook.args = [];
  hook.state = undefined;
});

const SHARED = scoutRecord({
  event_id: "shared",
  latitude: 38.5,
  longitude: -122.25,
  media: [scoutMedia("photo-1")],
  owner_id: "0123456789abcdef",
  severity: "high",
  source: "phone",
  visibility: "public",
});
const MAP_REF = createRef<never>();

function renderControls(extra: Partial<PublicState> = {}, visible = true) {
  const state = {
    clearFilters: vi.fn(),
    error: null,
    filters: { dateFrom: "", dateTo: "", eventType: "", severity: "", source: "", userId: "" },
    playback: null,
    records: [SHARED, scoutRecord({ event_id: "other", visibility: "public" })],
    route: null,
    selectRecord: vi.fn(async () => {}),
    selected: null,
    showPlayback: vi.fn(async () => {}),
    sources: ["phone"],
    status: "2 public records",
    updateFilter: vi.fn(),
    ...extra,
  } as PublicState;
  hook.state = state;
  const setVisible = vi.fn<(visible: boolean) => void>();
  render(
    <ScoutPublicMapControls
      disclosures={{ "panel:scout": true }}
      mapReady
      mapRef={MAP_REF}
      opacity={60}
      setDisclosures={() => {}}
      setVisible={setVisible}
      styleRevision={4}
      visible={visible}
    />,
  );
  return { setVisible, state, user: userEvent.setup() };
}

describe("ScoutPublicMapControls", () => {
  it("passes the map state and layer settings to the public records hook", () => {
    renderControls({}, false);
    expect(hook.args).toEqual([
      { mapReady: true, mapRef: MAP_REF, opacity: 60, styleRevision: 4, visible: false },
    ]);
  });

  it("counts the public records in the menu and shows the status", () => {
    renderControls();
    expect(
      screen.getByRole("button", { name: /^Scout/ }).querySelector(".count")?.textContent,
    ).toBe("2");
    expect(screen.getByText("2 public records")).toBeTruthy();
  });

  it.each([true, false])(
    "shows the layer switch as %s and sends the opposite",
    async (visible) => {
      const { setVisible, user } = renderControls({}, visible);
      const toggle = screen.getByRole("switch", { name: /Show public Scout points/ });
      expect(toggle.getAttribute("aria-checked")).toBe(String(visible));
      await user.click(toggle);
      expect(setVisible.mock.calls).toEqual([[!visible]]);
    },
  );

  it("clears the filters and filters by a public user ID", async () => {
    const { state, user } = renderControls();
    await user.click(screen.getByRole("button", { name: "Clear filters" }));
    fireEvent.change(screen.getByPlaceholderText("Owner ID"), {
      target: { value: "01234567" },
    });
    expect(state.clearFilters).toHaveBeenCalledTimes(1);
    expect(vi.mocked(state.updateFilter).mock.calls).toEqual([["userId", "01234567"]]);
  });

  it("selects a record from the list", async () => {
    const { state, user } = renderControls();
    await user.click(screen.getAllByRole("button", { name: /^Row 12/ })[0]);
    expect(vi.mocked(state.selectRecord).mock.calls).toEqual([[SHARED]]);
  });

  it("summarizes a selected record by a short owner ID, with media but no owner actions", async () => {
    const { state, user } = renderControls({
      route: [
        { accuracy_meters: 4, latitude: 38, longitude: -122, observed_at: SHARED.observed_at },
      ],
      selected: SHARED,
    });
    const detail = document.querySelector(".scout-record-detail");
    expect(
      [...(detail?.querySelectorAll(".workspace-status") ?? [])].map((p) => p.textContent),
    ).toEqual(["38.500000, -122.250000 · phone · high", "Public scout user 01234567"]);
    expect(screen.getByRole("img", { name: "Route context" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Make (public|private)/ })).toBeNull();
    expect(screen.queryByRole("button", { name: "Show route context" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Play photo-1.jpg" }));
    expect(vi.mocked(state.showPlayback).mock.calls).toEqual([[SHARED.media[0]]]);
  });

  it("names a record with no source and draws no route before one loads", () => {
    renderControls({ route: null, selected: { ...SHARED, source: null } });
    expect(document.querySelector(".scout-record-detail .workspace-status")?.textContent).toBe(
      "38.500000, -122.250000 · No source · high",
    );
    expect(screen.queryByRole("img", { name: "Route context" })).toBeNull();
  });

  it("shows an error only when there is one", () => {
    renderControls();
    expect(document.querySelector(".auth-error")).toBeNull();
    cleanup();
    renderControls({ error: "Public records did not load." });
    expect(document.querySelector(".auth-error")?.textContent).toBe(
      "Public records did not load.",
    );
  });
});
