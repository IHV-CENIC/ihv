"""Reject incomplete recovery inputs and changed native row identities."""

import hashlib
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import urllib.error
from unittest.mock import patch

import pytest

from sensors.influxdb.engine.rehearsal_rows import parse_csv, point_hashes
from sensors.influxdb.engine.rehearse import verify_backup
from sensors.influxdb.engine.rehearsal_http import check_tokens, metadata
from sensors.influxdb.engine.rehearsal_process import cli


PREFIX = (
    "#datatype,string,long,dateTime:RFC3339,double,string,string,string\n"
    "#group,false,false,false,false,true,true,true\n"
    "#default,_result,,,,,,\n"
    ",result,table,_time,_value,_measurement,_field,device\n"
)
ROW = ",,0,2026-10-09T00:00:00Z,12.25,temperature,value,one\n"


def test_native_row_hash_preserves_value_type_tags_and_nanoseconds():
    """Bind hashes to native values and preserve tag and nanosecond identities."""
    point = list(parse_csv(io.StringIO(PREFIX + ROW)))[0]
    row, identity = point_hashes(point)
    assert point_hashes(dict(point, _time="2026-10-09T00:00:00.000000000Z")) == (row, identity)
    changed, same_identity = point_hashes(dict(point, _value="12.5"))
    assert changed != row and same_identity == identity
    assert point_hashes(dict(point, device="two"))[1] != identity
    assert point_hashes(dict(point, __value_type="string"))[0] != row
    assert point_hashes(dict(point, _time="2026-10-09T00:00:00.000000001Z"))[1] != identity


@pytest.mark.parametrize(
    "source",
    [
        PREFIX + ROW.rsplit(",", 1)[0] + "\n",
        PREFIX.replace("#datatype", "#unknown") + ROW,
        PREFIX.replace("#default,_result,,,,,,", "#default,_result,,injected,,,,") + ROW,
        PREFIX + ROW + ROW.replace(",one", ",two"),
    ],
)
def test_native_parser_rejects_incomplete_or_changed_series(source):
    """Reject truncated rows, invalid annotations, defaults, and changed series tags."""
    with pytest.raises(AssertionError):
        list(parse_csv(io.StringIO(source)))


def test_backup_guard_rejects_modified_missing_extra_and_symlink_files(tmp_path):
    """Require the exact captured backup bytes and inventory without symlinks."""
    backup = tmp_path / "backup"
    backup.mkdir()
    source = backup / "capture.gz"
    source.write_bytes(b"retained-payload")
    hashes = tmp_path / "backup.sha256"
    hashes.write_text(hashlib.sha256(source.read_bytes()).hexdigest() + "  capture.gz\n")
    assert verify_backup(backup, hashes)["hashesMatch"]
    source.write_bytes(b"modified")
    with pytest.raises(AssertionError):
        verify_backup(backup, hashes)
    source.unlink()
    with pytest.raises(AssertionError):
        verify_backup(backup, hashes)
    source.write_bytes(b"retained-payload")
    extra = backup / "extra"
    extra.write_bytes(b"extra")
    with pytest.raises(AssertionError):
        verify_backup(backup, hashes)
    extra.unlink()
    extra.symlink_to(source)
    with pytest.raises(AssertionError):
        verify_backup(backup, hashes)


@pytest.mark.parametrize("timeout", [False, True])
def test_cli_errors_do_not_expose_operator_token(tmp_path, timeout):
    """Keep operator tokens out of nonzero-exit and deadline error messages."""
    token = "private-operator-token"
    arguments = ["restore", "--operator-token", token]
    with patch("subprocess.run") as run:
        if timeout:
            run.side_effect = subprocess.TimeoutExpired(["influx", *arguments], 1)
        else:
            run.return_value.returncode = 1
        with pytest.raises((AssertionError, RuntimeError)) as error:
            cli(Path("/bin/influx"), arguments, token, tmp_path / "cli.log", timeout=1)
        assert token not in str(error.value)


def test_metadata_requests_each_organization_for_scoped_resources():
    """Capture scoped metadata for each organization through the direct HTTP owner."""

    def response(host, path, token):
        """Return scoped resource rows and require an organization query parameter."""
        name = path.split("/")[-1].split("?")[0]
        if name == "orgs":
            return {name: [{"id": "one"}, {"id": "two"}]}
        if name in {"remotes", "replications", "tasks"}:
            assert "orgID=" in path
            return {name: [{"id": name + path.split("orgID=")[1]}]}
        return {name: []}

    with patch("sensors.influxdb.engine.rehearsal_http.api", side_effect=response):
        result = metadata("http://127.0.0.1:8099", "fixture-token")
    assert all(len(result[name]) == 2 for name in ("remotes", "replications", "tasks"))


def test_token_check_preserves_baseline_denials_but_rejects_new_denials():
    """Preserve original denied-token responses and reject changed authorization behavior."""
    rows = [
        {"id": "valid", "status": "active", "token": "valid", "userID": "user"},
        {"id": "denied", "status": "active", "token": "denied", "userID": "user"},
    ]

    def response(host, path, token):
        """Return the original user or the captured denied-token response."""
        if token == "denied":
            raise urllib.error.HTTPError(host + path, 401, "Unauthorized", {}, None)
        return {"id": "user"}

    with patch("sensors.influxdb.engine.rehearsal_http.api", side_effect=response):
        baseline = check_tokens("http://127.0.0.1:8099", rows)
        assert check_tokens("http://127.0.0.1:8099", rows, baseline) == baseline
    with patch("sensors.influxdb.engine.rehearsal_http.api", return_value={"id": "user"}):
        with pytest.raises(AssertionError, match="behavior changed"):
            check_tokens("http://127.0.0.1:8099", rows, baseline)


@pytest.mark.parametrize("entrypoint", ["file", "module"])
def test_rehearsal_entrypoints_import_the_complete_isolated_payload(tmp_path, entrypoint):
    """Load both supported commands from copied owners without starting a rehearsal."""
    payload = tmp_path / "payload"
    target = payload / "sensors/influxdb/engine"
    target.mkdir(parents=True)
    for name in (
        "rehearse.py",
        "rehearsal_http.py",
        "rehearsal_process.py",
        "rehearsal_parity.py",
        "rehearsal_rows.py",
    ):
        shutil.copyfile(Path("sensors/influxdb/engine") / name, target / name)
    outside = tmp_path / "outside"
    outside.mkdir()
    command = (
        [str(target / "rehearse.py")]
        if entrypoint == "file"
        else ["-m", "sensors.influxdb.engine.rehearse"]
    )
    result = subprocess.run(
        [sys.executable, *command, "--help"],
        cwd=outside,
        env={**os.environ, "PYTHONPATH": str(payload) if entrypoint == "module" else ""},
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0, result.stderr
    assert "--backup-hashes" in result.stdout
    assert "--candidate-influxd" in result.stdout
    assert "--influx-cli" in result.stdout
