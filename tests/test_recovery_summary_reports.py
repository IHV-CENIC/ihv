"""Preserve complete recovery summary contracts at their local publication seam."""

import csv
from datetime import datetime
import importlib
import json
from types import SimpleNamespace

import pytest


@pytest.fixture(
    params=["search_studio_candidate_alternates", "verify_studio_candidate_content"]
)
def summary_command(request, tmp_path, monkeypatch):
    """Provide real output files with controlled transport, time and S3 session boundaries."""
    module = importlib.import_module("storage.recovery." + request.param)
    recorded_at = datetime.fromisoformat("2026-11-05T12:00:00+00:00")

    class FixedClock:
        """Keep the report timestamp independent of test execution time."""

        @staticmethod
        def now(zone):
            """Return the fixed aware clock using the caller's requested timezone."""
            return recorded_at.astimezone(zone)

    monkeypatch.setattr(module, "datetime", FixedClock)
    options = SimpleNamespace(
        candidates=tmp_path / "candidates.csv",
        output=tmp_path / "alternate.csv",
        summary=tmp_path / "summary.json",
        host="test-host-é",
        identity=tmp_path / "identity",
        remote_report=tmp_path / "remote.csv",
        report=tmp_path / "content.csv",
        endpoint_url="https://invalid.local",
        workers=2,
        bucket="test-bucket",
    )
    options.candidates.write_text("synthetic input\n")
    options.summary.write_text("previous summary\n")
    temporary = options.summary.with_suffix(".json.tmp")
    temporary.write_text("previous temporary\n")
    temporary.chmod(0o640)
    if request.param == "search_studio_candidate_alternates":
        rows = [
            {
                "classification": "basename_and_size_match",
                "size": "5",
                "key": "IHV_UPLOAD/_unsorted/sample.bin",
                "alternate_matches_json": '[{"root":"first"},{"root":"second"}]',
            },
            {
                "classification": "no_alternate_match",
                "size": "9",
                "key": "IHV_UPLOAD/_unsorted/missing.bin",
                "alternate_matches_json": "[]",
            },
        ]

        def transfer(**kwargs):
            """Supply the remote scan result without launching a process."""
            assert kwargs["candidates"] == options.candidates
            assert kwargs["output"] == options.output
            with options.output.open("w", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
            return 0

        monkeypatch.setattr(module, "parse_candidate_scan_args", lambda _: options)
        monkeypatch.setattr(module, "transfer_candidate_report", transfer)
        expected = {
            "generated_at": recorded_at.isoformat(),
            "host": options.host,
            "candidate_source": str(options.candidates),
            "comparison_report": str(options.output),
            "candidate_count": 2,
            "candidate_bytes": 14,
            "status_counts": {"basename_and_size_match": 1, "no_alternate_match": 1},
            "status_bytes": {"basename_and_size_match": 5, "no_alternate_match": 9},
            "top_level_status_counts": {
                "_unsorted": {"basename_and_size_match": 1, "no_alternate_match": 1}
            },
            "root_match_counts": {"first": 1, "second": 1},
            "match_note": (
                "Matches use exact basename and byte size; content verification is separate."
            ),
        }
        exit_code = 0
    else:
        rows = [
            {
                "key": "IHV_UPLOAD/verified.bin",
                "size": "5",
                "etag": "etag",
                "prior_version_id": "version",
                "source_kind": "exact",
                "local_status": "md5_verified",
                "verified_local_path": "synthetic.bin",
                "error": "",
            },
            {
                "key": "IHV_UPLOAD/missing.bin",
                "size": "9",
                "etag": "etag",
                "prior_version_id": "version",
                "source_kind": "exact",
                "local_status": "local_read_failed",
                "verified_local_path": "",
                "error": "synthetic read failure",
            },
        ]
        monkeypatch.setattr(module, "parse_args", lambda: options)
        monkeypatch.setattr(module, "build_remote_input", lambda _: (options.candidates, 2))

        def remote(args, input_path):
            """Write controlled local check rows while preserving the real main loop."""
            assert args is options and input_path == options.candidates
            with options.remote_report.open("w", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)

        class Session:
            """Prevent network client setup at the external-session seam."""

            def create_client(self, service, **kwargs):
                """Return a sentinel; these rows need no remote byte reads."""
                assert service == "s3"
                assert kwargs["endpoint_url"] == options.endpoint_url
                return object()

        monkeypatch.setattr(module, "run_remote_checks", remote)
        monkeypatch.setattr(module, "get_session", Session)
        expected = {
            "generated_at": recorded_at.isoformat(),
            "selected_candidate_count": 2,
            "result_count": 2,
            "status_counts": {"failed": 1, "verified": 1},
            "status_bytes": {"failed": 9, "verified": 5},
            "remote_report": str(options.remote_report),
            "comparison_report": str(options.report),
        }
        exit_code = 1
    return SimpleNamespace(
        module=module, options=options, expected=expected, exit_code=exit_code
    )


def test_summary_main_publishes_exact_contract(summary_command, capsys):
    """Preserve schema, stdout, exit status, previous temporary mode and final replacement."""
    command = summary_command
    assert command.module.main() == command.exit_code
    assert json.loads(command.options.summary.read_text()) == command.expected
    expected_bytes = (json.dumps(command.expected, indent=2, sort_keys=True) + "\n").encode()
    assert command.options.summary.read_bytes() == expected_bytes
    assert capsys.readouterr().out.endswith(expected_bytes.decode())
    assert command.options.summary.stat().st_mode & 0o777 == 0o640
    assert not command.options.summary.with_suffix(".json.tmp").exists()


def test_summary_main_requires_existing_parent(summary_command):
    """Summary publication must not create a previously missing output directory."""
    command = summary_command
    command.options.summary = command.options.summary.parent / "absent" / "summary.json"
    with pytest.raises(FileNotFoundError):
        command.module.main()
    assert not command.options.summary.parent.exists()
