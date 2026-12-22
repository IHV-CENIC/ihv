/**
 * Check the shared Scout browser parts: each filter field and its key, the record list and its
 * selection, and the media actions, transcripts, and player of a record.
 *
 * @vitest-environment jsdom
 */

import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import {
  ScoutRecordFilterFields,
  ScoutRecordList,
  ScoutRecordMedia,
} from "@/components/ScoutRecordBrowser";
import type { ScoutMedia, ScoutRecordFilters } from "@/fieldCaptureContracts";
import type { ScoutPlayback } from "@/scoutRecordPresentation";

import { captionedField } from "../support/formFields";
import { scoutMedia, scoutRecord } from "../support/scoutFixtures";

afterEach(cleanup);

const FILTERS: ScoutRecordFilters = {
  dateFrom: "2026-07-01",
  dateTo: "2026-07-31",
  eventType: "scout_observation",
  severity: "high",
  source: "drone",
  userId: "",
};

const field = captionedField;

function optionValues(caption: string): string[] {
  return [...field<HTMLSelectElement>(caption).options].map((option) => option.value);
}

describe("ScoutRecordFilterFields", () => {
  function renderFields() {
    const onFilterChange = vi.fn();
    render(
      <ScoutRecordFilterFields
        filters={FILTERS}
        onFilterChange={onFilterChange}
        sources={["drone", "phone"]}
        userFilter={
          <label className="auth-field">
            <span>User slot</span>
            <input readOnly />
          </label>
        }
      />,
    );
    return onFilterChange;
  }

  it("shows each filter value and puts the user filter after the dates", () => {
    renderFields();
    expect(
      [...document.querySelectorAll(".auth-field > span")].map((s) => s.textContent),
    ).toEqual(["From date", "To date", "User slot", "Source", "Event type", "Severity"]);
    expect(field<HTMLInputElement>("From date").value).toBe("2026-07-01");
    expect(field<HTMLInputElement>("To date").value).toBe("2026-07-31");
    expect(field<HTMLSelectElement>("Source").value).toBe("drone");
    expect(field<HTMLSelectElement>("Event type").value).toBe("scout_observation");
    expect(field<HTMLSelectElement>("Severity").value).toBe("high");
  });

  it("offers every source, event type, and severity, and an option for all", () => {
    renderFields();
    expect(optionValues("Source")).toEqual(["", "drone", "phone"]);
    expect(optionValues("Event type")).toEqual(["", "note", "scout_observation"]);
    expect(optionValues("Severity")).toEqual([
      "",
      "info",
      "low",
      "medium",
      "high",
      "critical",
    ]);
  });

  it("sends each change under its own filter key", () => {
    const onFilterChange = renderFields();
    fireEvent.change(field("From date"), { target: { value: "2026-06-01" } });
    fireEvent.change(field("To date"), { target: { value: "2026-06-30" } });
    fireEvent.change(field("Source"), { target: { value: "phone" } });
    fireEvent.change(field("Event type"), { target: { value: "note" } });
    fireEvent.change(field("Severity"), { target: { value: "" } });
    expect(onFilterChange.mock.calls).toEqual([
      ["dateFrom", "2026-06-01"],
      ["dateTo", "2026-06-30"],
      ["source", "phone"],
      ["eventType", "note"],
      ["severity", ""],
    ]);
  });
});

describe("ScoutRecordList", () => {
  const RECORDS = [
    scoutRecord({ event_id: "a", title: "Row 12" }),
    scoutRecord({
      event_id: "b",
      event_type: "scout_observation",
      severity: "high",
      source: "drone",
      title: "  ",
    }),
    scoutRecord({ event_id: "c", event_type: "scout_observation", title: null }),
  ];

  it("lists each record by title, source, or type, with its type and severity", () => {
    render(<ScoutRecordList onSelect={() => {}} records={RECORDS} selectedEventId="b" />);
    const items = screen.getAllByRole("button");
    expect(items.map((item) => item.querySelector("strong")?.textContent)).toEqual([
      "Row 12",
      "drone",
      "scout observation",
    ]);
    expect(items.map((item) => item.lastElementChild?.textContent)).toEqual([
      "note · info",
      "scout observation · high",
      "scout observation · info",
    ]);
    expect(items.map((item) => item.dataset.selected)).toEqual(["false", "true", "false"]);
  });

  it("selects the clicked record", async () => {
    const onSelect = vi.fn();
    render(<ScoutRecordList onSelect={onSelect} records={RECORDS} selectedEventId={null} />);
    await userEvent.setup().click(screen.getByRole("button", { name: /^drone/ }));
    expect(onSelect.mock.calls).toEqual([[RECORDS[1]]]);
  });
});

describe("ScoutRecordMedia", () => {
  const PHOTO = scoutMedia("photo-1");
  const AUDIO = scoutMedia("audio-1", {
    content_type: "audio/webm",
    filename: null,
    media_kind: "audio",
    transcript: "Mildew on the west side",
  });
  const PENDING = scoutMedia("video-1", {
    content_type: "video/webm",
    filename: "walk.webm",
    media_kind: "video",
    processing_status: "awaiting_upload",
  });
  const RECORD = scoutRecord({ media: [PHOTO, AUDIO, PENDING] });

  function renderMedia(playback: ScoutPlayback = null) {
    const onShowPlayback = vi.fn<(media: ScoutMedia) => void>();
    render(
      <ScoutRecordMedia
        context={<p>Route slot</p>}
        leadingActions={<button type="button">Make public</button>}
        onShowPlayback={onShowPlayback}
        playback={playback}
        record={RECORD}
      />,
    );
    return { onShowPlayback, user: userEvent.setup() };
  }

  it("puts the record actions first, then one play button per attachment", () => {
    renderMedia();
    expect(screen.getAllByRole("button").map((button) => button.textContent)).toEqual([
      "Make public",
      "Play photo-1.jpg",
      "Play audio",
      "Play walk.webm",
    ]);
    expect(
      screen.getByRole<HTMLButtonElement>("button", { name: "Play walk.webm" }).disabled,
    ).toBe(true);
  });

  it("plays the chosen attachment", async () => {
    const { onShowPlayback, user } = renderMedia();
    await user.click(screen.getByRole("button", { name: "Play audio" }));
    expect(onShowPlayback.mock.calls).toEqual([[AUDIO]]);
  });

  it("shows each transcript and the context", () => {
    renderMedia();
    expect(screen.getByText("Mildew on the west side")).toBeTruthy();
    expect(screen.getByText("Route slot")).toBeTruthy();
  });

  it.each([
    ["photo", PHOTO, "img"],
    ["audio", AUDIO, "audio"],
    ["video", PENDING, "video"],
  ] as const)("shows a %s in its own player", (_, media, tag) => {
    renderMedia({ media, url: "blob:media" });
    const players = document.querySelectorAll("img, audio, video");
    expect([...players].map((player) => player.tagName.toLowerCase())).toEqual([tag]);
    expect(players[0].getAttribute("src")).toBe("blob:media");
  });

  it("names a photo by its file, or as a Scout photo", () => {
    renderMedia({ media: PHOTO, url: "blob:a" });
    expect(screen.getByRole("img", { name: "photo-1.jpg" })).toBeTruthy();
    cleanup();
    renderMedia({ media: { ...PHOTO, filename: null }, url: "blob:a" });
    expect(screen.getByRole("img", { name: "Scout photo" })).toBeTruthy();
  });
});
