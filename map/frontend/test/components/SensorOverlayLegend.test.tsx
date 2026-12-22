/**
 * Check that SensorOverlayLegend lists each scale color with its value and unit, then the
 * no-reading color, for an overlay that the real overlay model builds.
 *
 * @vitest-environment jsdom
 */

import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { OverlaySwatch, SensorOverlayLegend } from "@/components/SensorOverlayLegend";
import { NO_READING_COLOR, sensorOverlayModel } from "@/sensorOverlay";

import { cssRgb } from "../support/color";
import {
  sensorHistory,
  sensorIdentities,
  sensorSeries,
  summaryBucket,
} from "../support/sensorFixtures";

afterEach(cleanup);

const SERIES = [
  sensorSeries("sensor-a", [summaryBucket("2026-12-04T01:00:00Z", 30)], { device_name: "D1" }),
  sensorSeries("sensor-b", [summaryBucket("2026-12-04T01:00:00Z", 0)], { device_name: "D2" }),
];

/** The overlay of the latest reading of D1 and D2 in one day of soil matric potential. */
function overlay(series = SERIES) {
  return sensorOverlayModel(
    sensorHistory(
      {
        measurement: "matric_potential_kpa",
        start: "2026-12-03T20:00:00Z",
        stop: "2026-12-04T20:00:00Z",
      },
      series,
    ),
    "latest",
    ["D1", "D2"],
    sensorIdentities(series),
  );
}

function rows() {
  return [...screen.getByRole("list", { name: "Marker color scale" }).children].map(
    (item) => ({
      color: (item.querySelector(".sensor-overlay-swatch") as HTMLElement).style
        .backgroundColor,
      text: item.textContent,
    }),
  );
}

describe("SensorOverlayLegend", () => {
  it("lists the five scale stops with their unit, then the no-reading color", () => {
    const model = overlay();
    render(<SensorOverlayLegend overlay={model} />);
    expect(rows()).toEqual([
      ...model.legend.map(({ color }, index) => ({
        color: cssRgb(color),
        text: `${["0", "7.5", "15", "22.5", "30"][index]} kPa`,
      })),
      { color: cssRgb(NO_READING_COLOR), text: "No reading" },
    ]);
  });

  it("shows one stop when every device has the same value", () => {
    const same = SERIES.map((item) => ({
      ...item,
      buckets: [summaryBucket("2026-12-04T01:00:00Z", 12.34567)],
    }));
    render(<SensorOverlayLegend overlay={overlay(same)} />);
    expect(rows().map(({ text }) => text)).toEqual(["12.35 kPa", "No reading"]);
  });

  it("hides the swatch from assistive technology", () => {
    render(<OverlaySwatch color="#21918c" />);
    const swatch = document.querySelector(".sensor-overlay-swatch") as HTMLElement;
    expect(swatch.getAttribute("aria-hidden")).toBe("true");
    expect(swatch.style.backgroundColor).toBe(cssRgb("#21918c"));
  });
});
