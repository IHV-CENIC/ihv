/**
 * Check the imagery timeline: the shown date, the slider position for a selected, missing, or
 * absent date, the date sent for a slider index, the disabled slider, and the date labels that
 * follow the slider width.
 *
 * @vitest-environment jsdom
 */

import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { TimelineControl } from "@/components/TimelineControl";

import { FakeResizeObserver, stubResizeObserver } from "../support/resizeObserver";

beforeEach(stubResizeObserver);

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const DATES = ["2026-07-03", "2026-07-24", "2026-08-07"];

function renderTimeline(dates: string[] = DATES, selectedDate: string | null = DATES[1]) {
  const setSelectedDate = vi.fn();
  const view = render(
    <TimelineControl
      dates={dates}
      selectedDate={selectedDate}
      setSelectedDate={setSelectedDate}
    />,
  );
  const slider = screen.getByRole("slider", {
    name: "Select imagery date",
  }) as HTMLInputElement;
  return { setSelectedDate, slider, view };
}

function shownDate(): string | null {
  return screen.getByRole("region", { name: "Imagery timeline" }).querySelector("output")!
    .textContent;
}

function progress(): string {
  return (document.querySelector(".timeline-slider") as HTMLElement).style.getPropertyValue(
    "--timeline-progress",
  );
}

function labels(): string[] {
  return [...document.querySelectorAll(".timeline-slider-mark-label")].map(
    (label) => label.textContent ?? "",
  );
}

describe("TimelineControl", () => {
  it("shows the selected date in UTC and puts the slider on it", () => {
    const { slider } = renderTimeline();
    expect(shownDate()).toBe("7/24/26");
    expect(slider.type).toBe("range");
    expect([slider.min, slider.max, slider.step, slider.value]).toEqual(["0", "2", "1", "1"]);
    expect(slider.getAttribute("aria-valuetext")).toBe("2026-07-24");
    expect(slider.disabled).toBe(false);
    expect(progress()).toBe("50%");
  });

  it("shows all capture dates and puts the slider on the newest date with no selection", () => {
    const { slider } = renderTimeline(DATES, null);
    expect(shownDate()).toBe("All capture dates");
    expect(slider.value).toBe("2");
    expect(slider.getAttribute("aria-valuetext")).toBe("2026-08-07");
    expect(progress()).toBe("100%");
  });

  it("puts the slider at the start for a date that is not in the list", () => {
    const { slider } = renderTimeline(DATES, "2026-01-05");
    expect(shownDate()).toBe("1/5/26");
    expect(slider.value).toBe("0");
    expect(slider.getAttribute("aria-valuetext")).toBe("2026-07-03");
    expect(progress()).toBe("0%");
  });

  it("sends the date at the chosen slider index", () => {
    const { setSelectedDate, slider } = renderTimeline();
    fireEvent.change(slider, { target: { value: "0" } });
    fireEvent.change(slider, { target: { value: "2" } });
    expect(setSelectedDate.mock.calls).toEqual([["2026-07-03"], ["2026-08-07"]]);
  });

  it("disables the slider with one date or none", () => {
    const one = renderTimeline(["2026-07-03"], "2026-07-03");
    expect(one.slider.disabled).toBe(true);
    expect([one.slider.max, one.slider.value]).toEqual(["0", "0"]);
    expect(progress()).toBe("0%");
    expect(labels()).toEqual(["7/3/26"]);
    one.view.unmount();

    const none = renderTimeline([], null);
    expect(none.slider.disabled).toBe(true);
    expect(none.slider.getAttribute("aria-valuetext")).toBe("");
    expect(labels()).toEqual([]);
  });

  it("labels the first and last dates, then about one date per 80 pixels of slider", () => {
    const dates = Array.from(
      { length: 10 },
      (_, index) => `2026-07-${String(index + 1).padStart(2, "0")}`,
    );
    renderTimeline(dates, dates[0]);
    expect(labels()).toEqual(["7/1/26", "7/10/26"]);
    const marks = [...document.querySelectorAll<HTMLElement>(".timeline-slider-mark")];
    expect(marks.map((mark) => Number.parseFloat(mark.style.left).toFixed(1))).toEqual(
      dates.map((_, index) => ((index / 9) * 100).toFixed(1)),
    );

    FakeResizeObserver.last!.resize(400);
    expect(labels()).toEqual(["7/1/26", "7/3/26", "7/6/26", "7/8/26", "7/10/26"]);
    FakeResizeObserver.last!.resize(2000);
    expect(labels()).toHaveLength(10);
  });

  it("watches the slider size and stops when it unmounts", () => {
    const { view } = renderTimeline();
    const observer = FakeResizeObserver.last!;
    expect(observer.observe).toHaveBeenCalledWith(document.querySelector(".timeline-slider"));
    view.unmount();
    expect(observer.disconnect).toHaveBeenCalledTimes(1);
  });
});
