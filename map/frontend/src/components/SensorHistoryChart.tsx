/** Render only the line-chart modules needed by the lazy public history panel. */

import { useEffect, useRef } from "react";
import { init, use, type EChartsType } from "echarts/core";
import { LineChart } from "echarts/charts";
import { AriaComponent, GridComponent, TooltipComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";

import type { sensorChartModel, SensorChartStatistic } from "../sensorChart";

use([LineChart, GridComponent, TooltipComponent, AriaComponent, CanvasRenderer]);

type Props = {
  model: ReturnType<typeof sensorChartModel>;
  statistic: SensorChartStatistic;
  start: string;
  stop: string;
};

/** Update the chart in place, track its size and release its renderer on panel close. */
export function SensorHistoryChart({ model, statistic, start, stop }: Props) {
  const element = useRef<HTMLDivElement | null>(null);
  const chart = useRef<EChartsType | null>(null);

  useEffect(() => {
    const node = element.current;
    if (!node) return;
    const instance = init(node, undefined, { renderer: "canvas" });
    chart.current = instance;
    const observer = new ResizeObserver(() => instance.resize());
    observer.observe(node);
    return () => {
      observer.disconnect();
      instance.dispose();
      chart.current = null;
    };
  }, []);

  useEffect(() => {
    const textColor = element.current ? getComputedStyle(element.current).color : "#334155";
    chart.current?.setOption(
      {
        animation: false,
        textStyle: { color: textColor },
        useUTC: true,
        aria: {
          enabled: true,
          label: {
            description: `${model.measurement.label}, ${statistic} in ${model.measurement.unit}. Missing intervals are gaps.${model.comparison ? ` Dashed lines show the window ${model.comparison.label} on the same times.` : ""} Observation summaries follow the chart.`,
          },
        },
        grid: { left: 65, right: 20, top: 30, bottom: 55 },
        xAxis: {
          type: "time",
          axisLabel: { color: textColor },
          nameTextStyle: { color: textColor },
          min: Date.parse(start),
          max: Date.parse(stop),
          name: "UTC",
          nameLocation: "middle",
          nameGap: 35,
        },
        yAxis: {
          type: "value",
          scale: true,
          name: model.measurement.unit,
          axisLabel: { color: textColor },
          nameTextStyle: { color: textColor },
          splitLine: { lineStyle: { color: "#7a8f8466" } },
        },
        tooltip: {
          trigger: "axis",
          renderMode: "richText",
          valueFormatter: (value: unknown) =>
            typeof value === "number"
              ? `${value.toPrecision(5)} ${model.measurement.unit}`
              : "No reading",
        },
        series: model.series,
      },
      { notMerge: true },
    );
  }, [model, statistic, start, stop]);

  return <div className="sensor-history-chart" ref={element} />;
}
