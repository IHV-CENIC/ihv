import { Slider } from "@mui/base/Slider";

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

/** Render the enabled-capture dates as one compact, fixed MUI Slider timeline. */
export function TimelineControl({
  dates,
  selectedDate,
  setSelectedDate,
}: TimelineControlProps) {
  const selectedIndex = selectedDate ? dates.indexOf(selectedDate) : dates.length - 1;
  const marks = dates.map((date, index) => ({
    label: timestampFormatter.format(new Date(`${date}T00:00:00Z`)),
    value: index,
  }));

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
      <Slider
        aria-label="Select imagery date"
        className="timeline-slider"
        getAriaValueText={(value) => dates[value] || ""}
        marks={marks}
        max={dates.length - 1}
        min={0}
        onChange={(_, value) => {
          const index = Array.isArray(value) ? value[0] : value;
          const date = index === undefined ? undefined : dates[index];
          if (date) setSelectedDate(date);
        }}
        step={null}
        value={Math.max(0, selectedIndex)}
      />
    </section>
  );
}
