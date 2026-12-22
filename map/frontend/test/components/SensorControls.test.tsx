/**
 * Check the sensor menu: its counts, the history and ring actions, the block and type groups in
 * numeric order with their mixed state, each update that changes only the named sensors, the
 * visibility switch, and the history buttons that send the device names of a group or sensor.
 *
 * @vitest-environment jsdom
 */

import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { SetStateAction } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { SensorControls } from "@/components/SensorControls";
import type { Sensor, SensorGrouping } from "@/types";

import { applyUpdate, onlyUpdate } from "../support/stateUpdates";

afterEach(cleanup);

function sensor(id: string, enabled: boolean, properties: Record<string, string>): Sensor {
  return { enabled, feature: { type: "Feature", id, geometry: null, properties } };
}

// Blocks 2 and 10 sort in numeric order. The last sensor has no block and no device name.
const SENSORS = [
  sensor("s/1", true, {
    block_id: "10",
    description: "Matric at 30 cm",
    influx_device_id: "D1",
    sensor_name: "North probe",
    sensor_type: "Soil",
  }),
  sensor("s2", false, {
    block_id: "2",
    influx_device_id: "D2",
    label: "ATMOS 41 - mid row",
    sensor_name: "Mid row",
  }),
  sensor("s3", true, {
    block_id: "2",
    influx_device_id: "D3",
    sensor_name: "Gate",
    sensor_type: "Soil",
  }),
  sensor("s4", false, { label: "ATMOS 41 - loose", sensor_id: "loose-4" }),
];

function renderControls(
  options: {
    charted?: boolean;
    grouping?: SensorGrouping;
    sensors?: Sensor[];
    visible?: boolean;
  } = {},
) {
  const props = {
    onClearChartedDevices: vi.fn(),
    onOpenHistory: vi.fn(),
    setGrouping: vi.fn(),
    setSensors: vi.fn<(update: SetStateAction<Sensor[]>) => void>(),
    setSensorsVisible: vi.fn(),
  };
  render(
    <SensorControls
      {...props}
      disclosures={{ "panel:sensors": true }}
      grouping={options.grouping ?? "block"}
      hasChartedDevices={options.charted ?? false}
      overlayControls={<p>Overlay controls</p>}
      sensors={options.sensors ?? SENSORS}
      sensorsVisible={options.visible ?? true}
      setDisclosures={() => {}}
    />,
  );
  return {
    props,
    user: userEvent.setup(),
    /** Apply the one sensor update that the user action sent to the given sensors. */
    applied(current: Sensor[] = SENSORS): Sensor[] {
      return applyUpdate(onlyUpdate(props.setSensors), current);
    },
  };
}

function enabledIds(sensors: Sensor[]) {
  return sensors.filter(({ enabled }) => enabled).map(({ feature }) => feature.id);
}

function groupBox(label: string): HTMLElement {
  return screen.getByRole("checkbox", { name: `Toggle ${label} sensors` });
}

function group(label: string): HTMLElement {
  const item = groupBox(label).closest('[data-slot="accordion-item"]');
  if (!(item instanceof HTMLElement)) throw new Error(`no group ${label}`);
  return item;
}

function groupLabels(): string[] {
  return screen
    .getAllByRole("checkbox", { name: /^Toggle .* sensors$/ })
    .map((box) => box.getAttribute("aria-label")!.replace(/^Toggle | sensors$/g, ""));
}

