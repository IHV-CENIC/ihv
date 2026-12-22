/**
 * Check the field record form with its submission hook replaced by a fixed state: the session
 * and standalone copy, each field and its setter, the required note or transcript, the location
 * controls and picker, the attachments, and the submit state.
 *
 * @vitest-environment jsdom
 */

import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { FieldCaptureSubmissionForm } from "@/components/FieldCaptureSubmissionForm";
import type { CapturePosition } from "@/fieldCaptureContracts";
import type { useFieldCaptureSubmission } from "@/hooks/useFieldCaptureSubmission";

import { captionedField } from "../support/formFields";

type SubmissionState = ReturnType<typeof useFieldCaptureSubmission>;
type PickerProps = {
  disabled?: boolean;
  latitude: string;
  longitude: string;
  onPositionChange: (position: { latitude: string; longitude: string }) => void;
};

const hook = vi.hoisted(() => ({
  args: [] as unknown[],
  picker: undefined as PickerProps | undefined,
  state: undefined as SubmissionState | undefined,
}));

vi.mock("@/hooks/useFieldCaptureSubmission", () => ({
  useFieldCaptureSubmission: (...args: unknown[]) => {
    hook.args = args;
    if (!hook.state) throw new Error("no submission state");
    return hook.state;
  },
}));

vi.mock("@/components/GpsCoordinatePicker", () => ({
  GpsCoordinatePicker: (props: PickerProps) => {
    hook.picker = props;
    return <div data-testid="picker" />;
  },
}));

afterEach(() => {
  cleanup();
  hook.args = [];
  hook.picker = undefined;
  hook.state = undefined;
});

const TRACKED: CapturePosition = {
  accuracyMeters: 4,
  altitudeMeters: null,
  headingDegrees: null,
  latitude: 38.15,
  longitude: -122.25,
  observedAt: "2026-07-24T18:00:00Z",
  speedMps: null,
};

function renderForm(
  extra: Partial<SubmissionState> = {},
  props: { captureSessionId?: string | null; trackedPosition?: CapturePosition | null } = {},
) {
  const state = {
    eventType: "note",
    files: [],
    isSubmitting: false,
    latitude: "38.15",
    locationLockedToScoutTrack: false,
    longitude: "-122.25",
    message: null,
    note: "Leaf spots",
    recordScope: "standalone",
    selectFiles: vi.fn(),
    sessionId: null,
    setEventType: vi.fn(),
    setLatitude: vi.fn(),
    setLongitude: vi.fn(),
    setNote: vi.fn(),
    setPickedLocation: vi.fn(),
    setRecordScope: vi.fn(),
    setSeverity: vi.fn(),
    setTitle: vi.fn(),
    setTranscript: vi.fn(),
    setVisibility: vi.fn(),
    severity: "info",
    submit: vi.fn(async (event: { preventDefault(): void }) => event.preventDefault()),
    title: "",
    transcript: "",
    useCurrentLocation: vi.fn(),
    visibility: "private",
    ...extra,
  } as SubmissionState;
  hook.state = state;
  render(<FieldCaptureSubmissionForm {...props} />);
  return { state, user: userEvent.setup() };
}

const field = captionedField;

function optionValues(select: HTMLSelectElement): string[] {
  return [...select.options].map((option) => option.value);
}

