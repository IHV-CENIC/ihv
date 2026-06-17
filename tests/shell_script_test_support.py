"""Shared shell-script test helpers for executable command doubles."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import os
import subprocess
import textwrap
from pathlib import Path


def write_executable(path: Path, content: str) -> None:
    """Write one executable shell test double to disk."""
    path.write_text(content, encoding="utf-8")
    path.chmod(0o755)


def copy_executable(src: Path, dest: Path) -> None:
    """Copy one checked-in shell script into a temp location with execute permissions."""
    dest.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    dest.chmod(0o755)


def read_lines(path: Path) -> list[str]:
    """Return a UTF-8 text file split into lines."""
    return path.read_text(encoding="utf-8").splitlines()


def write_arg_logger_executable(path: Path, log_env_var: str) -> None:
    """Write a command double that appends its argv string to a log path env var."""
    write_executable(
        path,
        "#!/bin/bash\n"
        "set -euo pipefail\n"
        f'printf \'%s\\n\' "$*" >>"${{{log_env_var}}}"\n',
    )


def write_fake_aws_recursive_s3_cp(path: Path) -> None:
    """Write an AWS CLI fake that mirrors recursive S3 uploads under ``FAKE_S3_ROOT``."""
    write_executable(
        path,
        textwrap.dedent(
            """\
            #!/usr/bin/env python3
            import os
            import shutil
            import sys
            from pathlib import Path

            args = sys.argv[1:]
            if args[:1] == ["--endpoint-url"]:
                args = args[2:]
            if args[:3] != ["s3", "cp", "--recursive"]:
                print(f"unhandled aws args: {args}", file=sys.stderr)
                raise SystemExit(1)

            src = Path(args[3])
            dest = args[4]
            if not dest.startswith("s3://"):
                print(f"unexpected destination: {dest}", file=sys.stderr)
                raise SystemExit(1)

            bucket_and_key = dest[5:].rstrip("/")
            bucket, key = bucket_and_key.split("/", 1)
            target = Path(os.environ["FAKE_S3_ROOT"]) / bucket / key
            target.mkdir(parents=True, exist_ok=True)

            for entry in src.rglob("*"):
                rel = entry.relative_to(src)
                out = target / rel
                if entry.is_dir():
                    out.mkdir(parents=True, exist_ok=True)
                else:
                    out.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(entry, out)
            raise SystemExit(0)
            """
        ),
    )


@dataclass(frozen=True)
class FakeS3FailureLogHarness:
    """Shared fake S3 paths and environment for failure-log persistence tests."""

    fake_bin: Path
    fake_s3_root: Path
    env: dict[str, str]

    def persisted_log_root(
        self,
        resource_kind: str,
        namespace: str,
        resource_name: str,
    ) -> Path:
        """Return the fake S3 prefix where one resource's failure logs are persisted."""
        return (
            self.fake_s3_root
            / self.env["LOG_S3_BUCKET"]
            / self.env["LOG_S3_PREFIX"]
            / resource_kind
            / namespace
            / resource_name
        )


def setup_fake_s3_failure_log_harness(
    tmp_path: Path,
    *,
    base_env: Mapping[str, str] | None = None,
) -> FakeS3FailureLogHarness:
    """Stage the shared fake S3 upload environment used by failure-log shell tests."""
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    fake_s3_root = tmp_path / "fake-s3"
    fake_s3_root.mkdir()
    write_fake_aws_recursive_s3_cp(fake_bin / "aws")

    env = dict(os.environ if base_env is None else base_env)
    env.update(
        {
            "FAKE_S3_ROOT": str(fake_s3_root),
            "LOG_S3_BUCKET": "ihv-cenic",
            "LOG_S3_PREFIX": "_logs",
            "LOG_S3_ENDPOINT_URL": "https://s3.example.invalid",
            "PATH": f"{fake_bin}:{env.get('PATH', '')}",
        }
    )
    return FakeS3FailureLogHarness(fake_bin=fake_bin, fake_s3_root=fake_s3_root, env=env)


def run_shell(
    script: str,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run one short shell snippet in a clean bash subprocess."""
    return subprocess.run(
        ["/bin/bash", "--noprofile", "--norc", "-lc", script],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
