"""Metadata parsing and stored snapshot validation across runtime consumers."""

from datetime import datetime, timezone
import importlib
from unittest.mock import MagicMock

import pytest

from sensors.influxdb.runtime import metadata_payload
from tests.support.influx_runtime_test_support import watchdog as watchdog


def envelope(parts, closed=True):
    """Wrap named binary parts in an optionally closed multipart body."""
    body = b""
    for name, payload in parts:
        body += (
            b'--boundary\r\nContent-Disposition: form-data; name="'
            + name.encode()
            + b'"\r\n\r\n'
            + payload
            + b"\r\n"
        )
    if closed:
        body += b"--boundary--\r\n"
    return "multipart/form-data; boundary=boundary", body


def valid_bolt(size=4096):
    """Build a nonzero Bolt payload with the expected magic and requested size."""
    return b"\0" * 16 + metadata_payload.BOLT_MAGIC + b"a" * (size - 20)


@pytest.mark.parametrize(
    "parts,closed",
    [
        ([("sql", b"data")], True),
        ([("kv", valid_bolt()), ("kv", valid_bolt())], True),
        ([("../kv", valid_bolt())], True),
        ([("kv", valid_bolt())], False),
    ],
)
def test_metadata_rejects_missing_duplicate_unsafe_or_truncated_parts(parts, closed):
    with pytest.raises(RuntimeError):
        metadata_payload.parse_metadata(*envelope(parts, closed))


def test_metadata_requires_multipart_and_enforces_size(monkeypatch):
    with pytest.raises(RuntimeError, match="multipart"):
        metadata_payload.parse_metadata("application/octet-stream", valid_bolt())
    monkeypatch.setattr(metadata_payload, "MAX_METADATA_BYTES", 10)
    with pytest.raises(RuntimeError, match="exceeds"):
        metadata_payload.parse_metadata(*envelope([("kv", valid_bolt())]))
    with pytest.raises(RuntimeError, match="exceeds"):
        metadata_payload.verify_bolt(valid_bolt())


@pytest.mark.parametrize(
    "payload",
    [
        b"",
        valid_bolt(4095),
        b"\0" * 4096,
        b"\0" * 16 + metadata_payload.BOLT_MAGIC + b"\0" * 8192,
        b"a" * 65536 + metadata_payload.BOLT_MAGIC,
    ],
)
def test_raw_bolt_rejects_invalid_boundaries(payload):
    with pytest.raises(RuntimeError):
        metadata_payload.verify_bolt(payload)


def test_raw_bolt_accepts_minimum_and_magic_window_boundary():
    assert metadata_payload.verify_bolt(valid_bolt())
    assert metadata_payload.verify_bolt(b"a" * 65532 + metadata_payload.BOLT_MAGIC)


def test_watchdog_rejects_zeroed_kv_despite_large_sql_part(watchdog, monkeypatch):
    damaged = b"\0" * 16 + metadata_payload.BOLT_MAGIC + b"\0" * 8192
    parts = metadata_payload.parse_metadata(
        *envelope([("kv", damaged), ("sql", b"a" * 20000)])
    )
    monkeypatch.setattr(watchdog, "fetch_metadata", lambda *args: parts)
    watchdog.check_bolt()
    assert len(watchdog.problems) == 1
    assert "all zeros" in watchdog.problems[0]
    assert not watchdog.notes


def test_watchdog_and_snapshot_share_raw_contract(watchdog, monkeypatch, tmp_path):
    snapshot = importlib.import_module("sensors.influxdb.runtime.snapshot_metadata")
    monkeypatch.setattr(snapshot, "fetch_metadata", lambda *args: {"kv": valid_bolt(4095)})
    monkeypatch.setattr(snapshot, "DESTS", [str(tmp_path)])
    with pytest.raises(RuntimeError, match="small"):
        snapshot.main()
    assert list(tmp_path.iterdir()) == []
    monkeypatch.setattr(watchdog, "fetch_metadata", lambda *args: {"kv": valid_bolt()})
    watchdog.check_bolt()
    assert not watchdog.problems


def test_watchdog_rechecks_snapshot_bytes(watchdog, monkeypatch, tmp_path):
    import gzip

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H%M%SZ")
    snapshot = tmp_path / stamp
    snapshot.mkdir()
    (snapshot / "OK").write_text("previously accepted")
    # A saved marker cannot make an undersized Bolt payload valid.
    with gzip.open(snapshot / "kv.gz", "wb") as output:
        output.write(valid_bolt(4095))
    monkeypatch.setattr(watchdog, "SNAP_DIRS", [str(tmp_path)])
    watchdog.check_snapshots()
    assert len(watchdog.problems) == 1
    assert "small" in watchdog.problems[0]


def test_metadata_fetch_checks_actual_content_type_and_bounded_body(monkeypatch):
    content_type, body = envelope([("kv", valid_bolt()), ("sql", b"sqlite")])
    response = MagicMock()
    response.headers.get.return_value = content_type
    response.read.return_value = body
    opener = MagicMock()
    opener.return_value.__enter__.return_value = response
    monkeypatch.setattr(metadata_payload.urllib.request, "urlopen", opener)
    assert (
        metadata_payload.fetch_metadata("http://primary", "test-token")["kv"] == valid_bolt()
    )
    response.read.assert_called_once_with(metadata_payload.MAX_METADATA_BYTES + 1)
    assert opener.call_args.args[0].full_url == "http://primary/api/v2/backup/metadata"
