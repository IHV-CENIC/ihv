/**
 * Check the sensor history dialog with the public reader replaced by a recording fake and the
 * chart by a stub: the modal and the measurement list, each read and the settings it shares,
 * the aliases it selects for a focus, the map reading and colors, statistic and interval
 * changes, the earlier window, the eight-sensor limit, failures, and the close and cleanup.
 *
 * @vitest-environment jsdom
 */

import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { StrictMode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import SensorHistoryDialog from "@/components/SensorHistoryDialog";
import type {
  SensorHistory,
  SensorHistorySelection,
  SensorSeries,
} from "@/sensorHistoryContract";
import { sensorOverlayModel, type SensorOverlay } from "@/sensorOverlay";
import type { SensorOverlaySelection } from "@/sensorView";
import type { SensorHistoryFocus } from "@/types";

import { stubDialogMethods } from "../support/dialog";
import {
  sensorHistory,
  sensorIdentities,
  sensorSeries,
  summaryBucket,
} from "../support/sensorFixtures";

const client = vi.hoisted(() => ({ measurements: vi.fn(), summaries: vi.fn() }));

vi.mock("@/sensorHistory", () => ({ sensorHistoryClient: client }));
vi.mock("@/components/SensorHistoryChart", () => ({
  SensorHistoryChart: (props: { statistic: string; start: string; stop: string }) => (
    <div
      data-start={props.start}
      data-statistic={props.statistic}
      data-stop={props.stop}
      data-testid="history-chart"
    />
  ),
}));

const HOUR = 60 * 60_000;
const DAY = 24 * HOUR;
const MATRIC = "matric_potential_kpa";
const AIR = "atmos_air_temperature_c";
// The clock stands 30 seconds into a minute, so the default window ends at the minute.
const NOW = Date.parse("2026-10-28T01:00:30Z");
const WINDOW: SensorHistorySelection = {
  measurement: MATRIC,
  start: "2026-10-27T01:00:00.000Z",
  stop: "2026-10-28T01:00:00.000Z",
};

/** Two aliases with readings at fixed hours of a window, as the reader returns them. */
function aliases(selection: SensorHistorySelection): SensorSeries[] {
  const at = (hours: number) =>
    new Date(Date.parse(selection.start) + hours * HOUR).toISOString();
  return [
    sensorSeries("sensor-a", [summaryBucket(at(4), -30), summaryBucket(at(23), -10)], {
      block: "3",
      device_name: "D1",
      label: "North probe",
    }),
    sensorSeries("sensor-b", [summaryBucket(at(11), -20)], { device_name: "D2" }),
  ];
}

/** Answer each read with the two aliases in the requested window and interval. */
function answer(selection: SensorHistorySelection, seconds: number): Promise<SensorHistory> {
  return Promise.resolve(sensorHistory(selection, aliases(selection), seconds));
}

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason: unknown) => void;
  const promise = new Promise<T>((done, fail) => {
    resolve = done;
    reject = fail;
  });
  return { promise, reject, resolve };
}

let dialogMethods: ReturnType<typeof stubDialogMethods>;

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(NOW);
  dialogMethods = stubDialogMethods();
  client.measurements.mockResolvedValue([MATRIC, "unverified_name"]);
  client.summaries.mockImplementation(answer);
});

afterEach(() => {
  cleanup();
  dialogMethods.restore();
  vi.useRealTimers();
  vi.resetAllMocks();
});

function renderDialog(
  props: {
    focus?: SensorHistoryFocus | null;
    overlay?: SensorOverlay | null;
    overlaySelection?: SensorOverlaySelection | null;
  } = {},
) {
  const handlers = { onChartDevices: vi.fn(), onClose: vi.fn(), onShare: vi.fn() };
  const view = render(
    <SensorHistoryDialog
      focus={props.focus ?? null}
      overlay={props.overlay ?? null}
      overlaySelection={props.overlaySelection ?? null}
      {...handlers}
    />,
  );
  return { ...handlers, user: userEvent.setup(), view };
}

