"""Prepare spreadsheet inputs and native chart requests from analysis tables."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import pandas as pd

from sensors.reporting.data import TZ, read_time
from sensors.reporting.tables import completeness_table


def column_name(index: int) -> str:
    """Return an Excel column name for a zero-based column index."""
    label = ""
    while index >= 0:
        index, remainder = divmod(index, 26)
        label = chr(65 + remainder) + label
        index -= 1
    return label


def excel_day(value: pd.Timestamp) -> int:
    """Encode a local calendar date without converting its timezone."""
    return (pd.Timestamp(value.date()) - pd.Timestamp("1899-12-30")).days


def clean_matrix(frame: pd.DataFrame) -> list[list]:
    """Convert missing numeric values to JSON null without inventing zeros."""
    return frame.astype(object).where(frame.notna(), None).values.tolist()


def prepare(analysis: Path, pre_date: str | None = None, post_date: str | None = None) -> dict:
    """Create formula-based daily summaries from the imported hourly source."""
    hourly = read_time(analysis / "hourly.csv.gz")
    daily = read_time(analysis / "daily.csv")
    info = json.loads((analysis / "analysis.json").read_text())
    inventory = pd.read_csv(analysis / "inventory.csv", index_col=0)
    events = pd.read_csv(analysis / "rain_events.csv")
    substantial = events[events.substantial]
    if pre_date is None or post_date is None:
        if substantial.empty:
            raise ValueError(
                "Select --pre-date and --post-date when there is no substantial rain."
            )
        event_day = (
            pd.Timestamp(str(substantial.sort_values("recorded_mm").iloc[-1]["start"]))
            .tz_convert(TZ)
            .normalize()
        )
        pre_date = pre_date or str((event_day - pd.DateOffset(days=1)).date())
        last_full_day = pd.Timestamp(info["config"]["stop"]).tz_convert(
            TZ
        ).normalize() - pd.DateOffset(days=1)
        post_date = post_date or str(
            min(event_day + pd.DateOffset(days=7), last_full_day).date()
        )
    dates = [str(t.date()) for t in daily.index]
    if pre_date not in dates or post_date not in dates or pre_date >= post_date:
        raise ValueError("Comparison dates must be ordered days inside the selected period.")
    hourly_values = [
        [str(t.tz_convert("UTC")), excel_day(t), *row]
        for t, row in zip(hourly.index, clean_matrix(hourly))
    ]
    source = dict(
        values=[["UTC hour", "Local date", *hourly.columns], *hourly_values],
        numberFormats={f"B2:B{len(hourly) + 1}": "mmm d, yyyy"},
        widths={"A:A": 29, "B:B": 16},
    )
    formulas = {}
    daily_values = [["Local date", *hourly.columns]]
    for row, t in enumerate(daily.index, start=2):
        daily_values.append([excel_day(t)] + [None] * len(hourly.columns))
        positions = [i for i, h in enumerate(hourly.index) if h.date() == t.date()]
        if not positions:
            continue
        first, last = positions[0] + 2, positions[-1] + 2
        for col, series in enumerate(map(str, hourly.columns)):
            source_col = column_name(col + 2)
            span = f"'Hourly_source'!{source_col}{first}:{source_col}{last}"
            is_rain = series.endswith("::precipitation_mm")
            minimum = 1 if is_rain else info["minimum_daily_hours"]
            function = "SUM" if is_rain else "MEDIAN"
            formulas[f"{column_name(col + 1)}{row}"] = (
                f'=IF(COUNT({span})>={minimum},{function}({span}),"")'
            )
    daily_spec = dict(
        values=daily_values,
        formulas=formulas,
        numberFormats={
            f"A2:A{len(daily) + 1}": "mmm d, yyyy",
            f"B2:{column_name(len(hourly.columns))}{len(daily) + 1}": "0.00",
        },
        widths={"A:A": 16},
    )
    overview: list[list[Any]] = [
        ["Iron Horse vineyard sensor comparison"],
        [f"{info['config']['start']} through {info['config']['stop']}"],
        ["Final calendar day is partial. Rain totals contain missing intervals."],
        [f"Soil water content (%): {pre_date} and {post_date}. Change is percentage points."],
        [
            "Dragino SE01-LS: soil_water. SE0X-LS: soil_water_1–4. "
            "Daily medians of hourly medians."
        ],
        ["Block", "Slope", "Dragino node / channel", pre_date, post_date, "Change (pp)"],
    ]
    overview_formulas = {}
    for series_key, m in (
        inventory[inventory.measurement.str.startswith("soil_water")]
        .sort_values(["block", "slope", "measurement"])
        .iterrows()
    ):
        series = str(series_key)
        row = len(overview) + 1
        overview.append(
            [
                m.block,
                m.slope,
                f"{m.device_name} / {m.measurement}",
                None,
                None,
                None,
            ]
        )
        daily_col = column_name(list(hourly.columns).index(series) + 1)
        for target, date in [("D", pre_date), ("E", post_date)]:
            source_row = dates.index(date) + 2
            ref = f"'Daily'!{daily_col}{source_row}"
            overview_formulas[f"{target}{row}"] = f'=IF(ISNUMBER({ref}),{ref},"")'
        overview_formulas[f"F{row}"] = (
            f'=IF(AND(ISNUMBER(D{row}),ISNUMBER(E{row})),E{row}-D{row},"")'
        )
    overview_spec = dict(
        values=overview,
        formulas=overview_formulas,
        headerRow=5,
        numberFormats={f"D7:F{len(overview)}": "0.00"},
        widths={"C:C": 31},
    )
    chart_groups = [
        ("ATMOS 41 rainfall", "COLUMN", "mm/day", ["atmos_precipitation_mm"]),
        ("SE01-LS soil water content", "LINE", "%", ["soil_water"]),
        ("TEROS-22 reported matric potential", "LINE", "kPa", ["matric_potential_kpa"]),
        ("EM500-CO2 air temperature", "LINE", "°C", ["temperature"]),
        ("EM500-CO2 relative humidity", "LINE", "%", ["humidity"]),
        ("EM500-CO2 carbon dioxide", "LINE", "ppm", ["co2"]),
    ]
    chart_values: list[list[Any]] = [["Local date"]] + [[excel_day(t)] for t in daily.index]
    chart_formulas = {}
    chart_plan = []
    for title, chart_type, unit, measurements in chart_groups:
        sources = inventory[inventory.measurement.isin(measurements)]
        columns = []
        for series_key, m in sources.iterrows():
            series = str(series_key)
            col = len(chart_values[0])
            columns.append(col)
            label = f"{m.block} {m.slope}" if m.block != "unassigned" else m.measurement
            if m.slope == "unassigned" and m.block != "unassigned":
                label = f"Block {m.block}"
            label += f" / {m.device_name}"
            chart_values[0].append(label)
            source_col = column_name(list(hourly.columns).index(series) + 1)
            for row in range(2, len(daily) + 2):
                chart_values[row - 1].append(None)
                ref = f"'Daily'!{source_col}{row}"
                chart_formulas[f"{column_name(col)}{row}"] = f'=IF(ISNUMBER({ref}),{ref},"")'
        if columns:
            chart_plan.append(
                dict(
                    title=title,
                    chart_type=chart_type,
                    unit=unit,
                    columns=columns,
                    row_count=len(daily) + 1,
                )
            )
    extra_measurements = ["purpleair_pm2_5_atm_a_ug_m3", "purpleair_pm2_5_atm_b_ug_m3"]
    extra_series = [
        str(s) for s in inventory[inventory.measurement.isin(extra_measurements)].index
    ]
    pipe_series = [
        str(s)
        for s in inventory[
            inventory.device_name.str.startswith("EM500-PP")
            & (inventory.measurement == "pressure")
        ].index
    ]
    extra_series += pipe_series
    hourly_chart_values = [
        [
            "Time (UTC)",
            *[
                ("PM2.5 ATM B" if "_b_" in s else "PM2.5 ATM A")
                if s not in pipe_series
                else "Pipe pressure (kPa)"
                for s in extra_series
            ],
        ]
    ]
    for t, row_values in zip(hourly.index, clean_matrix(hourly[extra_series])):
        serial = (
            t.tz_convert("UTC").tz_localize(None) - pd.Timestamp("1899-12-30")
        ).total_seconds() / 86400
        hourly_chart_values.append([serial, *row_values])
    pm_columns = [i + 1 for i, s in enumerate(extra_series) if s not in pipe_series]
    pipe_columns = [i + 1 for i, s in enumerate(extra_series) if s in pipe_series]
    for title, unit, columns in [
        ("PurpleAir PM2.5 hourly medians", "µg/m³", pm_columns),
        ("EM500-PP pipe pressure hourly medians", "kPa", pipe_columns),
    ]:
        if columns:
            chart_plan.append(
                dict(
                    title=title,
                    chart_type="LINE",
                    unit=unit,
                    columns=columns,
                    row_count=len(hourly) + 1,
                    source_sheet="Chart_hourly",
                    timezone="UTC",
                )
            )
    inventory_values = [
        ["Series", *inventory.columns],
        *clean_matrix(inventory.reset_index(drop=False).drop(columns=[])),
    ]
    notes = [
        ["Method", "Value"],
        ["Source", info["config"]["base_url"]],
        ["Inclusive start", info["config"]["start"]],
        ["Exclusive stop", info["config"]["stop"]],
        ["Raw source rows", info["rows"]],
        ["Excluded rows", info["excluded"]],
        ["Source manifest SHA-256", info["source_manifest_sha256"]],
        [
            "Imported data",
            "Hourly summaries of accepted observations. "
            "Original rows remain in the hashed snapshot.",
        ],
        ["Hourly statistic", "Median, except sum of available rainfall interval amounts."],
        [
            "Daily statistic",
            "Median of hourly medians. "
            f"At least {info['minimum_daily_hours']} observed hours. "
            "Rain sums need at least one observation.",
        ],
        ["Missing data", "Blank cells remain missing; zero is a measured zero."],
        [
            "Observation counts",
            "Counts do not establish schedules or RF loss. "
            "No reports differs from a measured zero.",
        ],
        [
            "Dates",
            "UTC hour keys preserve both repeated local hours on the 25-hour November 1 day.",
        ],
        [
            "Rain completeness",
            "Recorded amounts are incomplete. "
            "Available records do not determine the cause of a gap.",
        ],
        [
            "Matric quality",
            "Unknown-unit potentials and incomplete temperatures are excluded. "
            "Calibration remains unvalidated.",
        ],
        [
            "Placement",
            "Inventory is current deployment metadata. "
            "Probe depths and equal calibration are unconfirmed.",
        ],
        [
            "Rain instrument / field",
            "ATMOS 41 Gen2 via SDI-12-LS-US915-3: atmos_precipitation_mm. "
            "Sum of available interval amounts, in mm.",
        ],
        [
            "Soil-water instruments / fields",
            "Dragino SE01-LS: soil_water. SE0X-LS: soil_water_1–4. "
            "Reported soil water content (%); changes are percentage points.",
        ],
        [
            "Matric instrument / field",
            "TEROS-22 via SDI-12-LS nodes: matric_potential_kpa. "
            "Negative kPa; calibration unvalidated. Separate from soil-water percent.",
        ],
        [
            "Air comparison instruments / fields",
            "Milesight EM500-CO2-915M only: temperature (°C), humidity (% RH), co2 (ppm). "
            "Matching-hour downslope-minus-upslope differences.",
        ],
        [
            "Pressure instruments / fields",
            "EM500-PP-4842 pressure is pipe pressure in kPa. "
            "EM500-CO2 pressure is atmospheric pressure in hPa. Keep separate.",
        ],
        [
            "UV-A instrument / field",
            "Apogee SU-221 via SDI-12-LS-US915-6: uv_a_irradiance_w_m2 (W/m²).",
        ],
        [
            "Particulate fields",
            "PurpleAir PM2.5 ATM A/B: purpleair_pm2_5_atm_a_ug_m3 and "
            "purpleair_pm2_5_atm_b_ug_m3. Hourly medians in µg/m³; channels stay separate.",
        ],
    ]
    sheets = {
        "Overview": overview_spec,
        "Charts": dict(
            values=[
                ["Native Google Sheets charts"],
                ["Daily summaries and hourly PM/pipe data feed the native charts."],
            ]
        ),
        "Chart_data": dict(
            values=chart_values,
            formulas=chart_formulas,
            numberFormats={f"A2:A{len(daily) + 1}": "mmm d, yyyy"},
        ),
        "Chart_hourly": dict(
            values=hourly_chart_values, numberFormats={f"A2:A{len(hourly) + 1}": "mmm d hh:mm"}
        ),
        "Daily": daily_spec,
        "Hourly_source": source,
        "Inventory": dict(values=inventory_values, widths={"A:A": 65}),
        "Completeness": dict(values=completeness_table(inventory), widths={"A:A": 65}),
        "ReadMe": dict(values=notes, widths={"A:A": 29, "B:B": 105}),
    }
    result = dict(
        sheetOrder=list(sheets),
        sheets=sheets,
        chartPlan=chart_plan,
        pre_date=pre_date,
        post_date=post_date,
        source_manifest_sha256=info["source_manifest_sha256"],
    )
    (analysis / "workbook-input.json").write_text(json.dumps(result, allow_nan=False) + "\n")
    return result


def chart_requests(plan: dict, metadata: dict) -> list[dict]:
    """Bind planned charts only to sheet IDs observed from the imported workbook."""
    sheets = {s["properties"]["title"]: s for s in metadata["sheets"]}
    chart_sheet = sheets["Charts"]["properties"]["sheetId"]
    known = {c["chartId"] for s in sheets.values() for c in s.get("charts", [])}
    data_id = sheets["Chart_data"]["properties"]["sheetId"]
    hourly_id = sheets["Chart_hourly"]["properties"]["sheetId"]
    requests: list[dict] = [
        dict(
            repeatCell=dict(
                range=dict(
                    sheetId=data_id,
                    startRowIndex=1,
                    endRowIndex=len(plan["sheets"]["Chart_data"]["values"]),
                    startColumnIndex=0,
                    endColumnIndex=1,
                ),
                cell=dict(
                    userEnteredFormat=dict(numberFormat=dict(type="DATE", pattern="mmm d"))
                ),
                fields="userEnteredFormat.numberFormat",
            )
        )
    ]
    for name, sheet_id in [("Chart_data", data_id), ("Chart_hourly", hourly_id)]:
        requests.append(
            dict(
                updateCells=dict(
                    start=dict(sheetId=sheet_id, rowIndex=0, columnIndex=0),
                    rows=[
                        dict(
                            values=[
                                dict(userEnteredValue=dict(stringValue=str(v)))
                                for v in plan["sheets"][name]["values"][0]
                            ]
                        )
                    ],
                    fields="userEnteredValue",
                )
            )
        )
    requests.append(
        dict(
            updateCells=dict(
                start=dict(sheetId=chart_sheet, rowIndex=1, columnIndex=0),
                rows=[
                    dict(
                        values=[
                            dict(
                                userEnteredValue=dict(
                                    stringValue="Daily summaries and hourly PM/pipe data "
                                    "feed the native charts."
                                )
                            )
                        ]
                    )
                ],
                fields="userEnteredValue",
            )
        )
    )
    for index, chart in enumerate(plan["chartPlan"]):
        data_id = sheets[chart.get("source_sheet", "Chart_data")]["properties"]["sheetId"]

        def source(col):
            return {
                "sourceRange": {
                    "sources": [
                        dict(
                            sheetId=data_id,
                            startRowIndex=0,
                            endRowIndex=chart["row_count"],
                            startColumnIndex=col,
                            endColumnIndex=col + 1,
                        )
                    ]
                }
            }

        spec = dict(
            title=chart["title"],
            subtitle=f"Selected period. {chart.get('timezone', 'Pacific')} dates. "
            "Missing values remain gaps.",
            fontName="Arial",
            basicChart=dict(
                chartType=chart["chart_type"],
                legendPosition="BOTTOM_LEGEND",
                headerCount=1,
                interpolateNulls=False,
                axis=[
                    dict(position="BOTTOM_AXIS", title="Date"),
                    dict(position="LEFT_AXIS", title=chart["unit"]),
                ],
                domains=[dict(domain=source(0))],
                series=[
                    dict(series=source(col), targetAxis="LEFT_AXIS")
                    for col in chart["columns"]
                ],
            ),
        )
        chart_id = 920100 + index
        if chart_id in known:
            requests.append(dict(updateChartSpec=dict(chartId=chart_id, spec=spec)))
        else:
            requests.append(
                dict(
                    addChart=dict(
                        chart=dict(
                            chartId=chart_id,
                            spec=spec,
                            position=dict(
                                overlayPosition=dict(
                                    anchorCell=dict(
                                        sheetId=chart_sheet,
                                        rowIndex=3 + index * 23,
                                        columnIndex=0,
                                    ),
                                    widthPixels=1000,
                                    heightPixels=430,
                                )
                            ),
                        )
                    )
                )
            )
    return requests


def main() -> None:
    """Prepare local workbook input or bind chart requests after a native import."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--analysis", required=True, type=Path)
    parser.add_argument("--pre-date")
    parser.add_argument("--post-date")
    parser.add_argument("--spreadsheet-metadata", type=Path)
    parser.add_argument("--requests-output", type=Path)
    args = parser.parse_args()
    plan = prepare(args.analysis, args.pre_date, args.post_date)
    if args.spreadsheet_metadata:
        if not args.requests_output:
            parser.error("Use --requests-output with spreadsheet metadata.")
        metadata = json.loads(args.spreadsheet_metadata.read_text())
        args.requests_output.write_text(
            json.dumps(chart_requests(plan, metadata), indent=2) + "\n"
        )
    print(
        json.dumps(
            dict(
                pre_date=plan["pre_date"],
                post_date=plan["post_date"],
                sheets=plan["sheetOrder"],
            )
        )
    )


if __name__ == "__main__":
    main()