describe("FieldCaptureSubmissionForm", () => {
  it("offers a standalone note with no Scout session", () => {
    renderForm();
    expect(hook.args).toEqual([null, null]);
    expect(
      screen.getByText(
        "Save a note and attachments without starting a GPS-tracking Scout session.",
      ),
    ).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "Session field record" })).toBeNull();
    expect(document.querySelector("select option[value='session']")).toBeNull();
  });

  it("offers a session record and sends the chosen scope", async () => {
    const { state, user } = renderForm(
      { sessionId: "session-1" },
      { captureSessionId: "session-1", trackedPosition: TRACKED },
    );
    expect(hook.args).toEqual(["session-1", TRACKED]);
    expect(screen.getByRole("heading", { name: "Session field record" })).toBeTruthy();
    expect(
      screen.getByText("This record will use the active Scout session and its GPS context."),
    ).toBeTruthy();
    const scope = field<HTMLSelectElement>("Save as");
    expect(optionValues(scope)).toEqual(["standalone", "session"]);
    await user.selectOptions(scope, "session");
    await user.selectOptions(scope, "standalone");
    expect(vi.mocked(state.setRecordScope).mock.calls).toEqual([["session"], ["standalone"]]);
    expect(
      screen.getByText("Scout mode keeps this record at the latest track point."),
    ).toBeTruthy();
  });

  it("sends the record type, severity, and visibility", async () => {
    const { state, user } = renderForm();
    expect(optionValues(field("Record type"))).toEqual(["note", "scout_observation"]);
    expect(optionValues(field("Severity"))).toEqual([
      "info",
      "low",
      "medium",
      "high",
      "critical",
    ]);
    expect(optionValues(field("Visibility"))).toEqual(["private", "public"]);
    await user.selectOptions(field("Record type"), "scout_observation");
    await user.selectOptions(field("Severity"), "high");
    await user.selectOptions(field("Visibility"), "public");
    expect(vi.mocked(state.setEventType).mock.calls).toEqual([["scout_observation"]]);
    expect(vi.mocked(state.setSeverity).mock.calls).toEqual([["high"]]);
    expect(vi.mocked(state.setVisibility).mock.calls).toEqual([["public"]]);
  });

  it("warns what a public record shares", () => {
    const warning = /Public records share this note, location, attachments/;
    renderForm();
    expect(screen.queryByText(warning)).toBeNull();
    cleanup();
    renderForm({ visibility: "public" });
    expect(screen.getByText(warning)).toBeTruthy();
  });

  it("sends each text field to its own setter", () => {
    const { state } = renderForm();
    fireEvent.change(field("Title / source"), { target: { value: "Row 12" } });
    fireEvent.change(field("Note"), { target: { value: "Mildew" } });
    fireEvent.change(field("Editable transcript"), { target: { value: "Spoken note" } });
    fireEvent.change(field("Latitude"), { target: { value: "38.2" } });
    fireEvent.change(field("Longitude"), { target: { value: "-122.3" } });
    expect(vi.mocked(state.setTitle).mock.calls).toEqual([["Row 12"]]);
    expect(vi.mocked(state.setNote).mock.calls).toEqual([["Mildew"]]);
    expect(vi.mocked(state.setTranscript).mock.calls).toEqual([["Spoken note"]]);
    expect(vi.mocked(state.setLatitude).mock.calls).toEqual([["38.2"]]);
    expect(vi.mocked(state.setLongitude).mock.calls).toEqual([["-122.3"]]);
  });

  it.each([
    ["only a note", "Leaf spots", "", [true, false]],
    ["only a transcript", "", "Spoken note", [false, true]],
    ["neither", "", "", [true, true]],
    ["both", "Leaf spots", "Spoken note", [false, false]],
  ])("requires the note or transcript with %s", (_, note, transcript, required) => {
    renderForm({ note, transcript });
    expect([
      field<HTMLTextAreaElement>("Note").required,
      field<HTMLTextAreaElement>("Editable transcript").required,
    ]).toEqual(required);
  });

  it("bounds the coordinates and asks for the current GPS position", async () => {
    const { state, user } = renderForm();
    const latitude = field<HTMLInputElement>("Latitude");
    const longitude = field<HTMLInputElement>("Longitude");
    expect([latitude.min, latitude.max, latitude.required]).toEqual(["-90", "90", true]);
    expect([longitude.min, longitude.max, longitude.required]).toEqual(["-180", "180", true]);
    await user.click(screen.getByRole("button", { name: "Use current GPS" }));
    expect(state.useCurrentLocation).toHaveBeenCalledTimes(1);
  });

  it("gives the picker the coordinates, its lock, and the picked-location setter", () => {
    const { state } = renderForm({ locationLockedToScoutTrack: true });
    expect(hook.picker).toMatchObject({
      disabled: true,
      latitude: "38.15",
      longitude: "-122.25",
      onPositionChange: state.setPickedLocation,
    });
  });

  it("accepts photos, audio, and video, and lists each file's status", async () => {
    const photo = new File(["x"], "row12.jpg", { type: "image/jpeg", lastModified: 1 });
    const { state, user } = renderForm({
      files: [{ file: photo, message: "Queued for transcription", status: "queued" }],
    });
    const input = field<HTMLInputElement>("Photos, audio, or video");
    expect([input.accept, input.multiple]).toEqual(["image/*,audio/*,video/*", true]);
    await user.upload(input, photo);
    expect(vi.mocked(state.selectFiles).mock.calls[0][0]?.[0]).toBe(photo);
    const item = document.querySelector(".capture-upload-status li");
    expect(item?.getAttribute("data-status")).toBe("queued");
    expect(item?.textContent).toBe("row12.jpgQueued for transcription");
  });

  it("submits the form once", async () => {
    const { state, user } = renderForm();
    await user.click(screen.getByRole("button", { name: "Save field record" }));
    expect(state.submit).toHaveBeenCalledTimes(1);
  });

  it("blocks a second submit while saving and shows the message", () => {
    renderForm({ isSubmitting: true, message: "Field record saved." });
    expect(
      screen.getByRole<HTMLButtonElement>("button", { name: "Saving field record…" }).disabled,
    ).toBe(true);
    expect(screen.getByText("Field record saved.")).toBeTruthy();
  });
});
