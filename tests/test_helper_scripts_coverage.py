"""Coverage-focused tests for helper scripts."""

from __future__ import annotations

import csv
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import types
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch


REPO_ROOT = Path(__file__).resolve().parents[1]
CHECK_RATIO_PATH = REPO_ROOT / "scripts" / "check_k8s_resource_ratio.py"
NEXTCLOUD_SHARE_PATH = REPO_ROOT / "scripts" / "nextcloud_share.py"
LIST_NEXTCLOUD_PATH = REPO_ROOT / "scripts" / "list_nextcloud_share.py"
BUILD_I360_TABLE_PATH = REPO_ROOT / "scripts" / "build_i360_embedded_table.py"
MONITOR_TRAINER_BUILD_PATH = REPO_ROOT / "tmp" / "monitor_trainer_build.sh"


def load_module(module_name: str, module_path: Path):
    spec = importlib.util.spec_from_file_location(module_name, module_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


CHECK_RATIO = load_module("test_check_ratio_module", CHECK_RATIO_PATH)
NEXTCLOUD_SHARE = load_module("test_nextcloud_share_module", NEXTCLOUD_SHARE_PATH)
LIST_NEXTCLOUD = load_module("test_list_nextcloud_module", LIST_NEXTCLOUD_PATH)


class HelperScriptCoverageTests(unittest.TestCase):
    def test_build_i360_embedded_table_generates_expected_rows(self) -> None:
        class NonClosingStringIO(io.StringIO):
            def close(self) -> None:
                self.seek(0)

        input_payloads = {
            "VID_20260107_120100_00_023.exiftool.embedded.txt": (
                "---- File ----\n"
                "File Name : demo.mp4\n"
                "Create Date : 2026:01:07 12:01:00+00:00\n"
                "---- Insta360 ----\n"
                "GPS Latitude : 35 deg 00' 00.00\" N\n"
                "Accelerometer : 0.1 0.2 0.3\n"
                "Unknown 02 : Binary data 12 bytes\n"
            ),
            "VID_20260107_120100_00_022.exiftool.embedded.txt": (
                "---- Track 1 ----\n"
                "Video Frame Rate : 29.97\n"
                "Track Layer : 1\n"
                "Compressor Name : H.264\n"
            ),
        }
        output_buffer = NonClosingStringIO()

        def fake_open(
            path_obj: Path,
            mode: str = "r",
            buffering: int = -1,
            encoding: str | None = None,
            errors: str | None = None,
            newline: str | None = None,
        ):
            del buffering, encoding, errors, newline
            path_name = Path(path_obj).name
            if "r" in mode and path_name in input_payloads:
                return io.StringIO(input_payloads[path_name])
            if "w" in mode and path_name == "I360_EMBEDDED.csv":
                output_buffer.seek(0)
                output_buffer.truncate(0)
                return output_buffer
            raise FileNotFoundError(path_obj)

        stdout = io.StringIO()
        with patch("pathlib.Path.open", new=fake_open), redirect_stdout(stdout):
            module = load_module("test_build_i360_module", BUILD_I360_TABLE_PATH)

        rows = list(csv.DictReader(io.StringIO(output_buffer.getvalue()), delimiter="|"))
        rows_by_name = {row["field_name"]: row for row in rows}

        self.assertIn("GPS Latitude", rows_by_name)
        self.assertEqual(rows_by_name["GPS Latitude"]["category"], "GPS telemetry")
        self.assertEqual(rows_by_name["Accelerometer"]["scope"], "per-frame")
        self.assertEqual(
            rows_by_name["Unknown 02"]["generic_format"],
            "Binary blob descriptor string",
        )
        self.assertEqual(
            module.infer_description("Track Layer"),
            "QuickTime track-level header field.",
        )
        self.assertEqual(module.infer_scope("Custom", 150), "per-frame")
        self.assertEqual(module.infer_category("Model", "System"), "File system")
        self.assertIn("WROTE", stdout.getvalue())

    def test_build_i360_embedded_table_helper_branches_cover_remaining_formats(self) -> None:
        module = load_module("test_build_i360_branches_module", BUILD_I360_TABLE_PATH)

        self.assertEqual(module.infer_scope("Other", 2), "header")
        self.assertEqual(module.infer_category("Field", "QuickTime"), "Container header")
        self.assertEqual(module.infer_category("Field", "UserData"), "Container header")
        self.assertEqual(module.infer_category("Field", "ExifTool"), "Extraction metadata")
        self.assertEqual(module.infer_category("Field", "Elsewhere"), "Other")
        self.assertEqual(
            module.infer_format("GPS Date/Time", "2026:01:07 12:01:00.0Z"),
            "UTC datetime with fractional seconds (YYYY:MM:DD HH:MM:SS.sZ)",
        )
        self.assertEqual(
            module.infer_format("Clip Duration", "00:00:02"),
            "Duration (H:MM:SS or seconds with unit)",
        )
        self.assertEqual(module.infer_format("Track Layer", "1"), "Integer")
        self.assertEqual(module.infer_format("Exposure Time", "1/60"), "Fraction (1/N)")
        self.assertEqual(
            module.infer_format("Matrix Structure", "1 0 0"),
            "Space-separated numeric vector",
        )
        self.assertEqual(module.infer_format("Battery", "80%"), "Percentage string")
        self.assertEqual(module.infer_format("Numeric", "12.5"), "Numeric (int/float)")
        self.assertEqual(module.infer_format("Comment", "free text"), "Free text")
        self.assertEqual(
            module.infer_description("Unknown 99"),
            "Unidentified metadata atom/tag reported by ExifTool.",
        )
        self.assertEqual(
            module.infer_description("Media Duration"),
            "QuickTime media-level header field.",
        )
        self.assertEqual(
            module.infer_description("Audio Channels"),
            "Audio stream descriptor field.",
        )
        self.assertEqual(
            module.infer_description("Image Width"),
            "Video frame dimension descriptor.",
        )
        self.assertEqual(
            module.infer_description("Major Brand"),
            "Container compatibility branding field.",
        )
        self.assertEqual(
            module.infer_description("Create Date"),
            "Container-level creation/modification timestamp.",
        )
        self.assertEqual(
            module.infer_description("Compressor ID"),
            "Codec/compressor identifier field.",
        )
        self.assertEqual(
            module.infer_description("Something Else"),
            "Metadata field extracted from container or embedded telemetry.",
        )

    def test_check_k8s_resource_ratio_helpers_and_main(self) -> None:
        self.assertEqual(CHECK_RATIO.parse_cpu_to_millicores("500m"), 500.0)
        self.assertEqual(CHECK_RATIO.parse_cpu_to_millicores("2"), 2000.0)
        self.assertEqual(CHECK_RATIO.parse_mem_to_mib("512Mi"), 512.0)
        self.assertEqual(CHECK_RATIO.parse_mem_to_mib("2Gi"), 2048.0)

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            manifest_dir = root / "k8s"
            manifest_dir.mkdir()
            (manifest_dir / "job.yaml").write_text(
                "resources:\n"
                "  requests:\n"
                "    cpu: 100m\n"
                "    memory: 128Mi\n"
                "  limits:\n"
                "    cpu: 500m\n"
                "    memory: 512Mi\n",
                encoding="utf-8",
            )

            resolved_root = root.resolve()
            violations = CHECK_RATIO.find_ratio_violations(resolved_root, 1.2, ["k8s"])

            stdout = io.StringIO()
            with patch.object(
                sys,
                "argv",
                ["check", "--root", str(resolved_root), "--manifest-dir", "k8s"],
            ), redirect_stdout(stdout):
                exit_code = CHECK_RATIO.main()

        self.assertEqual(len(violations), 1)
        self.assertIn("cpu 100m->500m", violations[0])
        self.assertEqual(exit_code, 1)
        self.assertIn("-- total violations: 1", stdout.getvalue())

    def test_monitor_trainer_build_exits_on_failed_job(self) -> None:
        kubectl_output = ""
        sleep_was_called = False
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            bin_dir = temp_root / "bin"
            bin_dir.mkdir()
            kubectl_log = temp_root / "kubectl.log"
            sleep_log = temp_root / "sleep.log"

            fake_kubectl = bin_dir / "kubectl"
            fake_kubectl.write_text(
                "\n".join(
                    [
                        "#!/usr/bin/env bash",
                        "set -euo pipefail",
                        f"printf '%s|%s\\n' \"$PWD\" \"$*\" >> \"{kubectl_log}\"",
                        "job_name=\"$5\"",
                        "jsonpath=\"$7\"",
                        "case \"${job_name}:${jsonpath}\" in",
                        "  base-job:jsonpath={.status.active}) echo 0 ;;",
                        "  base-job:jsonpath={.status.succeeded}) echo 0 ;;",
                        "  base-job:jsonpath={.status.failed}) echo 1 ;;",
                        "  train-job:jsonpath={.status.active}) echo 1 ;;",
                        "  train-job:jsonpath={.status.succeeded}) echo 0 ;;",
                        "  train-job:jsonpath={.status.failed}) echo 0 ;;",
                        "  *) echo \"unexpected kubectl call: $*\" >&2; exit 99 ;;",
                        "esac",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            fake_kubectl.chmod(fake_kubectl.stat().st_mode | 0o111)

            fake_sleep = bin_dir / "sleep"
            fake_sleep.write_text(
                "\n".join(
                    [
                        "#!/usr/bin/env bash",
                        "set -euo pipefail",
                        f"printf '%s|%s\\n' \"$PWD\" \"$*\" >> \"{sleep_log}\"",
                        "exit 88",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            fake_sleep.chmod(fake_sleep.stat().st_mode | 0o111)

            result = subprocess.run(
                ["bash", str(MONITOR_TRAINER_BUILD_PATH)],
                cwd=REPO_ROOT,
                env={
                    "PATH": f"{bin_dir}:/usr/bin:/bin",
                    "BASE_JOB": "base-job",
                    "TRAIN_JOB": "train-job",
                    "K8S_NAMESPACE": "ihv-cenic",
                },
                check=False,
                capture_output=True,
                text=True,
            )

            kubectl_output = kubectl_log.read_text(encoding="utf-8")
            sleep_was_called = sleep_log.exists()

        self.assertEqual(result.returncode, 1)
        self.assertIn("Monitoring base-job and train-job", result.stderr)
        self.assertIn("Base job failed: 0/0/1", result.stderr)
        self.assertIn("base=0/0/1 train=1/0/0", result.stdout)
        self.assertTrue(kubectl_output.strip())
        self.assertFalse(sleep_was_called)

    def test_nextcloud_share_helpers_and_recursive_iteration(self) -> None:
        info = NEXTCLOUD_SHARE.parse_nextcloud_share_url(
            "https://example.test/index.php/s/token123"
        )
        self.assertEqual(info.token, "token123")
        self.assertEqual(info.webdav_base_url, "https://example.test/public.php/webdav")
        self.assertTrue(NEXTCLOUD_SHARE._basic_auth_header("user", "pw").startswith("Basic "))
        self.assertIsNone(NEXTCLOUD_SHARE._parse_http_date(""))
        parsed_date = NEXTCLOUD_SHARE._parse_http_date("Wed, 21 Oct 2015 07:28:00 GMT")
        self.assertEqual(parsed_date, datetime(2015, 10, 21, 7, 28, tzinfo=timezone.utc))

        client = NEXTCLOUD_SHARE.NextcloudPublicShareWebDav(
            share_url="https://example.test/s/token123"
        )
        self.assertEqual(
            client._build_url("nested/file.txt"),
            "https://example.test/public.php/webdav/nested/file.txt",
        )

        listing_map = {
            "/": [
                NEXTCLOUD_SHARE.WebDavEntry(
                    path="/",
                    is_dir=True,
                    size=None,
                    etag=None,
                    last_modified=None,
                ),
                NEXTCLOUD_SHARE.WebDavEntry(
                    path="/folder",
                    is_dir=True,
                    size=None,
                    etag="a",
                    last_modified=None,
                ),
                NEXTCLOUD_SHARE.WebDavEntry(
                    path="/root.txt",
                    is_dir=False,
                    size=1,
                    etag="b",
                    last_modified=None,
                ),
            ],
            "/folder": [
                NEXTCLOUD_SHARE.WebDavEntry(
                    path="/folder",
                    is_dir=True,
                    size=None,
                    etag=None,
                    last_modified=None,
                ),
                NEXTCLOUD_SHARE.WebDavEntry(
                    path="/folder/nested.txt",
                    is_dir=False,
                    size=2,
                    etag="c",
                    last_modified=None,
                ),
            ],
        }

        with patch.object(
            client,
            "_propfind",
            side_effect=lambda remote_dir, depth=1: listing_map[remote_dir],
        ):
            top_level = client.listdir("/")
            recursive = list(client.iter_files("/"))

        self.assertEqual([entry.path for entry in top_level], ["/folder", "/root.txt"])
        self.assertEqual(
            [entry.path for entry in recursive],
            ["/folder/nested.txt", "/root.txt"],
        )

    def test_nextcloud_share_request_and_download_paths(self) -> None:
        client = NEXTCLOUD_SHARE.NextcloudPublicShareWebDav(
            share_url="https://example.test/s/token123"
        )

        class FakeResponse:
            def __init__(self, chunks: list[bytes]) -> None:
                self._chunks = list(chunks)

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb) -> None:
                return None

            def read(self, _size: int = -1) -> bytes:
                if self._chunks:
                    return self._chunks.pop(0)
                return b""

        request_error = NEXTCLOUD_SHARE.urllib.error.HTTPError(
            url="https://example.test/public.php/webdav/demo.txt",
            code=404,
            msg="Not Found",
            hdrs=None,
            fp=io.BytesIO(b"missing"),
        )

        with patch.object(
            NEXTCLOUD_SHARE.urllib.request,
            "urlopen",
            side_effect=request_error,
        ):
            with self.assertRaises(NEXTCLOUD_SHARE.NextcloudShareError):
                client._request("GET", "https://example.test/public.php/webdav/demo.txt")

        with tempfile.TemporaryDirectory() as temp_dir:
            dest_path = Path(temp_dir) / "download.bin"
            with patch.object(
                NEXTCLOUD_SHARE.urllib.request,
                "urlopen",
                return_value=FakeResponse([b"abc", b"def", b""]),
            ):
                client.download_file("/demo.txt", dest_path=dest_path)

            self.assertEqual(dest_path.read_bytes(), b"abcdef")

    def test_nextcloud_share_propfind_parses_xml_and_handles_errors(self) -> None:
        client = NEXTCLOUD_SHARE.NextcloudPublicShareWebDav(
            share_url="https://example.test/s/token123"
        )
        xml_payload = b"""<?xml version='1.0' encoding='utf-8'?>
<d:multistatus xmlns:d='DAV:'>
    <d:response>
        <d:href>/public.php/webdav/</d:href>
        <d:propstat>
            <d:prop>
                <d:resourcetype><d:collection /></d:resourcetype>
            </d:prop>
        </d:propstat>
    </d:response>
    <d:response>
        <d:href>/public.php/webdav/demo.txt</d:href>
        <d:propstat>
            <d:prop>
                <d:getcontentlength>12</d:getcontentlength>
                <d:getetag>\"etag-1\"</d:getetag>
                <d:getlastmodified>Wed, 21 Oct 2015 07:28:00 GMT</d:getlastmodified>
            </d:prop>
        </d:propstat>
    </d:response>
</d:multistatus>
"""

        with patch.object(client, "_request", return_value=xml_payload):
            entries = client._propfind("/")

        self.assertEqual([entry.path for entry in entries], ["/", "/demo.txt"])
        self.assertEqual(entries[1].size, 12)
        self.assertEqual(entries[1].etag, "etag-1")
        self.assertEqual(
            entries[1].last_modified,
            datetime(2015, 10, 21, 7, 28, tzinfo=timezone.utc),
        )

        with patch.object(client, "_request", return_value=b"<not-xml"):
            with self.assertRaises(NEXTCLOUD_SHARE.NextcloudShareError):
                client._propfind("/")

        with patch.object(
            NEXTCLOUD_SHARE.urllib.request,
            "urlopen",
            side_effect=NEXTCLOUD_SHARE.urllib.error.URLError("offline"),
        ):
            with self.assertRaises(NEXTCLOUD_SHARE.NextcloudShareError):
                client._request(
                    "GET",
                    "https://example.test/public.php/webdav/demo.txt",
                )

    def test_list_nextcloud_share_main_writes_json_and_handles_missing_share(self) -> None:
        fake_module = types.SimpleNamespace(
            NextcloudShareError=RuntimeError,
            NextcloudPublicShareWebDav=lambda **kwargs: types.SimpleNamespace(
                iter_files=lambda remote_dir: iter(
                    [
                        types.SimpleNamespace(
                            path="/demo.txt",
                            size=12,
                            etag="etag-1",
                            last_modified=datetime(2026, 3, 13, tzinfo=timezone.utc),
                            is_dir=False,
                        )
                    ]
                ),
                listdir=lambda remote_dir: [],
            ),
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            out_path = Path(temp_dir) / "listing.json"
            stdout = io.StringIO()
            stderr = io.StringIO()
            with patch.dict(
                sys.modules,
                {"nextcloud_share": fake_module},
                clear=False,
            ), patch.object(
                sys,
                "argv",
                [
                    "list_nextcloud_share.py",
                    "--share-url",
                    "https://example.test/s/token123",
                    "--format",
                    "json",
                    "--out",
                    str(out_path),
                ],
            ), redirect_stdout(stdout), redirect_stderr(stderr):
                exit_code = LIST_NEXTCLOUD.main()

            payload = json.loads(out_path.read_text(encoding="utf-8"))

            self.assertEqual(exit_code, 0)
            self.assertEqual(payload["file_count"], 1)
            self.assertEqual(payload["files"][0]["path"], "/demo.txt")
            self.assertIn("Listed 1 files", stdout.getvalue())
            self.assertEqual(stderr.getvalue(), "")

        stderr = io.StringIO()
        with patch.object(sys, "argv", ["list_nextcloud_share.py"]), patch.dict(
            os.environ,
            {"NEXTCLOUD_SHARE": "", "NEXTCLOUD_SHARE_PASSWORD": ""},
            clear=False,
        ), redirect_stderr(stderr):
            with patch.dict(
                sys.modules,
                {"nextcloud_share": NEXTCLOUD_SHARE},
                clear=False,
            ):
                exit_code = LIST_NEXTCLOUD.main()
        self.assertEqual(exit_code, 2)
        self.assertIn("missing NEXTCLOUD_SHARE", stderr.getvalue())

    def test_list_nextcloud_share_supports_stdout_text_mode(self) -> None:
        fake_module = types.SimpleNamespace(
            NextcloudShareError=RuntimeError,
            NextcloudPublicShareWebDav=lambda **kwargs: types.SimpleNamespace(
                iter_files=lambda remote_dir: iter(()),
                listdir=lambda remote_dir: [
                    types.SimpleNamespace(
                        path="/demo.txt",
                        size=7,
                        etag="etag-2",
                        last_modified=None,
                        is_dir=False,
                    ),
                    types.SimpleNamespace(
                        path="/folder",
                        size=None,
                        etag=None,
                        last_modified=None,
                        is_dir=True,
                    ),
                ],
            ),
        )

        stdout = io.StringIO()
        with patch.dict(
            sys.modules,
            {"nextcloud_share": fake_module},
            clear=False,
        ), patch.object(
            sys,
            "argv",
            [
                "list_nextcloud_share.py",
                "--share-url",
                "https://example.test/s/token123",
                "--no-recursive",
                "--format",
                "text",
                "--out",
                "-",
            ],
        ), redirect_stdout(stdout):
            exit_code = LIST_NEXTCLOUD.main()

        self.assertEqual(exit_code, 0)
        self.assertIn("7\t/demo.txt", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