describe("SensorControls", () => {
  it("counts the selected sensors in the menu, each group, and the switch", () => {
    renderControls();
    expect(
      screen.getByRole("button", { name: /^Sensors/ }).querySelector(".count")?.textContent,
    ).toBe("2/4");
    expect(group("2").querySelector(".group-count")?.textContent).toBe("1/2");
    expect(group("10").querySelector(".group-count")?.textContent).toBe("1/1");
    expect(group("Unassigned").querySelector(".group-count")?.textContent).toBe("0/1");
    expect(screen.getByText("2 of 4 sensors selected")).toBeTruthy();
  });

  it("opens the history of all sensors and shows the overlay controls", async () => {
    const { props, user } = renderControls();
    await user.click(screen.getByRole("button", { name: "Open sensor history" }));
    expect(props.onOpenHistory.mock.calls).toEqual([[null]]);
    expect(screen.getByText("Overlay controls")).toBeTruthy();
  });

  it("offers to clear the chart rings only while devices are charted", async () => {
    renderControls();
    expect(screen.queryByRole("button", { name: "Clear the rings" })).toBeNull();
    cleanup();
    const { props, user } = renderControls({ charted: true });
    await user.click(screen.getByRole("button", { name: "Clear the rings" }));
    expect(props.onClearChartedDevices).toHaveBeenCalledTimes(1);
  });

  it("uses the shared selection actions as its only button group", () => {
    renderControls();
    expect(
      screen.getAllByRole("group").map((item) => item.getAttribute("aria-label")),
    ).toEqual(["Sensor selection actions"]);
  });

  it("groups by block in numeric order, with sensors that have no block last", () => {
    renderControls();
    expect(groupLabels()).toEqual(["2", "10", "Unassigned"]);
    const names = within(group("2"))
      .getAllByRole("checkbox")
      .slice(1)
      .map((box) => box.closest("label")?.textContent);
    expect(names).toEqual(["Mid rowATMOS 41 - mid row", "Gate"]);
    expect(within(group("10")).getByText("Matric at 30 cm")).toBeTruthy();
  });

  it("groups by sensor type or label, and sends a grouping change", () => {
    const { props } = renderControls({ grouping: "type" });
    expect(groupLabels()).toEqual(["ATMOS 41", "Soil"]);
    const grouping = screen.getByRole("combobox", {
      name: "Group sensors",
    }) as HTMLSelectElement;
    expect(grouping.value).toBe("type");
    fireEvent.change(grouping, { target: { value: "block" } });
    expect(props.setGrouping.mock.calls).toEqual([["block"]]);
  });

  it("shows a group as checked, mixed, or clear", () => {
    renderControls();
    expect(groupBox("2").getAttribute("aria-checked")).toBe("mixed");
    expect(groupBox("10").getAttribute("aria-checked")).toBe("true");
    expect(groupBox("Unassigned").getAttribute("aria-checked")).toBe("false");
  });

  it("selects a whole group in the newest state", async () => {
    const { applied, user } = renderControls();
    await user.click(groupBox("2"));
    const fresh = SENSORS.map((item) => ({ ...item, enabled: false }));
    expect(enabledIds(applied(fresh))).toEqual(["s2", "s3"]);
  });

  it("clears a whole group", async () => {
    const { applied, user } = renderControls();
    await user.click(groupBox("10"));
    expect(enabledIds(applied())).toEqual(["s3"]);
  });

  it("toggles one sensor by its feature ID, with a safe control ID", async () => {
    const { applied, user } = renderControls();
    const box = screen.getByRole("checkbox", { name: /^North probe/ });
    expect(box.id).toBe("sensor-s-1");
    await user.click(box);
    expect(enabledIds(applied())).toEqual(["s3"]);
  });

  it.each([
    ["All", ["s/1", "s2", "s3", "s4"]],
    ["None", []],
    ["Invert", ["s2", "s4"]],
  ])("sends one update for the %s action", async (name, enabled) => {
    const { applied, user } = renderControls();
    await user.click(
      within(screen.getByRole("group", { name: "Sensor selection actions" })).getByRole(
        "button",
        { name },
      ),
    );
    expect(enabledIds(applied())).toEqual(enabled);
  });

  it("shows the selected sensors switch and sends its change", async () => {
    const { props, user } = renderControls({ visible: true });
    const toggle = screen.getByRole("switch", { name: /Show selected sensors/ });
    expect(toggle.getAttribute("aria-checked")).toBe("true");
    await user.click(toggle);
    expect(props.setSensorsVisible.mock.calls[0][0]).toBe(false);
  });

  it("opens the history of a group or a sensor by its device names", async () => {
    const { props, user } = renderControls();
    await user.click(screen.getByRole("button", { name: "Open history for 2 sensors" }));
    await user.click(screen.getByRole("button", { name: "Open history for North probe" }));
    expect(props.onOpenHistory.mock.calls).toEqual([
      [{ title: "2 sensors", devices: ["D2", "D3"] }],
      [{ title: "North probe", devices: ["D1"] }],
    ]);
  });

  it("disables history for a group or sensor with no device name", () => {
    renderControls();
    const button = (name: string) =>
      screen.getByRole("button", { name: `Open history for ${name}` }) as HTMLButtonElement;
    expect(button("Unassigned sensors").disabled).toBe(true);
    expect(button("loose-4").disabled).toBe(true);
    expect(button("Gate").disabled).toBe(false);
  });
});
