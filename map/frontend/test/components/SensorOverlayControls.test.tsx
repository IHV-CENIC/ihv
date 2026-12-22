/**
 * Check the sensor overlay controls: the measurement and statistic choices and the selection
 * each change sends, the load, chart-window, and error states, and the overlay summary with its
 * legend, block table in numeric order, and shared-name note.
 *
 * @vitest-environment jsdom
 */

import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { SensorOverlayControls } from "@/components/SensorOverlayControls";
import type { SensorOverlayState } from "@/hooks/useSensorOverlay";
import { VERIFIED_MEASUREMENTS } from "@/sensorChart";
import { sensorOverlayBlocks, sensorOverlayModel } from "@/sensorOverlay";
import type { SensorOverlaySelection } from "@/sensorView";
import type { MapFeature } from "@/types";

import {
  sensorHistory,
  sensorIdentities,
  sensorSeries,
  summaryBucket,
} from "../support/sensorFixtures";

afterEach(cleanup);

const MATRIC = "matric_potential_kpa";
const HOUR = "2026-12-04T01:00:00Z";
const SERIES = [
  sensorSeries("sensor-a", [summaryBucket(HOUR, 30)], { device_name: "D1" }),
  sensorSeries("sensor-b", [summaryBucket(HOUR, 0)], { device_name: "D2" }),
  sensorSeries("sensor-c", [summaryBucket(HOUR, 3.75)], { device_name: "D3" }),
  sensorSeries("sensor-d", [summaryBucket(HOUR, 9)], { device_name: "SDI-6" }),
  sensorSeries("sensor-e", [summaryBucket(HOUR, 9)], { device_name: "SDI-6" }),
];
const OVERLAY = sensorOverlayModel(
  sensorHistory(
    { measurement: MATRIC, start: "2026-12-03T20:00:00Z", stop: "2026-12-04T20:00:00Z" },
    SERIES,
  ),
  "latest",
  ["D1", "D2", "D3", "D4", "SDI-6"],
  sensorIdentities(SERIES),
);

function feature(device: string, block: string): MapFeature {
  return {
    type: "Feature",
    id: device,
    geometry: null,
    properties: { block_id: block, influx_device_id: device },
  };
}

// Block 2 has three map devices, and D4 has no reading. Block 10 sorts after block 2.
const BLOCKS = sensorOverlayBlocks(OVERLAY, [
  feature("D1", "10"),
  feature("D2", "2"),
  feature("D3", "2"),
  feature("D4", "2"),
]);

const WINDOW = {
  start: Date.parse("2026-12-01T00:00:00Z"),
  stop: Date.parse("2026-12-02T00:00:00Z"),
};

function state(extra: Partial<SensorOverlayState> = {}): SensorOverlayState {
  return { overlay: null, blocks: null, loading: false, error: "", reload: vi.fn(), ...extra };
}

function renderControls(
  selection: SensorOverlaySelection | null,
  overlayState: SensorOverlayState = state(),
) {
  const setSelection = vi.fn();
  render(
    <SensorOverlayControls
      selection={selection}
      setSelection={setSelection}
      state={overlayState}
    />,
  );
  return { reload: overlayState.reload, setSelection, user: userEvent.setup() };
}

function select(caption: string): HTMLSelectElement {
  const span = [...document.querySelectorAll(".imagery-browse-control > span")].find(
    (item) => item.textContent === caption,
  );
  const control = span?.parentElement?.querySelector("select");
  if (!control) throw new Error(`no select ${caption}`);
  return control;
}

function options(control: HTMLSelectElement) {
  return [...control.options].map(({ value, textContent }) => [value, textContent]);
}

