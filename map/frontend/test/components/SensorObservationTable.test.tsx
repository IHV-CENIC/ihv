/**
 * Check the observation table of loaded chart sensors: each alias with its device text, the
 * reading count, range, latest statistic, and source time, the final-interval warning, and the
 * map value and color of each device when the map colors the same window.
 *
 * @vitest-environment jsdom
 */

import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { SensorObservationTable } from "@/components/SensorObservationTable";
import { sensorChartModel, type SensorChartStatistic } from "@/sensorChart";
import { aggregateSensorHistory } from "@/sensorHistoryAggregation";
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
  sensorSeries(
    "sensor-a",
    [
      summaryBucket("2026-10-28T00:00:00Z", -30),
      summaryBucket("2026-10-28T00:45:00Z", -10, "2026-10-28T00:46:00.123456789Z"),
    ],
    { device_name: "D1", label: "North probe", block: "3" },
  ),
  sensorSeries("sensor-b", [summaryBucket("2026-10-28T00:15:00Z", -20.123456)], {
    device_name: "D2",
  }),
  sensorSeries("sensor-c", [], { device_name: "D3" }),
  sensorSeries("sensor-d", [summaryBucket("2026-10-28T00:45:00Z", -5)]),
];
const HISTORY = sensorHistory(
  {
    measurement: "matric_potential_kpa",
    start: "2026-10-28T00:00:00Z",
    stop: "2026-10-28T01:00:00Z",
  },
  SERIES,
  900,
);
const ALIASES = SERIES.map(({ sensor }) => sensor);

function rows(statistic: SensorChartStatistic = "mean") {
  return sensorChartModel(aggregateSensorHistory(HISTORY, 15 * 60_000), ALIASES, statistic)
    .rows;
}

const OVERLAY = sensorOverlayModel(
  HISTORY,
  "latest",
  ["D1", "D2", "D3"],
  sensorIdentities(SERIES),
);

function table() {
  const element = screen.getByRole("table");
  return {
    caption: element.querySelector("caption")?.textContent,
    headings: [...element.querySelectorAll("thead th")].map((cell) => cell.textContent),
    rows: [...element.querySelectorAll("tbody tr")].map((row) =>
      [...row.children].map((cell) => cell.textContent),
    ),
  };
}

describe("SensorObservationTable", () => {
  it("summarizes each alias and warns when the final interval has no reading", () => {
    render(
      <SensorObservationTable
        caption="Selected sensor observations · kPa"
        rows={rows()}
        statistic="mean"
      />,
    );
    expect(table()).toEqual({
      caption: "Selected sensor observations · kPa",
      headings: ["Sensor", "Readings", "Range", "Latest mean", "Latest observation"],
      rows: [
        [
          "sensor-a North probe · Block 3",
          "2",
          "-30 to -10",
          "-10",
          "2026-10-28T00:46:00.123456789Z",
        ],
        [
          "sensor-b D2",
          "1",
          "-20.123 to -20.123",
          "-20.123",
          "2026-10-28T00:15:00Z No reading in the final interval.",
        ],
        [
          "sensor-c D3",
          "0",
          "No reading to No reading",
          "No reading",
          " No reading in the final interval.",
        ],
        ["sensor-d", "1", "-5 to -5", "-5", "2026-10-28T00:45:00Z"],
      ],
    });
  });

  it("names the statistic of the latest value", () => {
    render(<SensorObservationTable caption="Rows" rows={rows("max")} statistic="max" />);
    expect(table().headings[3]).toBe("Latest max");
  });

  it("adds the map value and color of each device when the map colors this window", () => {
    render(
      <SensorObservationTable
        caption="Rows"
        overlay={OVERLAY}
        rows={rows()}
        statistic="mean"
      />,
    );
    const { headings, rows: cells } = table();
    expect(headings.at(-1)).toBe("Map latest reading of the window");
    expect(cells.map((row) => row.at(-1))).toEqual([
      "-10 kPa",
      "-20.12 kPa",
      "No reading",
      "Not on the map",
    ]);
    const swatches = [...screen.getByRole("table").querySelectorAll("tbody tr")].map(
      (row) =>
        (row.lastElementChild?.querySelector(".sensor-overlay-swatch") as HTMLElement | null)
          ?.style.backgroundColor ?? null,
    );
    expect(swatches).toEqual([
      cssRgb(OVERLAY.devices.get("D1")!.color),
      cssRgb(OVERLAY.devices.get("D2")!.color),
      cssRgb(NO_READING_COLOR),
      null,
    ]);
  });

  it("puts each source time in a time element", () => {
    render(<SensorObservationTable caption="Rows" rows={rows()} statistic="mean" />);
    const first = screen.getAllByRole("row")[1];
    expect(within(first).getByText("2026-10-28T00:46:00.123456789Z").tagName).toBe("TIME");
  });
});
