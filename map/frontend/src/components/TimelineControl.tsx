import { useEffect, useRef, useState, type CSSProperties } from "react";

type TimelineControlProps = {
  dates: string[];
  selectedDate: string | null;
  setSelectedDate: (date: string) => void;
};

const timestampFormatter = new Intl.DateTimeFormat("en-US", {
  day: "numeric",
  month: "numeric",
  timeZone: "UTC",
  year: "2-digit",
});

/** Render enabled-capture dates as one compact native range timeline. */
export function TimelineControl({
  dates,
  selectedDate,
  setSelectedDate,
}: TimelineControlProps) {
  const sliderRef = useRef<HTMLDivElement | null>(null);
  const [sliderWidth, setSliderWidth] = useState(0);
  useEffect(() => {
    const slider = sliderRef.current;
    if (!slider) return;
    const observer = new ResizeObserver(([entry]) => setSliderWidth(entry.contentRect.width));
    observer.observe(slider);
    return () => observer.disconnect();
  }, []);
  const labelCount = Math.min(dates.length, Math.max(2, Math.floor(sliderWidth / 80)));
  const labelledIndices = new Set(
    Array.from({ length: labelCount }, (_, index) =>
      labelCount > 1 ? Math.round((index * (dates.length - 1)) / (labelCount - 1)) : 0,
    ),
  );
  const selectedIndex = selectedDate ? dates.indexOf(selectedDate) : dates.length - 1;
  const marks = dates.map((date, index) => ({
    label: timestampFormatter.format(new Date(`${date}T00:00:00Z`)),
    position: dates.length > 1 ? (index / (dates.length - 1)) * 100 : 0,
    value: index,
  }));
  const value = Math.max(0, selectedIndex);
  const progress = dates.length > 1 ? (value / (dates.length - 1)) * 100 : 0;
  const sliderStyle = {
    "--timeline-progress": `${progress}%`,
  } as CSSProperties;

  return (
    <section aria-label="Imagery timeline" className="timeline-control">
      <div className="timeline-heading">
        <span>Capture timeline</span>
        <output aria-live="polite">
          {selectedDate
            ? timestampFormatter.format(new Date(`${selectedDate}T00:00:00Z`))
            : "All capture dates"}
        </output>
      </div>
      <div className="timeline-slider" ref={sliderRef} style={sliderStyle}>
        <input
          aria-label="Select imagery date"
          aria-valuetext={dates[value] || ""}
          className="timeline-slider-input"
          disabled={dates.length <= 1}
          max={Math.max(0, dates.length - 1)}
          min={0}
          onChange={(event) => {
            const date = dates[Number(event.currentTarget.value)];
            if (date) setSelectedDate(date);
          }}
          step={1}
          type="range"
          value={value}
        />
        <div aria-hidden="true" className="timeline-slider-marks">
          {marks.map((mark) => (
            <span
              className="timeline-slider-mark"
              key={mark.value}
              style={{ left: `${mark.position}%` }}
            >
              <span className="timeline-slider-mark-dot" />
              {labelledIndices.has(mark.value) ? (
                <span className="timeline-slider-mark-label">{mark.label}</span>
              ) : null}
            </span>
          ))}
        </div>
      </div>
    </section>
  );
}
