"""Complete streaming fingerprints retain ordering, multiplicity, and bounds."""

import hashlib

import pytest

from storage.recovery.mirror import postgres_table_fingerprint as fingerprint


class Cursor:
    def __init__(self, chunks, failure=None):
        self.chunks = chunks
        self.failure = failure
        self.query = None

    def copy_expert(self, query, sink):
        self.query = query
        for chunk in self.chunks:
            assert sink.write(chunk) == len(chunk)
        if self.failure:
            raise self.failure


def test_complete_ordering_duplicates_and_arbitrary_copy_chunks(tmp_path, monkeypatch):
    """Sort rows locally without ORDER BY, keep duplicates, and ignore COPY chunk splits."""
    monkeypatch.setattr(fingerprint, "CHUNK_BYTES", 66)
    values = [hashlib.md5(value).hexdigest().encode() for value in [b"z", b"a", b"z", b"b"]]
    raw = b"".join(value + b"\n" for value in values)
    cursor = Cursor([raw[:7], raw[7:36], raw[36:77], raw[77:]])
    actual = fingerprint.table_fingerprint(cursor, 'strange"schema', "table", tmp_path)
    expected = hashlib.sha256(b"".join(value + b"\n" for value in sorted(values)))
    assert actual == {"rows": 4, "sortedRowMD5StreamSHA256": expected.hexdigest()}
    assert "ORDER BY" not in str(cursor.query)
    assert 'strange"schema' in str(cursor.query)
    assert list(tmp_path.iterdir()) == []


def test_empty_table(tmp_path):
    """Give zero rows and the SHA-256 of empty input for an empty table."""
    assert fingerprint.table_fingerprint(Cursor([]), "public", "empty", tmp_path) == {
        "rows": 0,
        "sortedRowMD5StreamSHA256": hashlib.sha256(b"").hexdigest(),
    }


@pytest.mark.parametrize("raw", [b"1\n", b"A" * 32 + b"\n", b"a" * 32, b"a" * 33])
def test_malformed_copy_stops_without_a_receipt(tmp_path, raw):
    """Reject a COPY row that is not 32 lowercase hex digits and a newline, with no files."""
    with pytest.raises(ValueError):
        fingerprint.table_fingerprint(Cursor([raw]), "public", "bad", tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_byte_limit_stops_and_cleans_completed_parts(tmp_path, monkeypatch):
    """Stop at the byte limit and remove the sorted runs already written."""
    monkeypatch.setattr(fingerprint, "CHUNK_BYTES", 33)
    raw = b"a" * 32 + b"\n"
    with pytest.raises(ValueError, match="byte limit"):
        fingerprint.table_fingerprint(
            Cursor([raw, raw]), "public", "large", tmp_path, max_bytes=33
        )
    assert list(tmp_path.iterdir()) == []


def test_copy_failure_removes_completed_runs(tmp_path, monkeypatch):
    """Remove the sorted runs already written when COPY fails, and raise its error."""
    monkeypatch.setattr(fingerprint, "CHUNK_BYTES", 33)
    with pytest.raises(RuntimeError, match="connection lost"):
        fingerprint.table_fingerprint(
            Cursor([b"a" * 32 + b"\n"], RuntimeError("connection lost")),
            "public",
            "t",
            tmp_path,
        )
    assert list(tmp_path.iterdir()) == []


def test_expired_deadline_stops_before_copy_data(tmp_path, monkeypatch):
    """Time out at the first COPY write after the deadline, and leave no files."""
    clock = iter([0, 2])
    monkeypatch.setattr(fingerprint.time, "monotonic", lambda: next(clock))
    with pytest.raises(TimeoutError):
        fingerprint.table_fingerprint(
            Cursor([b"a" * 32 + b"\n"]), "public", "t", tmp_path, timeout_seconds=1
        )
    assert list(tmp_path.iterdir()) == []


def test_expired_merge_deadline_removes_runs(tmp_path, monkeypatch):
    """Remove the sorted runs when the deadline passes during the merge."""
    original = fingerprint._SortedRows.check_deadline
    calls = []

    def expire_merge(self):
        calls.append(True)
        if self.parts:
            raise TimeoutError("merge deadline")
        original(self)

    monkeypatch.setattr(fingerprint._SortedRows, "check_deadline", expire_merge)
    with pytest.raises(TimeoutError):
        fingerprint.table_fingerprint(Cursor([b"a" * 32 + b"\n"]), "public", "t", tmp_path)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("limit", [0, -1, fingerprint.MAX_BYTES + 1])
def test_invalid_byte_limits(tmp_path, limit):
    """Reject a byte limit that is not positive or that is above ``MAX_BYTES``."""
    with pytest.raises(ValueError):
        fingerprint.table_fingerprint(Cursor([]), "public", "t", tmp_path, max_bytes=limit)


@pytest.mark.parametrize("limit", [0, -1, float("inf"), float("nan")])
def test_invalid_deadlines(tmp_path, limit):
    """Reject a timeout that is not a positive finite number of seconds."""
    with pytest.raises(ValueError):
        fingerprint.table_fingerprint(
            Cursor([]), "public", "t", tmp_path, timeout_seconds=limit
        )
