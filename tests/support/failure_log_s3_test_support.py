"""Shared fake S3 helpers for Kubernetes failure-log persistence tests.

Shell tests use the AWS CLI fakes. Tests that run the real SigV4 upload end to end use
``recording_s3_puts``, an HTTP endpoint that keeps each signed PUT body.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
import textwrap
from pathlib import Path

from tests.support.http_server_support import serving
from tests.support.shell_script_test_support import write_executable


def write_fake_aws_recursive_s3_cp(path: Path) -> None:
    """Write an AWS CLI fake that mirrors recursive S3 uploads under ``FAKE_S3_ROOT``.

    Args:
        path: Destination executable path for the fake ``aws`` command.
    """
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
    """Fake S3 upload harness for failure-log persistence tests.

    Attributes:
        fake_bin: Directory prepended to ``PATH`` for command doubles.
        fake_s3_root: Local root where fake recursive S3 uploads are mirrored.
        env: Environment with fake S3 credentials, endpoint, bucket, prefix, and ``PATH``.
    """

    fake_bin: Path
    fake_s3_root: Path
    env: dict[str, str]

    def persisted_log_root(
        self,
        resource_kind: str,
        namespace: str,
        resource_name: str,
    ) -> Path:
        """Return the fake S3 prefix where one resource's failure logs are persisted.

        Args:
            resource_kind: Kubernetes resource type segment in the fake S3 prefix.
            namespace: Kubernetes namespace segment in the fake S3 prefix.
            resource_name: Resource name segment in the fake S3 prefix.

        Returns:
            Directory path that represents the resource's fake S3 prefix.
        """
        return (
            self.fake_s3_root
            / self.env["LOG_S3_BUCKET"]
            / self.env["LOG_S3_PREFIX"]
            / resource_kind
            / namespace
            / resource_name
        )

    def single_persisted_bundle(
        self,
        resource_kind: str,
        namespace: str,
        resource_name: str,
    ) -> Path:
        """Return the only persisted bundle for one resource.

        Args:
            resource_kind: Kubernetes resource type segment in the fake S3 prefix.
            namespace: Kubernetes namespace segment in the fake S3 prefix.
            resource_name: Resource name segment in the fake S3 prefix.

        Returns:
            The single timestamped bundle directory below the resource prefix.

        Raises:
            AssertionError: If the test wrote zero or multiple bundles.
        """
        persisted_root = self.persisted_log_root(resource_kind, namespace, resource_name)
        bundles = list(persisted_root.iterdir())
        assert len(bundles) == 1
        return bundles[0]

    def assert_bundle_contains(
        self,
        bundle_dir: Path,
        expected_contents: Mapping[str, str],
    ) -> None:
        """Assert that files in a persisted bundle contain expected text.

        Args:
            bundle_dir: Timestamped fake S3 bundle directory.
            expected_contents: Mapping of bundle-relative file paths to text snippets.
        """
        for relative_path, expected_text in expected_contents.items():
            assert expected_text in (bundle_dir / relative_path).read_text(encoding="utf-8")

    def persisted_s3_uri_prefix(
        self,
        resource_kind: str,
        namespace: str,
        resource_name: str,
    ) -> str:
        """Return the expected persisted S3 URI prefix for one resource.

        Args:
            resource_kind: Kubernetes resource type segment in the fake S3 prefix.
            namespace: Kubernetes namespace segment in the fake S3 prefix.
            resource_name: Resource name segment in the fake S3 prefix.

        Returns:
            Prefix printed by the persistence helpers after a successful upload.
        """
        return (
            f"s3://{self.env['LOG_S3_BUCKET']}/{self.env['LOG_S3_PREFIX']}/"
            f"{resource_kind}/{namespace}/{resource_name}/"
        )

    def assert_persisted_uri_reported(
        self,
        stderr: str,
        resource_kind: str,
        namespace: str,
        resource_name: str,
    ) -> None:
        """Assert that command stderr reported the expected persisted S3 URI.

        Args:
            stderr: Captured command stderr.
            resource_kind: Kubernetes resource type segment in the fake S3 prefix.
            namespace: Kubernetes namespace segment in the fake S3 prefix.
            resource_name: Resource name segment in the fake S3 prefix.
        """
        assert self.persisted_s3_uri_prefix(resource_kind, namespace, resource_name) in stderr


def setup_fake_s3_failure_log_harness(
    tmp_path: Path,
    *,
    base_env: Mapping[str, str] | None = None,
) -> FakeS3FailureLogHarness:
    """Stage fake S3 upload commands and environment for failure-log shell tests.

    Args:
        tmp_path: Pytest temporary directory used for command doubles and fake S3 output.
        base_env: Optional starting environment. Defaults to the current process environment.

    Returns:
        Harness with fake command path, fake S3 root, and environment variables.
    """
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


@contextmanager
def recording_s3_puts() -> Iterator[tuple[str, dict[str, bytes]]]:
    """Serve a fake S3 endpoint that keeps the body of each signed PUT.

    The real upload transport can point at it. Each PUT must carry an AWS Signature Version 4
    ``Authorization`` header, and the server answers 200 with an empty body.

    Yields:
        The endpoint URL and a dictionary from request path to the uploaded bytes.
    """

    uploads: dict[str, bytes] = {}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def do_PUT(self):
            assert self.headers.get("Authorization", "").startswith("AWS4-HMAC-SHA256 ")
            uploads[self.path] = self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(200)
            self.send_header("Content-Length", "0")
            self.end_headers()

    with serving(ThreadingHTTPServer(("127.0.0.1", 0), Handler)) as server:
        yield f"http://127.0.0.1:{server.server_port}", uploads
