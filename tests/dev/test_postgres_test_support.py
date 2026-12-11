"""Verify the shared recording psycopg2 connection that repository tests use."""

from __future__ import annotations

import re
from typing import Any

import pytest

from tests.support.postgres_test_support import RecordingConnection, RecordingCursor


def test_statements_from_every_cursor_share_one_ordered_log() -> None:
    """Record each statement once, in run order, whichever cursor ran it."""

    connection = RecordingConnection()

    with connection, connection.cursor() as first:
        first.execute("select 1")
    with connection.cursor() as second:
        second.execute("select %s", (2,))

    assert connection.executed == [("select 1", None), ("select %s", (2,))]


def test_fetches_take_staged_results_in_order_from_separate_queues() -> None:
    """Answer ``fetchone`` and ``fetchall`` from their own queues, oldest result first."""

    connection = RecordingConnection(
        fetchone_results=[(1,), None], fetchall_results=[[(2,), (3,)], []]
    )
    cursor = connection.cursor()

    assert cursor.fetchall() == [(2,), (3,)]
    assert cursor.fetchone() == (1,)
    assert cursor.fetchone() is None
    assert cursor.fetchall() == []
    connection.assert_drained()


@pytest.mark.parametrize(
    ("fetchone_results", "fetchall_results", "leftover"),
    [
        ([(1,)], [], "fetchone=[(1,)], fetchall=[]"),
        ([], [[(2,)]], "fetchone=[], fetchall=[[(2,)]]"),
    ],
)
def test_assert_drained_fails_on_a_result_that_no_fetch_took(
    fetchone_results: list[Any], fetchall_results: list[list[Any]], leftover: str
) -> None:
    """Fail when either queue keeps a staged result, and show what is left in each."""

    connection = RecordingConnection(
        fetchone_results=fetchone_results, fetchall_results=fetchall_results
    )

    with pytest.raises(AssertionError, match=re.escape(leftover)):
        connection.assert_drained()


def test_empty_queues_answer_like_a_query_without_rows() -> None:
    """Return ``None`` and ``[]`` once nothing is staged, as psycopg2 does for no rows."""

    cursor = RecordingConnection(fetchone_results=[(1,)]).cursor()

    assert cursor.fetchone() == (1,)
    assert cursor.fetchone() is None
    assert cursor.fetchall() == []


def test_staged_queues_and_row_lists_are_copied() -> None:
    """Copy both queues and each ``fetchall`` row list, so the caller can reuse its lists."""

    row_list = [(1,)]
    fetchone_rows, fetchall_lists = [(9,)], [row_list]
    connection = RecordingConnection(
        fetchone_results=fetchone_rows, fetchall_results=fetchall_lists
    )
    fetchone_rows.clear()
    fetchall_lists.clear()
    row_list.append((2,))

    assert connection.fetchone_results == [(9,)]
    assert connection.fetchall_results == [[(1,)]]


def test_transaction_blocks_are_counted_and_errors_propagate() -> None:
    """Count each ended ``with connection`` block and let its error reach the caller."""

    connection = RecordingConnection()

    with connection as entered:
        assert entered is connection
    with pytest.raises(RuntimeError, match="rolled back"):
        with connection, connection.cursor() as cursor:
            assert isinstance(cursor, RecordingCursor)
            raise RuntimeError("rolled back")

    assert connection.transaction_exits == 2


def test_each_cursor_call_returns_a_new_cursor_bound_to_the_connection() -> None:
    """Hand out a fresh cursor per call, each one writing to the same connection."""

    connection = RecordingConnection()

    first, second = connection.cursor(), connection.cursor()

    assert first is not second
    assert first.connection is connection and second.connection is connection
