"""Compare the restored and live outputs of counts.sql for the TimescaleDB restore drill."""

import sys
from collections import defaultdict
from pathlib import Path


def rows(path: Path) -> dict[str, list[list[str]]]:
    """Return the data rows of each query, keyed by the first column."""
    found: dict[str, list[list[str]]] = defaultdict(list)
    for line in path.read_text().splitlines():
        cells = line.split("|")
        if len(cells) > 1 and cells[0] in {
            "device_telemetry",
            "bridge_points",
            "bridge_targets",
            "bridge_state",
            "bridge_repairs",
            "bridge_target_repairs",
        }:
            found[cells[0]].append(cells[1:])
    return found


restored, live = rows(Path(sys.argv[1])), rows(Path(sys.argv[2]))
print("device_telemetry restored", restored["device_telemetry"])
print("device_telemetry live", live["device_telemetry"])
totals: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0, 0, 0])
hours: dict[tuple[str, str, str], list[int]] = defaultdict(lambda: [0, 0])
for side, data in ((0, restored), (1, live)):
    for organization, bucket, hour, before, every, _newest in data["bridge_points"]:
        totals[organization, bucket][side] += int(before)
        totals[organization, bucket][side + 2] += int(every)
        if hour:
            hours[organization, bucket, hour][side] += int(before)
for key, (r_before, l_before, r_all, l_all) in sorted(totals.items()):
    print(
        "bridge_points",
        key,
        "before cutoff restored",
        r_before,
        "live",
        l_before,
        "difference",
        l_before - r_before,
        "| all rows restored",
        r_all,
        "live",
        l_all,
    )
for hour_key, (r_count, l_count) in sorted(hours.items()):
    if r_count != l_count:
        print("  hour differs", hour_key, "restored", r_count, "live", l_count)
for name in ("bridge_targets", "bridge_state", "bridge_repairs", "bridge_target_repairs"):
    print(name, "restored", restored[name], "live", live[name])
if len(sys.argv) > 4:
    # Per-day outputs of days.sql: restored, then live. Each side is a comma-separated list of
    # files, and a day that two files hold keeps one value.
    days: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])
    errors = [0, 0]
    for side, argument in ((0, sys.argv[3]), (1, sys.argv[4])):
        text = "\n".join(Path(name).read_text() for name in argument.split(","))
        for line in text.splitlines():
            cells = line.split("|")
            if len(cells) == 4 and cells[0] == "day":
                days[cells[1], cells[2]][side] = int(cells[3])
            elif "ERROR" in line:
                errors[side] += 1
    sums: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for (bucket, day), (r_count, l_count) in sorted(days.items()):
        sums[bucket][0] += r_count
        sums[bucket][1] += l_count
        if r_count != l_count:
            print("  day differs", bucket, day, "restored", r_count, "live", l_count)
    print("days", len(days), "errors restored", errors[0], "live", errors[1])
    for bucket, (r_sum, l_sum) in sorted(sums.items()):
        print(
            "day sums", bucket, "restored", r_sum, "live", l_sum, "difference", l_sum - r_sum
        )
