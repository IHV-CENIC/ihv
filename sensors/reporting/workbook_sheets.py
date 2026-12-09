"""Build the workbook's sheet specifications from the analysis tables.

Each builder returns one sheet as values, formulas, number formats, and column widths. Daily
values are formulas over ``Hourly_source``. The overview and the daily chart data are
formulas over ``Daily``. So the workbook recalculates from the imported hourly rows.
"""

from __future__ import annotations

from typing import Any

import pandas as pd

_DAILY_CHART_GROUPS = (
    ("ATMOS 41 rainfall", "COLUMN", "mm/day", ["atmos_precipitation_mm"]),
    ("SE01-LS soil water content", "LINE", "%", ["soil_water"]),
    ("TEROS-22 reported matric potential", "LINE", "kPa", ["matric_potential_kpa"]),
    ("EM500-CO2 air temperature", "LINE", "°C", ["temperature"]),
    ("EM500-CO2 relative humidity", "LINE", "%", ["humidity"]),
    ("EM500-CO2 carbon dioxide", "LINE", "ppm", ["co2"]),
)
_PM_MEASUREMENTS = ["purpleair_pm2_5_atm_a_ug_m3", "purpleair_pm2_5_atm_b_ug_m3"]
_EXCEL_EPOCH = pd.Timestamp("1899-12-30")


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
    return (pd.Timestamp(value.date()) - _EXCEL_EPOCH).days


def clean_matrix(frame: pd.DataFrame) -> list[list]:
    """Convert missing numeric values to JSON null without inventing zeros."""
    return frame.astype(object).where(frame.notna(), None).values.tolist()


def _daily_column(hourly: pd.DataFrame, series: str) -> str:
    """Return the ``Daily`` column that holds one series."""
    return column_name(list(hourly.columns).index(series) + 1)


def _number_or_blank(ref: str) -> str:
    """Return a formula that copies a numeric cell and leaves any other cell blank."""
    return f'=IF(ISNUMBER({ref}),{ref},"")'


def hourly_source_sheet(hourly: pd.DataFrame) -> dict[str, Any]:
    """Return the imported hourly rows keyed by UTC hour and local date."""
    hourly_values = [
        [str(t.tz_convert("UTC")), excel_day(t), *row]
        for t, row in zip(hourly.index, clean_matrix(hourly))
    ]
    return dict(
        values=[["UTC hour", "Local date", *hourly.columns], *hourly_values],
        numberFormats={f"B2:B{len(hourly) + 1}": "mmm d, yyyy"},
        widths={"A:A": 29, "B:B": 16},
    )


def daily_sheet(
    hourly: pd.DataFrame, daily: pd.DataFrame, minimum_daily_hours: int
) -> dict[str, Any]:
    """Return daily formulas: a rain sum, or a median when enough hours were observed.

    Args:
        hourly: Hourly table in ``Hourly_source`` row order.
        daily: Daily table whose index gives the local dates.
        minimum_daily_hours: Observed hours that a non-rain median needs.

    Returns:
        The ``Daily`` sheet. A day without hourly rows keeps blank cells.
    """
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
            minimum = 1 if is_rain else minimum_daily_hours
            function = "SUM" if is_rain else "MEDIAN"
            formulas[f"{column_name(col + 1)}{row}"] = (
                f'=IF(COUNT({span})>={minimum},{function}({span}),"")'
            )
    return dict(
        values=daily_values,
        formulas=formulas,
        numberFormats={
            f"A2:A{len(daily) + 1}": "mmm d, yyyy",
            f"B2:{column_name(len(hourly.columns))}{len(daily) + 1}": "0.00",
        },
        widths={"A:A": 16},
    )


