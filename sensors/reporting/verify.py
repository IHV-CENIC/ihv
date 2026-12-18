"""Compare Google Sheets calculated cells with the independent CLI tables."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from common.io.json_helpers import emit_json_report, load_json_object
from sensors.reporting.data import read_time
from sensors.reporting.workbook_sheets import excel_day


def verify_daily(analysis: Path, native: dict, *, tolerance: float = 1e-9) -> dict:
    """Check every daily output cell, including blanks and calendar-date keys."""
    values = native.get("structuredContent", native)["values"]
    expected = read_time(analysis / "daily.csv")
    if values[0] != ["Local date", *expected.columns]:
        raise ValueError("Native daily headers differ from the CLI series.")
    if len(values) != len(expected) + 1:
        raise ValueError("Native daily row count differs from the selected calendar days.")
    checked = missing = 0
    failures = []
    for row_index, (date, row) in enumerate(expected.iterrows(), start=1):
        native_row = values[row_index]
        if native_row[0] != excel_day(pd.Timestamp(str(date))):
            failures.append(dict(row=row_index + 1, reason="calendar date"))
        for col, (series, number) in enumerate(row.items(), start=1):
            actual = native_row[col] if col < len(native_row) else None
            if pd.isna(number):
                missing += 1
                if actual not in [None, ""]:
                    failures.append(
                        dict(
                            row=row_index + 1, series=series, expected="missing", actual=actual
                        )
                    )
            elif not isinstance(actual, (int, float)) or not np.isclose(
                number, actual, rtol=0, atol=tolerance
            ):
                failures.append(
                    dict(row=row_index + 1, series=series, expected=number, actual=actual)
                )
            checked += 1
    result = dict(
        checked=checked,
        missing=missing,
        tolerance=tolerance,
        failures=failures,
        passed=not failures,
    )
    return result


def main() -> None:
    """Validate a bounded, unformatted native Daily range readback."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--analysis", type=Path, required=True)
    parser.add_argument("--native-daily", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = verify_daily(args.analysis, load_json_object(args.native_daily))
    emit_json_report(result, output_path=args.output, create_parents=False, sort_keys=False)
    if not result["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
