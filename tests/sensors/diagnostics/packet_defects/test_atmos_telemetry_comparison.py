"""Protect the stored-value contract shared by Atmos replay and verification."""

import pytest

from sensors.diagnostics.packet_defects.telemetry_comparison import (
    mismatched_telemetry_keys,
)


@pytest.mark.parametrize(
    ("actual", "expected", "matches"),
    [
        ("1.0000000005", 1, True),
        ("1.00001", 1, False),
        ("5e-10", 0, True),
        ("2e-9", 0, False),
        (" 1 ", 1, True),
        ("bad", 1, False),
        ({}, 1, False),
        (None, 0, False),
        ("NaN", float("nan"), False),
        ("inf", float("inf"), True),
        ("-inf", float("inf"), False),
        (True, 1, True),
        (1, True, False),
        ("True", True, True),
        ("true", True, False),
        ("abc", "abc", True),
        ("ABC", "abc", False),
        ("01", "1", False),
        (None, "None", True),
        (None, None, True),
    ],
)
def test_stored_value_matching(actual: object, expected: object, matches: bool) -> None:
    """Retain numeric coercion, fixed tolerances, and exact nonnumeric strings."""

    result = mismatched_telemetry_keys(
        {"reading": [{"ts": 42, "value": actual}]}, {"reading": expected}, 42
    )
    assert result == ([] if matches else ["reading"])


def test_missing_values_keep_order_and_require_exact_timestamp() -> None:
    """Accept any matching row, ignore extra keys, and report absent keys in order."""

    assert mismatched_telemetry_keys(
        {
            "wrong-time": [{"ts": 41, "value": "1"}, {"ts": "42", "value": "1"}],
            "eventually-matches": [
                {"ts": 42, "value": "bad"},
                {"ts": 42, "value": "2.0000000005"},
            ],
            "no-value": [{"ts": 42}],
            "no-time": [{"value": 4}],
            "unrelated": [{"ts": 42, "value": 7}],
        },
        {"wrong-time": 1, "absent": 2, "eventually-matches": 2, "no-value": 3, "no-time": 4},
        42,
    ) == ["wrong-time", "absent", "no-value", "no-time"]


def test_empty_expectations_have_no_mismatches() -> None:
    """No expected telemetry requires no stored rows."""

    assert mismatched_telemetry_keys({}, {}, 42) == []