def overview_sheet(
    info: dict[str, Any],
    inventory: pd.DataFrame,
    hourly: pd.DataFrame,
    dates: list[str],
    pre_date: str,
    post_date: str,
) -> dict[str, Any]:
    """Return the soil-water comparison between two days, one row per series.

    Args:
        info: Analysis summary with the selected period.
        inventory: Series inventory with block, slope, device, and measurement.
        hourly: Hourly table whose column order sets the ``Daily`` columns.
        dates: Local dates in ``Daily`` row order.
        pre_date: First comparison day.
        post_date: Second comparison day.

    Returns:
        The ``Overview`` sheet with formulas over ``Daily`` and the change in points.
    """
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
        daily_col = _daily_column(hourly, str(series_key))
        for target, date in [("D", pre_date), ("E", post_date)]:
            source_row = dates.index(date) + 2
            ref = f"'Daily'!{daily_col}{source_row}"
            overview_formulas[f"{target}{row}"] = _number_or_blank(ref)
        overview_formulas[f"F{row}"] = (
            f'=IF(AND(ISNUMBER(D{row}),ISNUMBER(E{row})),E{row}-D{row},"")'
        )
    return dict(
        values=overview,
        formulas=overview_formulas,
        headerRow=5,
        numberFormats={f"D7:F{len(overview)}": "0.00"},
        widths={"C:C": 31},
    )


def daily_chart_sheet(
    inventory: pd.DataFrame, hourly: pd.DataFrame, daily: pd.DataFrame
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Return the ``Chart_data`` sheet and one chart plan for each measurement group.

    Args:
        inventory: Series inventory with block, slope, device, and measurement.
        hourly: Hourly table whose column order sets the ``Daily`` columns.
        daily: Daily table whose index gives the chart rows.

    Returns:
        The sheet, with one labelled formula column per series, and the plans of the groups
        that have at least one series.
    """
    chart_values: list[list[Any]] = [["Local date"]] + [[excel_day(t)] for t in daily.index]
    chart_formulas = {}
    chart_plan = []
    for title, chart_type, unit, measurements in _DAILY_CHART_GROUPS:
        sources = inventory[inventory.measurement.isin(measurements)]
        columns = []
        for series_key, m in sources.iterrows():
            col = len(chart_values[0])
            columns.append(col)
            label = f"{m.block} {m.slope}" if m.block != "unassigned" else m.measurement
            if m.slope == "unassigned" and m.block != "unassigned":
                label = f"Block {m.block}"
            label += f" / {m.device_name}"
            chart_values[0].append(label)
            source_col = _daily_column(hourly, str(series_key))
            for row in range(2, len(daily) + 2):
                chart_values[row - 1].append(None)
                ref = f"'Daily'!{source_col}{row}"
                chart_formulas[f"{column_name(col)}{row}"] = _number_or_blank(ref)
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
    sheet = dict(
        values=chart_values,
        formulas=chart_formulas,
        numberFormats={f"A2:A{len(daily) + 1}": "mmm d, yyyy"},
    )
    return sheet, chart_plan


def hourly_chart_sheet(
    inventory: pd.DataFrame, hourly: pd.DataFrame
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Return the ``Chart_hourly`` sheet and the PM2.5 and pipe-pressure chart plans.

    Args:
        inventory: Series inventory with device and measurement.
        hourly: Hourly table with the PurpleAir and EM500-PP series.

    Returns:
        The sheet, keyed by UTC serial time, and the plans that have at least one series.
    """
    extra_series = [
        str(s) for s in inventory[inventory.measurement.isin(_PM_MEASUREMENTS)].index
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
        serial = (t.tz_convert("UTC").tz_localize(None) - _EXCEL_EPOCH).total_seconds() / 86400
        hourly_chart_values.append([serial, *row_values])
    pm_columns = [i + 1 for i, s in enumerate(extra_series) if s not in pipe_series]
    pipe_columns = [i + 1 for i, s in enumerate(extra_series) if s in pipe_series]
    chart_plan = []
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
    sheet = dict(
        values=hourly_chart_values, numberFormats={f"A2:A{len(hourly) + 1}": "mmm d hh:mm"}
    )
    return sheet, chart_plan


def inventory_sheet(inventory: pd.DataFrame) -> dict[str, Any]:
    """Return the series inventory with its series keys as the first column."""
    values = [
        ["Series", *inventory.columns],
        *clean_matrix(inventory.reset_index(drop=False)),
    ]
    return dict(values=values, widths={"A:A": 65})


def readme_sheet(info: dict[str, Any]) -> dict[str, Any]:
    """Return the method notes: source, period, statistics, instruments, and limits."""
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
    return dict(values=notes, widths={"A:A": 29, "B:B": 105})


__all__ = [
    "clean_matrix",
    "column_name",
    "daily_chart_sheet",
    "daily_sheet",
    "excel_day",
    "hourly_chart_sheet",
    "hourly_source_sheet",
    "inventory_sheet",
    "overview_sheet",
    "readme_sheet",
]