function control<T extends HTMLElement>(name: string): T {
  return screen.getByLabelText(name) as T;
}

function options(select: HTMLSelectElement) {
  return [...select.options].map(({ value, textContent }) => [value, textContent]);
}

async function measurementsLoaded() {
  await waitFor(() =>
    expect(control<HTMLSelectElement>("History measurement").disabled).toBe(false),
  );
}

async function loadHistory(user: ReturnType<typeof userEvent.setup>) {
  await measurementsLoaded();
  await user.click(screen.getByRole("button", { name: "Load history" }));
  return screen.findByRole("region", { name: "Loaded sensor history" });
}

function aliasBoxes(): HTMLInputElement[] {
  return within(
    screen.getByRole("group", { name: "Compare up to eight sensors" }),
  ).getAllByRole("checkbox") as HTMLInputElement[];
}

function checkedAliases(): string[] {
  return aliasBoxes()
    .filter((box) => box.checked)
    .map((box) => box.parentElement?.querySelector("code")?.textContent ?? "");
}

/** The map overlay of the latest D1 and D2 readings in a window. */
function overlay(selection: SensorHistorySelection): SensorOverlay {
  const series = aliases(selection);
  return sensorOverlayModel(
    sensorHistory(selection, series),
    "latest",
    ["D1", "D2"],
    sensorIdentities(series),
  );
}

