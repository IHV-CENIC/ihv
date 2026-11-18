"""Preserve recovery report bytes, failure artifacts, and direct command imports."""

import json
import os
from pathlib import Path
from stat import S_IMODE
import subprocess
import sys

import pytest

from common.io.json_helpers import load_json_object
from storage.recovery.report_files import write_recovery_report


@pytest.mark.parametrize("payload", [None, [], 42, "text", True])
def test_object_reader_preserves_custom_diagnostic(tmp_path: Path, payload: object) -> None:
    """Only a decoded non-object receives the caller-selected message."""

    path = tmp_path / "report.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    message = f"Expected a JSON object in {path}"
    with pytest.raises(ValueError) as caught:
        load_json_object(path, error_message=message)
    assert str(caught.value) == message


def test_object_reader_keeps_parse_and_file_errors(tmp_path: Path) -> None:
    """A shape diagnostic cannot replace a parse error or a missing-file error."""

    path = tmp_path / "report.json"
    with pytest.raises(FileNotFoundError):
        load_json_object(path, error_message="shape only")
    path.write_text("{", encoding="utf-8")
    with pytest.raises(json.JSONDecodeError):
        load_json_object(path, error_message="shape only")


@pytest.mark.parametrize("create_parents", [False, True])
def test_report_writer_retains_bytes_and_existing_temporary_mode(
    tmp_path: Path, create_parents: bool
) -> None:
    """Reuse the fixed temporary path and preserve its mode when replacing the report."""

    path = tmp_path / "report.json"
    path.write_text("old report", encoding="utf-8")
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text("old temporary", encoding="utf-8")
    temporary.chmod(0o640)
    write_recovery_report(path, {"z": "Cuvée", "a": [1]}, create_parents=create_parents)
    assert path.read_bytes() == b'{\n  "a": [\n    1\n  ],\n  "z": "Cuv\\u00e9e"\n}\n'
    assert S_IMODE(path.stat().st_mode) == 0o640
    assert not temporary.exists()


def test_report_writer_respects_parent_policy(tmp_path: Path) -> None:
    """Path comparison cannot create parents while restoration commands can."""

    path = tmp_path / "absent" / "report.json"
    with pytest.raises(FileNotFoundError):
        write_recovery_report(path, {}, create_parents=False)
    assert not path.parent.exists()
    write_recovery_report(path, {})
    assert path.read_bytes() == b"{}\n"


def test_report_writer_retains_failed_replace_artifact(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failed replace leaves the completed temporary file and original report."""

    path = tmp_path / "report.json"
    path.write_text("old report", encoding="utf-8")

    def fail_replace(temporary: Path, destination: Path) -> None:
        """Check the exact replacement pair before simulating a filesystem failure."""

        assert temporary == path.with_suffix(".json.tmp")
        assert destination == path
        raise OSError("replacement failed")

    monkeypatch.setattr(Path, "replace", fail_replace)
    with pytest.raises(OSError, match="replacement failed"):
        write_recovery_report(path, {"ready": True})
    assert path.read_text() == "old report"
    assert path.with_suffix(".json.tmp").read_bytes() == b'{\n  "ready": true\n}\n'


def test_report_writer_does_not_replace_on_serialization_failure(tmp_path: Path) -> None:
    """An invalid payload leaves both prior report and temporary bytes intact."""

    path = tmp_path / "report.json"
    path.write_text("old report")
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text("old temporary")
    with pytest.raises(TypeError):
        write_recovery_report(path, {"invalid": object()})
    assert path.read_text() == "old report"
    assert temporary.read_text() == "old temporary"


@pytest.mark.parametrize(
    "name",
    [
        "audit_studio_s3_deletions",
        "classify_studio_s3_unmatched",
        "restore_s3_recovery_to_local",
        "verify_studio_s3_restoration",
        "restore_studio_s3_deletions",
        "restore_selected_s3_versions",
        "compare_studio_candidate_paths",
        "verify_studio_candidate_content",
    ],
)
def test_recovery_commands_resolve_shared_imports(tmp_path: Path, name: str) -> None:
    """Each direct recovery script loads from any working directory without PYTHONPATH."""

    script = Path(__file__).resolve().parents[2] / "storage/recovery" / f"{name}.py"
    environment = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}
    result = subprocess.run(
        [sys.executable, str(script), "--help"],
        cwd=tmp_path,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
    )
    assert result.stdout.startswith("usage:")


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        (
            "classify_studio_s3_unmatched",
            [
                "--candidates",
                "bad.json",
                "--inventory",
                "unused",
                "--correction-report",
                "unused",
                "--output",
                "unused",
            ],
        ),
        (
            "verify_studio_s3_restoration",
            ["--manifest", "bad.json", "--apply-report", "unused", "--output", "unused"],
        ),
        (
            "restore_s3_recovery_to_local",
            ["build-manifest", "--verification-report", "bad.json", "--output", "unused"],
        ),
    ],
)
def test_recovery_reader_calls_keep_object_error(
    tmp_path: Path, name: str, arguments: list[str]
) -> None:
    """Malformed report shapes fail at the reader before any external work starts."""

    script = Path(__file__).resolve().parents[2] / "storage/recovery" / f"{name}.py"
    (tmp_path / "bad.json").write_text("[]")
    result = subprocess.run(
        [sys.executable, str(script), *arguments],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    assert "Expected a JSON object in bad.json" in result.stderr
    assert not (tmp_path / "unused").exists()


def test_local_manifest_keeps_lowercase_md5_values(tmp_path: Path) -> None:
    """Shared ETag cleanup preserves the local command's additional lowercase MD5 rule."""

    from argparse import Namespace
    from storage.recovery.restore_s3_recovery_to_local import build_manifest

    source = tmp_path / "source.json"
    source.write_text(json.dumps({"bucket": "bucket", "endpoint_url": "unused"}))
    verification = tmp_path / "verification.json"
    verification.write_text(
        json.dumps(
            {
                "manifest": str(source),
                "results": [
                    {
                        "status": "verified",
                        "key": "IHV_UPLOAD/file.bin",
                        "size": 3,
                        "etag": '"' + "A" * 32 + '"',
                    }
                ],
            }
        )
    )
    output = tmp_path / "manifest.json"
    assert (
        build_manifest(
            Namespace(
                verification_report=[verification],
                output=output,
                aws="must-not-run",
            )
        )
        == 0
    )
    assert json.loads(output.read_text())["objects"] == [
        {
            "key": "IHV_UPLOAD/file.bin",
            "relative_path": "file.bin",
            "size": 3,
            "md5": "a" * 32,
        }
    ]