describe("SensorOverlayControls", () => {
  it("offers each verified measurement or no reading, and no statistic before a choice", () => {
    renderControls(null);
    const colorBy = select("Color by");
    expect(colorBy.value).toBe("");
    expect(options(colorBy)).toEqual([
      ["", "No reading"],
      ...VERIFIED_MEASUREMENTS.map(({ id, label, unit }) => [id, `${label} (${unit})`]),
    ]);
    expect(() => select("Statistic")).toThrow();
    expect(document.querySelector(".sensor-overlay-status")).toBeNull();
  });

  it("starts with the latest reading of the default window", () => {
    const { setSelection } = renderControls(null);
    fireEvent.change(select("Color by"), { target: { value: MATRIC } });
    expect(setSelection.mock.calls).toEqual([
      [{ measurement: MATRIC, statistic: "latest", window: null }],
    ]);
  });

  it("keeps the statistic and window for a new measurement, and clears with no reading", () => {
    const selection = {
      measurement: "atmos_air_temperature_c",
      statistic: "max",
      window: WINDOW,
    } as const;
    const { setSelection } = renderControls(selection);
    expect(select("Color by").value).toBe("atmos_air_temperature_c");
    fireEvent.change(select("Color by"), { target: { value: MATRIC } });
    fireEvent.change(select("Color by"), { target: { value: "" } });
    expect(setSelection.mock.calls).toEqual([
      [{ measurement: MATRIC, statistic: "max", window: WINDOW }],
      [null],
    ]);
  });

  it("changes only the statistic", () => {
    const selection = { measurement: MATRIC, statistic: "latest", window: WINDOW } as const;
    const { setSelection } = renderControls(selection);
    const statistic = select("Statistic");
    expect(options(statistic)).toEqual([
      ["latest", "Latest reading"],
      ["mean", "Mean"],
      ["min", "Minimum"],
      ["max", "Maximum"],
    ]);
    fireEvent.change(statistic, { target: { value: "min" } });
    expect(setSelection.mock.calls).toEqual([[{ ...selection, statistic: "min" }]]);
  });

  it("names the window it loads, and offers the default window after a chart sets one", async () => {
    const selection = { measurement: MATRIC, statistic: "mean", window: WINDOW } as const;
    const { setSelection, user } = renderControls(selection, state({ loading: true }));
    expect(screen.getByRole("status").textContent).toBe(
      "Loading 2026-12-01 00:00 to 2026-12-02 00:00 UTC…",
    );
    expect(screen.getByText(/The chart set this window\./)).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Use the last 24 hours" }));
    expect(setSelection.mock.calls).toEqual([[{ ...selection, window: null }]]);
  });

  it("names the default window and offers no reset without a chart window", () => {
    renderControls(
      { measurement: MATRIC, statistic: "mean", window: null },
      state({ loading: true }),
    );
    expect(screen.getByRole("status").textContent).toBe("Loading the last 24 hours…");
    expect(screen.queryByRole("button", { name: /Use the last/ })).toBeNull();
  });

  it("shows a failed load with a retry", async () => {
    const overlayState = state({ error: "Sensor readings are unavailable." });
    const { reload, user } = renderControls(
      { measurement: MATRIC, statistic: "latest", window: null },
      overlayState,
    );
    const alert = screen.getByRole("alert");
    expect(alert.textContent).toBe("Sensor readings are unavailable. Try again");
    await user.click(within(alert).getByRole("button", { name: "Try again" }));
    expect(reload).toHaveBeenCalledTimes(1);
  });

  it("explains the overlay window, its legend, and a reload", async () => {
    const { reload, user } = renderControls(
      { measurement: MATRIC, statistic: "latest", window: null },
      state({ overlay: OVERLAY }),
    );
    expect(screen.getByText(/^Latest reading from/).textContent).toBe(
      "Latest reading from 2026-12-03 20:00 UTC to 2026-12-04 20:00 UTC. Reload",
    );
    expect(screen.getByRole("list", { name: "Marker color scale" })).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Reload" }));
    expect(reload).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("summarizes each block in numeric order with its value and device coverage", () => {
    renderControls(
      { measurement: MATRIC, statistic: "latest", window: null },
      state({ overlay: OVERLAY, blocks: BLOCKS }),
    );
    const table = screen.getByRole("table");
    expect(table.querySelector("caption")?.textContent).toBe(
      "Each vineyard block shows the same statistic across its sensors on this scale.",
    );
    expect([...table.querySelectorAll("thead th")].map((cell) => cell.textContent)).toEqual([
      "Block",
      "Latest reading",
      "Devices",
    ]);
    expect(
      [...table.querySelectorAll("tbody tr")].map((row) =>
        [...row.children].map((cell) => cell.textContent),
      ),
    ).toEqual([
      ["2", "1.875 kPa", "2 of 3"],
      ["10", "30 kPa", "1 of 1"],
    ]);
  });

  it("names the devices that share a name and stay gray", () => {
    renderControls(
      { measurement: MATRIC, statistic: "latest", window: null },
      state({ overlay: OVERLAY }),
    );
    expect(
      screen.getByText(
        "More than one device uses the name SDI-6, so those markers stay gray.",
      ),
    ).toBeTruthy();
  });
});
