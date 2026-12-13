"""Preserve numeric conversion contracts captured from the pre-reorganization Git baseline."""

from decimal import Decimal
import importlib
import itertools
import json
from pathlib import Path


class Numeric:
    """Exercise explicit numeric conversion protocols."""

    def __float__(self):
        """Supply a nonintegral float."""
        return 2.5

    def __int__(self):
        """Supply an integral conversion."""
        return 2


values = [
    None,
    True,
    False,
    0,
    1,
    -1,
    90,
    181,
    1.25,
    float("inf"),
    float("nan"),
    "",
    "2",
    "2.5",
    b"3",
    [],
    {},
    Decimal("2.5"),
    Numeric(),
]


def outcome(fn, args, kwargs):
    """Retain returned values and exact conversion failures."""
    try:
        return ("value", repr(fn(*args, **kwargs)))
    except Exception as exc:
        return ("exception", type(exc).__name__, str(exc))


cases = [
    (
        "ingestion.spatial.spatial_points",
        "valid_lon_lat_point",
        [(pair, {}) for pair in itertools.product(values, repeat=2)],
    ),
    (
        "ingestion.review.review_action_s3_destinations",
        "operation_size",
        [(({"size": v},), {}) for v in values],
    ),
    (
        "ingestion.review.review_action_s3_destinations",
        "destination_matches_source",
        [
            (({"ContentLength": a}, {"ContentLength": b}), {"expected_etag": ""})
            for a, b in itertools.product(values, repeat=2)
        ],
    ),
    (
        "sensors.thingsboard.apogee_uv.records",
        "_existing_values",
        [(([{"ts": 1, "value": v}],), {}) for v in values],
    ),
    (
        "sensors.chirpstack.milesight.em500_rf_window_analysis",
        "_numeric_values",
        [
            (([{"value": v}],), {"integer": flag})
            for v, flag in itertools.product(values, [True, False])
        ],
    ),
]


def test_historical_numeric_conversion_matrix() -> None:
    """Compare all historical cases with frozen baseline outcomes, including failures."""
    fixture = Path(__file__).parents[1] / "fixtures/numeric-conversion-outcomes.json"
    expected = json.loads(fixture.read_text())["outcomes"]
    actual = []
    for module, name, examples in cases:
        function = getattr(importlib.import_module(module), name)
        actual.extend(list(outcome(function, args, kwargs)) for args, kwargs in examples)
    assert actual == expected
