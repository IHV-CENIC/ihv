"""Prepare spreadsheet inputs and native chart requests from analysis tables."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from sensors.reporting.data import TZ, read_time
from sensors.reporting.tables import completeness_table
from sensors.reporting.workbook_sheets import (
    daily_chart_sheet,
    daily_sheet,
    hourly_chart_sheet,
    hourly_source_sheet,
    inventory_sheet,
    overview_sheet,
    readme_sheet,
)
from common.io.json_helpers import load_json_object, write_json


def comparison_dates(
    stop: str,
    events: pd.DataFrame,
    dates: list[str],
    pre_date: str | None,
    post_date: str | None,
) -> tuple[str, str]:
    """Return the two soil-water comparison days, choosing missing ones from rain.

    Without a selected day, the comparison runs from the day before the largest substantial
    rain event to seven days after it, or to the last full day if that is earlier.

    Args:
        stop: Exclusive end of the selected period, as an ISO timestamp.
        events: Rain events with ``substantial``, ``recorded_mm``, and ``start`` columns.
        dates: Local dates of the daily table.
        pre_date: Selected first day, if any.
        post_date: Selected second day, if any.

    Returns:
        The first and second comparison days.

    Raises:
        ValueError: If a day must be chosen but no rain is substantial, or the days are not
            ordered days inside the period.
    """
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
        last_full_day = pd.Timestamp(stop).tz_convert(TZ).normalize() - pd.DateOffset(days=1)
        post_date = post_date or str(
            min(event_day + pd.DateOffset(days=7), last_full_day).date()
        )
    if pre_date not in dates or post_date not in dates or pre_date >= post_date:
        raise ValueError("Comparison dates must be ordered days inside the selected period.")
    return pre_date, post_date


def prepare(analysis: Path, pre_date: str | None = None, post_date: str | None = None) -> dict:
    """Create formula-based daily summaries from the imported hourly source.

    Args:
        analysis: Analysis folder with the hourly, daily, inventory, and rain-event tables.
        pre_date: First soil-water comparison day, or None to choose it from rain.
        post_date: Second soil-water comparison day, or None to choose it from rain.

    Returns:
        The sheet order, the sheets, the native chart plan, the comparison days, and the
        source manifest digest. The same content goes to ``workbook-input.json``.
    """
    hourly = read_time(analysis / "hourly.csv.gz")
    daily = read_time(analysis / "daily.csv")
    info = load_json_object(analysis / "analysis.json")
    inventory = pd.read_csv(analysis / "inventory.csv", index_col=0)
    events = pd.read_csv(analysis / "rain_events.csv")
    dates = [str(t.date()) for t in daily.index]
    pre_date, post_date = comparison_dates(
        info["config"]["stop"], events, dates, pre_date, post_date
    )
    chart_data, daily_charts = daily_chart_sheet(inventory, hourly, daily)
    chart_hourly, hourly_charts = hourly_chart_sheet(inventory, hourly)
    sheets = {
        "Overview": overview_sheet(info, inventory, hourly, dates, pre_date, post_date),
        "Charts": dict(
            values=[
                ["Native Google Sheets charts"],
                ["Daily summaries and hourly PM/pipe data feed the native charts."],
            ]
        ),
        "Chart_data": chart_data,
        "Chart_hourly": chart_hourly,
        "Daily": daily_sheet(hourly, daily, info["minimum_daily_hours"]),
        "Hourly_source": hourly_source_sheet(hourly),
        "Inventory": inventory_sheet(inventory),
        "Completeness": dict(values=completeness_table(inventory), widths={"A:A": 65}),
        "ReadMe": readme_sheet(info),
    }
    result = dict(
        sheetOrder=list(sheets),
        sheets=sheets,
        chartPlan=daily_charts + hourly_charts,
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
        metadata = load_json_object(args.spreadsheet_metadata)
        write_json(args.requests_output, chart_requests(plan, metadata))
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
