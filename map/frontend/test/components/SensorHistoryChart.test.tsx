/**
 * Check the sensor history chart with ECharts replaced by a recording fake: one canvas chart
 * per mount, resized with its element and released on unmount, and options in UTC that carry
 * the window, the unit, the series, an accessible description, and a tooltip with units.
 *
 * @vitest-environment jsdom
 */

import { cleanup, render } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { SensorHistoryChart } from "@/components/SensorHistoryChart";
import { sensorChartProjection } from "@/sensorChart";

import { FakeResizeObserver, stubResizeObserver } from "../support/resizeObserver";
import { sensorHistory, sensorSeries, summaryBucket } from "../support/sensorFixtures";

const echarts = vi.hoisted(() => ({
  instances: [] as {
    setOption: ReturnType<typeof vi.fn>;
    resize: ReturnType<typeof vi.fn>;
    dispose: ReturnType<typeof vi.fn>;
  }[],
  init: vi.fn(),
  registered: [] as unknown[][],
}));

vi.mock("echarts/core", () => ({
  init: (...args: unknown[]) => {
    echarts.init(...args);
    const instance = { setOption: vi.fn(), resize: vi.fn(), dispose: vi.fn() };
    echarts.instances.push(instance);
    return instance;
  },
  use: (...args: unknown[]) => echarts.registered.push(args),
}));
vi.mock("echarts/charts", () => ({ LineChart: "LineChart" }));
vi.mock("echarts/components", () => ({
  AriaComponent: "AriaComponent",
  GridComponent: "GridComponent",
  TooltipComponent: "TooltipComponent",
}));
vi.mock("echarts/renderers", () => ({ CanvasRenderer: "CanvasRenderer" }));

beforeEach(() => {
  stubResizeObserver();
  echarts.instances.length = 0;
  echarts.init.mockClear();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const START = "2026-10-28T00:00:00Z";
const STOP = "2026-10-28T01:00:00Z";
const SERIES = [
  sensorSeries("sensor-a", [summaryBucket("2026-10-28T00:15:00Z", -20)], {
    device_name: "D1",
  }),
];

/** The chart model of one loaded hour, with an optional window seven days earlier. */
function model(earlier = false) {
  const selection = { measurement: "matric_potential_kpa", start: START, stop: STOP };
  const history = sensorHistory(selection, SERIES, 900);
  const before = sensorHistory(
    { ...selection, start: "2026-10-21T00:00:00Z", stop: "2026-10-21T01:00:00Z" },
    [sensorSeries("sensor-a", [summaryBucket("2026-10-21T00:15:00Z", -25)])],
    900,
  );
  const projection = sensorChartProjection(
    history,
    earlier ? { history: before, offsetDays: 7 } : null,
    15 * 60_000,
    ["sensor-a"],
    "mean",
  );
  if (!projection?.model) throw new Error("no chart model");
  return projection.model;
}

type ChartOption = {
  aria: { enabled: boolean; label: { description: string } };
  series: unknown;
  tooltip: { trigger: string; valueFormatter: (value: unknown) => string };
  useUTC: boolean;
  xAxis: { type: string; min: number; max: number; name: string };
  yAxis: { type: string; name: string };
};

function lastOption(index = 0): { option: ChartOption; settings: unknown } {
  const calls = echarts.instances[index].setOption.mock.calls;
  const [option, settings] = calls.at(-1) as [ChartOption, unknown];
  return { option, settings };
}

describe("SensorHistoryChart", () => {
  it("registers only the line chart modules it draws with", () => {
    expect(echarts.registered).toEqual([
      [["LineChart", "GridComponent", "TooltipComponent", "AriaComponent", "CanvasRenderer"]],
    ]);
  });

  it("draws one canvas chart, resizes it with its element, and releases it on unmount", () => {
    const view = render(
      <SensorHistoryChart model={model()} start={START} statistic="mean" stop={STOP} />,
    );
    const element = document.querySelector(".sensor-history-chart");
    expect(echarts.init).toHaveBeenCalledTimes(1);
    expect(echarts.init).toHaveBeenCalledWith(element, undefined, { renderer: "canvas" });
    const [chart] = echarts.instances;
    const observer = FakeResizeObserver.last!;
    expect(observer.observe).toHaveBeenCalledWith(element);
    observer.resize(640);
    expect(chart.resize).toHaveBeenCalledTimes(1);

    view.unmount();
    expect(observer.disconnect).toHaveBeenCalledTimes(1);
    expect(chart.dispose).toHaveBeenCalledTimes(1);
  });

  it("sets the loaded window, the unit, and the model series in UTC", () => {
    const chartModel = model();
    render(
      <SensorHistoryChart model={chartModel} start={START} statistic="mean" stop={STOP} />,
    );
    const { option, settings } = lastOption();
    expect(settings).toEqual({ notMerge: true });
    expect(option.useUTC).toBe(true);
    expect(option.xAxis).toMatchObject({
      type: "time",
      min: Date.parse(START),
      max: Date.parse(STOP),
      name: "UTC",
    });
    expect(option.yAxis).toMatchObject({ type: "value", name: "kPa" });
    expect(option.series).toBe(chartModel.series);
    expect(option.aria.enabled).toBe(true);
    expect(option.aria.label.description).toBe(
      "Soil matric potential, mean in kPa. Missing intervals are gaps. Observation summaries follow the chart.",
    );
  });

  it("describes the dashed lines of an earlier window", () => {
    render(
      <SensorHistoryChart model={model(true)} start={START} statistic="max" stop={STOP} />,
    );
    expect(lastOption().option.aria.label.description).toBe(
      "Soil matric potential, max in kPa. Missing intervals are gaps. Dashed lines show the window 7 days earlier on the same times. Observation summaries follow the chart.",
    );
  });

  it("shows tooltip values with five significant digits and the unit, and names gaps", () => {
    render(<SensorHistoryChart model={model()} start={START} statistic="mean" stop={STOP} />);
    const { tooltip } = lastOption().option;
    expect(tooltip.trigger).toBe("axis");
    expect(tooltip.valueFormatter(-20.123456)).toBe("-20.123 kPa");
    expect(tooltip.valueFormatter(null)).toBe("No reading");
    expect(tooltip.valueFormatter(undefined)).toBe("No reading");
  });

  it("updates the same chart for a new statistic or window", () => {
    const chartModel = model();
    const view = render(
      <SensorHistoryChart model={chartModel} start={START} statistic="mean" stop={STOP} />,
    );
    view.rerender(
      <SensorHistoryChart
        model={chartModel}
        start={START}
        statistic="min"
        stop="2026-10-28T02:00:00Z"
      />,
    );
    expect(echarts.init).toHaveBeenCalledTimes(1);
    expect(echarts.instances[0].setOption).toHaveBeenCalledTimes(2);
    expect(lastOption().option.xAxis.max).toBe(Date.parse("2026-10-28T02:00:00Z"));
    expect(lastOption().option.aria.label.description).toContain("min in kPa");
  });
});
