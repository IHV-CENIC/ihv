"""Generate reusable report tables for selected comparison dates."""

import argparse
import json
from pathlib import Path

import pandas as pd

from sensors.reporting.data import TZ, read_time


def number(value: float, *, sign: bool = False) -> str:
    """Display missing values explicitly and suppress insignificant negative zero."""
    if pd.isna(value):
        return "n.a."
    if abs(value) < 0.005:
        value = 0
    return f"{value:+.2f}" if sign else f"{value:.2f}"


def completeness_table(inventory: pd.DataFrame) -> list[list[str]]:
    """Show accepted observation counts separately from hourly presence and values."""
    rows = [
        [
            "Location / source series",
            "Source rows",
            "Accepted rows",
            "Excluded rows",
            "Observed / selected clock hours",
            "Accepted / elapsed hour",
            "Median accepted / clock hour",
        ]
    ]
    for series, item in inventory.sort_index().iterrows():
        rows.append(
            [
                f"{item.block} {item.slope}\n{series}",
                str(int(item.n_source)),
                str(int(item.n_accepted)),
                str(int(item.n_source - item.n_accepted)),
                f"{int(item.observed_hours)} / {int(item.selected_hours)}",
                number(item.get("accepted_per_elapsed_hour", float("nan"))),
                number(item.get("median_accepted_per_clock_hour", float("nan"))),
            ]
        )
    return rows


def build_tables(analysis: Path, pre_date: str, post_date: str) -> dict:
    """Build date-specific tables without changing the reviewed report narrative."""
    daily = read_time(analysis / "daily.csv")
    inventory = pd.read_csv(analysis / "inventory.csv", index_col=0)
    days = [str(t.date()) for t in daily.index]
    if pre_date not in days or post_date not in days or pre_date >= post_date:
        raise ValueError("Choose ordered comparison dates inside the analysis period.")
    before = daily.iloc[days.index(pre_date)]
    after = daily.iloc[days.index(post_date)]
    soil = [
        [
            "Block / slope",
            "Dragino node / channel",
            f"{pre_date}\nsoil water (%)",
            f"{post_date}\nsoil water (%)",
            "Change (pp)",
        ]
    ]
    single = [
        [
            "Location / SE01-LS node",
            f"{pre_date}\nsoil water (%)",
            f"{post_date}\nsoil water (%)",
            "Change (pp)",
        ]
    ]
    for series_key, meta in (
        inventory[inventory.measurement.str.startswith("soil_water")]
        .sort_values(["block", "slope", "measurement"])
        .iterrows()
    ):
        series = str(series_key)
        pre, post = before[series], after[series]
        row = [
            f"{meta.block} {meta.slope}",
            f"{meta.device_name}\n{meta.measurement}",
            number(pre),
            number(post),
            number(post - pre, sign=True),
        ]
        soil.append(row)
        if meta.measurement == "soil_water":
            single.append([f"{row[0]}\n{meta.device_name}", *row[2:]])
    rain = [["ATMOS 41 interval (Pacific)", "Rain sum (mm)", "Positive interval reports"]]
    event_path = analysis / "rain_events.csv"
    if event_path.exists() and event_path.stat().st_size > 1:
        events = pd.read_csv(event_path).sort_values("recorded_mm", ascending=False).head(3)
        for _, event in events.sort_values("start").iterrows():
            start = pd.Timestamp(event.start).tz_convert(TZ).strftime("%b %d %H:%M")
            end = pd.Timestamp(event.end).tz_convert(TZ).strftime("%b %d %H:%M")
            rain.append(
                [f"{start} to {end}", f"{event.recorded_mm:.3f}", str(event.wet_records)]
            )
    slopes = [
        ["Block / EM500-CO2 units", "Air temp Δ°C", "RH Δpp", "CO₂ Δppm", "Paired hours"]
    ]
    try:
        pairs = pd.read_csv(analysis / "slope_pairs.csv")
    except pd.errors.EmptyDataError:
        pairs = pd.DataFrame()
    if not pairs.empty:
        for block, group in pairs.groupby("block"):
            g = group.set_index("measurement")
            if not {"temperature", "humidity", "co2"} <= set(g.index):
                continue
            units = inventory[
                (inventory.block == block) & (inventory.measurement == "temperature")
            ]
            identities = [
                f"{slope}: {', '.join(units.loc[units.slope == slope, 'device_name'])}"
                for slope in ["upslope", "downslope"]
            ]
            slopes.append(
                [
                    "\n".join([str(block), *identities]),
                    *[
                        number(g["downslope_minus_upslope"][m], sign=True)
                        for m in ["temperature", "humidity", "co2"]
                    ],
                    str(int(g["paired_hours"]["temperature"])),
                ]
            )
    return {
        name: dict(kind="table", rows=rows)
        for name, rows in [
            ("rain", rain),
            ("soil_single", single),
            ("soil_all", soil),
            ("slopes", slopes),
            ("completeness", completeness_table(inventory)),
        ]
    }


def main() -> None:
    """Write named tables that the report assembler can bind to table_ref blocks."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--analysis", required=True, type=Path)
    parser.add_argument("--pre-date", required=True)
    parser.add_argument("--post-date", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    args.output.write_text(
        json.dumps(
            build_tables(args.analysis, args.pre_date, args.post_date),
            indent=2,
            ensure_ascii=False,
        )
        + "\n"
    )


if __name__ == "__main__":
    main()