describe("SensorHistoryDialog", () => {
  it("opens as a modal and waits for the measurement list", async () => {
    const list = deferred<string[]>();
    client.measurements.mockReturnValueOnce(list.promise);
    renderDialog();
    expect(dialogMethods.showModal).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("dialog", { name: "Sensor history" })).toBeTruthy();
    expect(
      screen.getByText("Compare readings by public sensor alias and inventory label."),
    ).toBeTruthy();
    const measurement = control<HTMLSelectElement>("History measurement");
    expect(measurement.disabled).toBe(true);
    expect(options(measurement)).toEqual([["", "Loading measurements…"]]);
    expect(
      (screen.getByRole("button", { name: "Load history" }) as HTMLButtonElement).disabled,
    ).toBe(true);

    list.resolve([MATRIC, "unverified_name", AIR]);
    await measurementsLoaded();
    expect(options(measurement)).toEqual([
      [AIR, "Air temperature · ATMOS (°C)"],
      [MATRIC, "Soil matric potential (kPa)"],
    ]);
    expect(measurement.value).toBe(AIR);
  });

  it("opens once when React runs its effects twice, as StrictMode does", async () => {
    render(
      <StrictMode>
        <SensorHistoryDialog
          focus={null}
          onChartDevices={vi.fn()}
          onClose={vi.fn()}
          onShare={vi.fn()}
          overlay={null}
          overlaySelection={null}
        />
      </StrictMode>,
    );
    expect(dialogMethods.showModal).toHaveBeenCalledTimes(1);
    await measurementsLoaded();
  });

  it("starts on the last 24 hours to the minute, hourly, by mean, with no earlier window", async () => {
    renderDialog();
    await measurementsLoaded();
    expect(control<HTMLInputElement>("History start (UTC)").value).toBe("2026-10-27T01:00");
    expect(control<HTMLInputElement>("History stop (UTC)").value).toBe("2026-10-28T01:00");
    expect(control<HTMLSelectElement>("History interval").value).toBe(String(HOUR));
    expect(options(control("History interval")).map(([, text]) => text)).toEqual([
      "5 minutes",
      "15 minutes",
      "1 hour",
      "6 hours",
      "24 hours",
    ]);
    expect(control<HTMLSelectElement>("History statistic").value).toBe("mean");
    expect(options(control("Compare with an earlier window"))).toEqual([
      ["0", "No earlier window"],
      ["1", "1 day earlier"],
      ["7", "7 days earlier"],
      ["28", "28 days earlier"],
    ]);
  });

  it("explains a list with no verified measurement or a failed list, and retries", async () => {
    client.measurements
      .mockResolvedValueOnce(["unverified_name"])
      .mockRejectedValueOnce(new Error("offline"))
      .mockResolvedValueOnce([MATRIC]);
    const { user } = renderDialog();
    expect((await screen.findByRole("alert")).textContent).toBe(
      "No measurements with verified units are available. Retry measurements",
    );
    await user.click(screen.getByRole("button", { name: "Retry measurements" }));
    await waitFor(() =>
      expect(screen.getByRole("alert").textContent).toBe(
        "Measurements are unavailable. Try again. Retry measurements",
      ),
    );
    await user.click(screen.getByRole("button", { name: "Retry measurements" }));
    await measurementsLoaded();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(client.measurements).toHaveBeenCalledTimes(3);
  });

  it("reads the form window, shares its settings, and charts every alias without a focus", async () => {
    const read = deferred<SensorHistory>();
    client.summaries.mockReturnValueOnce(read.promise);
    const { onChartDevices, onShare, user } = renderDialog();
    await measurementsLoaded();
    await user.click(screen.getByRole("button", { name: "Load history" }));
    expect(client.summaries).toHaveBeenCalledWith(WINDOW, 3600, expect.any(AbortSignal));
    expect(screen.getByRole("status").textContent).toBe("Loading readings…");
    expect(onShare).not.toHaveBeenCalled();

    read.resolve(sensorHistory(WINDOW, aliases(WINDOW), 3600));
    const loaded = await screen.findByRole("region", { name: "Loaded sensor history" });
    expect(onShare.mock.calls).toEqual([
      [
        {
          measurement: MATRIC,
          statistic: "mean",
          window: { start: Date.parse(WINDOW.start), stop: Date.parse(WINDOW.stop) },
        },
      ],
    ]);
    expect(within(loaded).getByRole("heading").textContent).toBe(
      "Soil matric potential (kPa)",
    );
    expect(checkedAliases()).toEqual(["sensor-a", "sensor-b"]);
    expect(aliasBoxes().map((box) => box.parentElement?.textContent)).toEqual([
      "sensor-a North probe · Block 3",
      "sensor-b D2",
    ]);
    const chart = screen.getByTestId("history-chart");
    expect([chart.dataset.statistic, chart.dataset.start, chart.dataset.stop]).toEqual([
      "mean",
      WINDOW.start,
      WINDOW.stop,
    ]);
    expect(within(loaded).getByRole("table").querySelector("caption")?.textContent).toBe(
      "Selected sensor observations · kPa",
    );
    // The dialog charts its devices in an effect, which can run after the region shows.
    await waitFor(() => expect(onChartDevices).toHaveBeenCalled());
    expect([...onChartDevices.mock.calls.at(-1)![0].keys()]).toEqual(["D1", "D2"]);
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("charts only the aliases of a focused map sensor", async () => {
    const { user } = renderDialog({ focus: { title: "North probe", devices: ["D1"] } });
    expect(
      screen.getByText("Showing North probe. Load a measurement that these sensors report."),
    ).toBeTruthy();
    await loadHistory(user);
    expect(checkedAliases()).toEqual(["sensor-a"]);
    expect(aliasBoxes()).toHaveLength(2);
  });

  it("says when a focused sensor has no reading in the window, and asks for a sensor", async () => {
    const { user } = renderDialog({ focus: { title: "Gate", devices: ["D9"] } });
    await loadHistory(user);
    expect(checkedAliases()).toEqual([]);
    expect(screen.getAllByRole("status").map((item) => item.textContent)).toEqual([
      "No readings from Gate for this measurement in this window. Choose another measurement or window.",
      "Select a sensor to show its history.",
    ]);
    expect(screen.queryByTestId("history-chart")).toBeNull();
  });

  it("loads the map reading at once for a focus, and shows the map colors", async () => {
    const shown = overlay(WINDOW);
    const { onShare } = renderDialog({
      focus: { title: "North probe", devices: ["D1"] },
      overlay: shown,
      overlaySelection: { measurement: MATRIC, statistic: "latest", window: null },
    });
    expect(
      screen.getByText(
        "Showing North probe. The chart loads the measurement that colors the map.",
      ),
    ).toBeTruthy();
    const loaded = await screen.findByRole("region", { name: "Loaded sensor history" });
    expect(client.summaries).toHaveBeenCalledWith(WINDOW, 3600, expect.any(AbortSignal));
    expect(onShare.mock.calls[0][0].statistic).toBe("mean");
    expect(
      within(loaded).getByText(
        "The map colors this window by the latest reading of each device.",
      ),
    ).toBeTruthy();
    expect(within(loaded).getByRole("list", { name: "Marker color scale" })).toBeTruthy();
    const rows = [...within(loaded).getByRole("table").querySelectorAll("tbody tr")];
    expect(rows.map((row) => row.lastElementChild?.textContent)).toEqual(["-10 kPa"]);
  });

  it("starts on the map window and statistic, and notes when the map colors another window", async () => {
    const mapWindow = {
      start: Date.parse("2026-10-20T00:00:00Z"),
      stop: Date.parse("2026-10-21T00:00:00Z"),
    };
    const { user } = renderDialog({
      overlay: overlay(WINDOW),
      overlaySelection: { measurement: MATRIC, statistic: "max", window: mapWindow },
    });
    await measurementsLoaded();
    expect(control<HTMLInputElement>("History start (UTC)").value).toBe("2026-10-20T00:00");
    expect(control<HTMLInputElement>("History stop (UTC)").value).toBe("2026-10-21T00:00");
    expect(control<HTMLSelectElement>("History statistic").value).toBe("max");
    expect(client.summaries).not.toHaveBeenCalled();
    const loaded = await loadHistory(user);
    expect(
      within(loaded).getByText(
        "The map colors another measurement or window, so the table has no map colors.",
      ),
    ).toBeTruthy();
    expect(within(loaded).queryByRole("list", { name: "Marker color scale" })).toBeNull();
  });

  it("changes the statistic of a loaded window without a read, and shares it", async () => {
    const { onShare, user } = renderDialog();
    await measurementsLoaded();
    await user.selectOptions(control("History statistic"), "min");
    expect(onShare).not.toHaveBeenCalled();
    await loadHistory(user);
    await user.selectOptions(control("History statistic"), "max");
    expect(client.summaries).toHaveBeenCalledTimes(1);
    expect(onShare.mock.calls.map(([settings]) => settings.statistic)).toEqual(["min", "max"]);
    expect(screen.getByTestId("history-chart").dataset.statistic).toBe("max");
  });

  it("merges a coarser interval, and reads the loaded window again for a finer one", async () => {
    const { onShare, user } = renderDialog();
    await loadHistory(user);
    await user.click(aliasBoxes()[1]);
    await user.selectOptions(control("History interval"), String(6 * HOUR));
    expect(client.summaries).toHaveBeenCalledTimes(1);
    expect(screen.getByTestId("history-chart")).toBeTruthy();

    await user.selectOptions(control("History interval"), String(15 * 60_000));
    await waitFor(() => expect(client.summaries).toHaveBeenCalledTimes(2));
    expect(client.summaries.mock.calls[1].slice(0, 2)).toEqual([WINDOW, 900]);
    await screen.findByRole("region", { name: "Loaded sensor history" });
    expect(checkedAliases()).toEqual(["sensor-a"]);
    expect(onShare).toHaveBeenCalledTimes(1);
  });

  it("compares an earlier window and names the selected sensors with no reading in it", async () => {
    const earlier = deferred<SensorHistory>();
    client.summaries.mockImplementationOnce(answer).mockReturnValueOnce(earlier.promise);
    const { user } = renderDialog();
    await measurementsLoaded();
    await user.selectOptions(control("Compare with an earlier window"), "7");
    await user.click(screen.getByRole("button", { name: "Load history" }));
    await waitFor(() => expect(client.summaries).toHaveBeenCalledTimes(2));
    const before = {
      measurement: MATRIC,
      start: new Date(Date.parse(WINDOW.start) - 7 * DAY).toISOString(),
      stop: new Date(Date.parse(WINDOW.stop) - 7 * DAY).toISOString(),
    };
    expect(client.summaries.mock.calls[1].slice(0, 2)).toEqual([before, 3600]);
    expect(screen.getByRole("status").textContent).toBe("Loading the earlier window…");

    earlier.resolve(sensorHistory(before, aliases(before).slice(0, 1), 3600));
    expect(
      (await screen.findByText(/^Dashed lines show the window 7 days earlier/)).textContent,
    ).toBe(
      `Dashed lines show the window 7 days earlier: ${before.start} to ${before.stop}, moved onto the loaded times. 1 selected sensor has no reading in it.`,
    );
    expect(
      screen.getAllByRole("table").map((table) => table.querySelector("caption")?.textContent),
    ).toEqual(["Selected sensor observations · kPa", "Observations 7 days earlier · kPa"]);
  });

  it("keeps the loaded chart when the earlier window fails", async () => {
    client.summaries
      .mockImplementationOnce(answer)
      .mockRejectedValueOnce(new Error("Read timed out."));
    const { user } = renderDialog();
    await measurementsLoaded();
    await user.selectOptions(control("Compare with an earlier window"), "1");
    await user.click(screen.getByRole("button", { name: "Load history" }));
    expect((await screen.findByRole("alert")).textContent).toBe(
      "The earlier window is unavailable. Read timed out.",
    );
    expect(screen.getByTestId("history-chart")).toBeTruthy();
  });

  it("shows a failed read and an empty window", async () => {
    client.summaries
      .mockRejectedValueOnce(new Error("Choose up to 31 days."))
      .mockResolvedValueOnce(sensorHistory(WINDOW, [], 3600));
    const { user } = renderDialog();
    await measurementsLoaded();
    await user.click(screen.getByRole("button", { name: "Load history" }));
    expect((await screen.findByRole("alert")).textContent).toBe("Choose up to 31 days.");
    await user.click(screen.getByRole("button", { name: "Load history" }));
    expect((await screen.findByRole("status")).textContent).toBe(
      "No readings in this window.",
    );
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("selects the first eight aliases of a focus and blocks a ninth", async () => {
    const devices = Array.from({ length: 9 }, (_, index) => `D${index + 1}`);
    client.summaries.mockImplementation((selection: SensorHistorySelection, seconds: number) =>
      Promise.resolve(
        sensorHistory(
          selection,
          devices.map((device, index) =>
            sensorSeries(`sensor-${index + 1}`, [summaryBucket(selection.start, index)], {
              device_name: device,
            }),
          ),
          seconds,
        ),
      ),
    );
    const { user } = renderDialog({ focus: { title: "Block 3 sensors", devices } });
    await loadHistory(user);
    expect(checkedAliases()).toHaveLength(8);
    expect(aliasBoxes()[8].disabled).toBe(true);
    expect(
      screen.getByText("9 sensors match Block 3 sensors. The first eight are selected."),
    ).toBeTruthy();
    await user.click(aliasBoxes()[0]);
    expect(aliasBoxes()[8].disabled).toBe(false);
  });

  it("tells the parent when the close button closes it", async () => {
    const { onClose, user } = renderDialog();
    await user.click(screen.getByRole("button", { name: "Close sensor history" }));
    expect(dialogMethods.close).toHaveBeenCalledTimes(1);
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("stops a pending read when it unmounts", async () => {
    client.summaries.mockReturnValueOnce(deferred<SensorHistory>().promise);
    const { user, view } = renderDialog();
    await measurementsLoaded();
    await user.click(screen.getByRole("button", { name: "Load history" }));
    const signal = client.summaries.mock.calls[0][2] as AbortSignal;
    expect(signal.aborted).toBe(false);
    view.unmount();
    expect(signal.aborted).toBe(true);
  });
});
