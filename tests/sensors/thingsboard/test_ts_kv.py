"""Verify the ThingsBoard ``ts_kv`` value decode, column order, and key lookups."""

from __future__ import annotations

from pathlib import Path
import re
from typing import Any

import pytest

from sensors.thingsboard import ts_kv

ROOT = Path(__file__).resolve().parents[3]


class _Cursor:
    """Answer key-dictionary lookups from a fixed dictionary and record each call."""

    def __init__(self, dictionary: dict[str, int], calls: list[tuple[str, Any]]) -> None:
        self.dictionary = dictionary
        self.calls = calls
        self.rows: list[tuple[int, str]] = []

    def __enter__(self) -> _Cursor:
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def execute(self, query: str, parameters: tuple[list[str]]) -> None:
        """Select the named keys, and every ``data_*`` key when the query asks for them."""

        self.calls.append((query, parameters))
        payload = "LIKE 'data_%%'" in query
        self.rows = [
            (key_id, key)
            for key, key_id in self.dictionary.items()
            if key in parameters[0] or (payload and key.startswith("data_"))
        ]

    def fetchall(self) -> list[tuple[int, str]]:
        """Return the rows the last query selected."""

        return self.rows


class _Connection:
    """Open a fresh cursor over one fixed key dictionary for each lookup."""

    def __init__(self, dictionary: dict[str, int]) -> None:
        self.dictionary = dictionary
        self.calls: list[tuple[str, Any]] = []

    def cursor(self) -> _Cursor:
        """Return a new cursor that records its calls on this connection."""

        return _Cursor(self.dictionary, self.calls)


@pytest.mark.parametrize(
    ("alias", "expected"),
    [
        (None, "dbl_v, long_v, str_v, bool_v"),
        ("t", "t.dbl_v, t.long_v, t.str_v, t.bool_v"),
        ("value", "value.dbl_v, value.long_v, value.str_v, value.bool_v"),
    ],
)
def test_value_columns_select_in_decode_order(alias: str | None, expected: str) -> None:
    """Render the SELECT list that ``source_value_from_columns`` decodes."""

    assert ts_kv.value_columns(alias) == expected


@pytest.mark.parametrize(
    ("columns", "expected"),
    [
        ((2.5, None, None, None), ts_kv.SourceValue(2.5, "float")),
        ((None, 7, None, None), ts_kv.SourceValue(7, "integer")),
        ((None, None, "x", None), ts_kv.SourceValue("x", "string")),
        ((None, None, None, False), ts_kv.SourceValue(False, "boolean")),
        ((None, None, None, None), None),
        ((1.0, 1, None, None), None),
    ],
)
def test_source_value_needs_exactly_one_populated_column(
    columns: tuple[object, ...], expected: ts_kv.SourceValue | None
) -> None:
    """Name the storage kind by column position and refuse empty or ambiguous rows."""

    assert ts_kv.source_value_from_columns(columns) == expected


def test_integer_value_accepts_only_exact_integers() -> None:
    """Convert a float frame counter that holds an integer and refuse a fraction."""

    assert ts_kv.integer_value(ts_kv.SourceValue(42.0, "float")) == 42
    with pytest.raises(ValueError, match="expected integer telemetry, found 1.5"):
        ts_kv.integer_value(ts_kv.SourceValue(1.5, "float"))


def test_key_ids_reads_each_distinct_name_once_and_omits_unknown_names() -> None:
    """Send one sorted, distinct name list and return only the known keys."""

    connection = _Connection({"f_cnt": 3, "data_temp": 9})

    assert ts_kv.key_ids(connection, ["data_temp", "f_cnt", "data_temp", "nope"]) == {
        "data_temp": 9,
        "f_cnt": 3,
    }
    assert [parameters for _query, parameters in connection.calls] == [
        (["data_temp", "f_cnt", "nope"],)
    ]


def test_key_id_and_frame_counter_key_id_require_the_key() -> None:
    """Return the key ID, or name the missing key."""

    assert ts_kv.frame_counter_key_id(_Connection({"f_cnt": 42})) == 42
    assert ts_kv.key_id(_Connection({"data_temp": 9}), "data_temp") == 9
    with pytest.raises(ValueError, match="^ThingsBoard has no f_cnt telemetry key$"):
        ts_kv.frame_counter_key_id(_Connection({}))


def test_payload_and_packet_key_ids_read_data_keys_in_one_query() -> None:
    """Return every ``data_*`` key, and add only ``f_cnt`` and ``f_port`` for a packet."""

    connection = _Connection({"f_cnt": 3, "f_port": 4, "data_temp": 9, "rssi": 5})

    assert ts_kv.payload_key_ids(connection) == {"data_temp": 9}
    assert sorted(ts_kv.packet_key_ids(connection)) == [3, 4, 9]
    assert [parameters for _query, parameters in connection.calls] == [
        ([],),
        (["f_cnt", "f_port"],),
    ]


def _sensor_sources_matching(pattern: re.Pattern[str]) -> list[str]:
    """Return each sensor module other than ``ts_kv`` whose source matches the pattern."""

    owner = Path(ts_kv.__file__).resolve()
    return [
        str(path.relative_to(ROOT))
        for path in sorted((ROOT / "sensors").rglob("*.py"))
        if path.resolve() != owner and pattern.search(path.read_text(encoding="utf-8"))
    ]


def test_only_ts_kv_spells_out_the_value_column_list() -> None:
    """Keep every typed-value query on ``value_columns`` so the decode order has one owner."""

    spelled = re.compile(r"dbl_v,\s*(\w+\.)?long_v,\s*(\w+\.)?str_v,\s*(\w+\.)?bool_v")
    assert _sensor_sources_matching(spelled) == []


def test_only_ts_kv_looks_up_telemetry_key_ids() -> None:
    """Keep every query that selects from ``key_dictionary`` in ``ts_kv``. Joins stay put."""

    lookup = re.compile(r"\bFROM\s+key_dictionary\b", re.IGNORECASE)
    assert _sensor_sources_matching(lookup) == []
