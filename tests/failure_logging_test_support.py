"""Shared test helpers for Kubernetes failure-log wrapper coverage.

This module owns the failure-log-specific command doubles, harnesses, and expectations used
by tests for the shell, rclone, and Python wrapper families. Generic executable helpers remain
in ``shell_script_test_support``. Harness environments are intentionally composable so tests
can layer alert, persistence, and upload command doubles without repeating environment setup.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import os
import textwrap
from pathlib import Path

from shell_script_test_support import read_lines, write_arg_logger_executable, write_executable


def wrapped_command_failure_alert_args(
    resource_type: str,
    resource_name: str,
    namespace: str,
    exit_code: int,
) -> list[str]:
    """Return the standard alert helper argv for a failed wrapped command.

    Wrapper tests use this expectation when fake alert helpers record one command-line
    argument per line. Details-file arguments are intentionally left to each wrapper test
    because Python, rclone, and shell wrappers produce different evidence files.

    Args:
        resource_type: Kubernetes resource type passed to the alert helper.
        resource_name: Kubernetes resource name passed to the alert helper.
        namespace: Kubernetes namespace passed to the alert helper.
        exit_code: Wrapped command exit status included in the failure reason.

    Returns:
        Alert helper arguments through ``--exit-code`` in stable order.
    """
    exit_code_text = str(exit_code)
    return [
        resource_type,
        resource_name,
        namespace,
        "--reason",
        f"wrapped command failed with exit code {exit_code_text}",
        "--exit-code",
        exit_code_text,
    ]


def write_python_arg_logger_executable(
    path: Path,
    log_env_var: str,
    *,
    separator: str = "\n",
) -> None:
    """Write a Python command double that records argv to a log file.

    Args:
        path: Destination executable path.
        log_env_var: Environment variable whose value points at the log file.
        separator: String inserted between recorded arguments.
    """
    write_executable(
        path,
        textwrap.dedent(
            f"""\
            #!/usr/bin/env python3
            import os
            import sys
            from pathlib import Path

            Path(os.environ[{log_env_var!r}]).write_text(
                {separator!r}.join(sys.argv[1:]) + "\\n",
                encoding="utf-8",
            )
            """
        ),
    )


@dataclass(frozen=True)
class LoggedCommandHarness:
    """Generated command double plus the log and environment needed to invoke it.

    Wrapper tests use this harness when a fake helper should record its argv into a known
    file. The harness keeps the executable path, log path, and required environment variable
    together so call sites can add only the wrapper-specific environment values. ``env_with``
    returns a fresh environment mapping, which lets tests pass one harness environment as the
    base for another without mutating either setup.

    Attributes:
        executable: Path to the generated command double.
        log: File where the command double records its argv.
        env: Environment containing the command double's log variable.
    """

    executable: Path
    log: Path
    env: dict[str, str]

    def env_with(self, **overrides: object) -> dict[str, str]:
        """Return this harness environment with stringified overrides applied.

        Args:
            **overrides: Environment variables to add or replace. Values are converted with
                ``str()`` so tests can pass ``Path`` objects directly.

        Returns:
            Copy of ``env`` with the supplied overrides applied.
        """

        env = dict(self.env)
        env.update({key: str(value) for key, value in overrides.items()})
        return env

    def recorded_args(self) -> list[str]:
        """Return the command-line arguments recorded by the command double.

        Returns:
            Recorded argv split into lines using the command double's configured separator.

        Raises:
            FileNotFoundError: If the command double has not created its log file.
        """

        return read_lines(self.log)


def setup_python_arg_logger_harness(
    tmp_path: Path,
    *,
    executable_name: str,
    log_name: str,
    log_env_var: str,
    base_env: Mapping[str, str] | None = None,
    separator: str = "\n",
) -> LoggedCommandHarness:
    """Stage a Python argv-logging command double and matching environment.

    The generated command writes one argument per line by default, matching the Python-native
    helper and SMTP alert assertions that inspect positional arguments independently.

    Args:
        tmp_path: Pytest temporary directory used for the executable and log.
        executable_name: Filename for the generated command double.
        log_name: Filename for the command double's argv log.
        log_env_var: Environment variable that points the command double at ``log``.
        base_env: Optional starting environment. Defaults to the current process environment.
        separator: String inserted between recorded arguments.

    Returns:
        Harness with executable, log, and environment ready for subprocess tests.
    """

    executable = tmp_path / executable_name
    log = tmp_path / log_name
    write_python_arg_logger_executable(executable, log_env_var, separator=separator)
    env = dict(os.environ if base_env is None else base_env)
    env[log_env_var] = str(log)
    return LoggedCommandHarness(executable=executable, log=log, env=env)


def setup_shell_arg_logger_harness(
    tmp_path: Path,
    *,
    executable_path: Path,
    log_name: str,
    log_env_var: str,
    base_env: Mapping[str, str] | None = None,
    prepend_executable_dir_to_path: bool = False,
) -> LoggedCommandHarness:
    """Stage a shell argv-logging command double and matching environment.

    The generated command appends one shell-joined argv line per invocation, matching wrappers
    that execute shell helpers with the final command string shape. When a wrapper resolves the
    fake through ``PATH`` instead of an explicit helper variable, callers can prepend the
    executable directory here instead of repeating fake-bin setup in each test.

    Args:
        tmp_path: Pytest temporary directory used for the argv log.
        executable_path: Destination path for the generated shell command double.
        log_name: Filename for the command double's argv log.
        log_env_var: Environment variable that points the command double at ``log``.
        base_env: Optional starting environment. Defaults to the current process environment.
        prepend_executable_dir_to_path: Whether to prepend ``executable_path.parent`` to
            ``PATH`` in the returned environment.

    Returns:
        Harness with executable, log, and environment ready for subprocess tests.

    Examples:
        Stage a ``PATH``-discovered command double the same way rclone wrapper tests do::

            harness = setup_shell_arg_logger_harness(
                tmp_path,
                executable_path=tmp_path / "bin" / "rclone",
                log_name="rclone.log",
                log_env_var="RCLONE_LOG",
                prepend_executable_dir_to_path=True,
            )
    """

    log = tmp_path / log_name
    executable_path.parent.mkdir(parents=True, exist_ok=True)
    write_arg_logger_executable(executable_path, log_env_var)
    env = dict(os.environ if base_env is None else base_env)
    env[log_env_var] = str(log)
    if prepend_executable_dir_to_path:
        env["PATH"] = f"{executable_path.parent}:{env.get('PATH', '')}"
    return LoggedCommandHarness(executable=executable_path, log=log, env=env)


def setup_wrapped_command_alert_harness(
    tmp_path: Path,
    *,
    base_env: Mapping[str, str] | None = None,
) -> LoggedCommandHarness:
    """Stage a fake SMTP alert helper and matching wrapper environment.

    The returned harness is the same logged-command shape used by the persistence helpers, with
    ``FAILURE_ALERT_HELPER`` prewired to the generated command double. Tests can pass its
    environment as ``base_env`` when staging the wrapper's persistence command so both helpers
    are available to the same subprocess invocation.

    Args:
        tmp_path: Pytest temporary directory used for the fake helper and log.
        base_env: Optional starting environment. Defaults to the current process environment.

    Returns:
        Logged-command harness whose environment contains ``ALERT_LOG`` and
        ``FAILURE_ALERT_HELPER`` for wrapped-command alert assertions.
    """

    harness = setup_python_arg_logger_harness(
        tmp_path,
        executable_name="alert-helper.py",
        log_name="alert.log",
        log_env_var="ALERT_LOG",
        base_env=base_env,
    )
    return LoggedCommandHarness(
        executable=harness.executable,
        log=harness.log,
        env=harness.env_with(FAILURE_ALERT_HELPER=harness.executable),
    )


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


def write_job_failure_log_kubectl_fake(
    path: Path,
    *,
    namespace: str = "demo-ns",
    job_name: str = "demo-job",
    pod_name: str = "demo-pod",
    pod_status: str = "Running",
    job_failed: bool = False,
    wait_fails: bool = False,
) -> None:
    """Write a ``kubectl`` fake for job failure-log persistence tests.

    The fake handles the command shapes used by ``check_job.sh``, ``wait_job.sh``, and
    ``persist_k8s_failure_logs.sh``: job status lookup, waits, pod listing, job/pod
    describe output, and current/previous logs.

    Args:
        path: Destination executable path.
        namespace: Namespace accepted after ``kubectl -n``.
        job_name: Job name returned and inspected by the fake.
        pod_name: Pod name returned by selector queries.
        pod_status: Status shown in ``kubectl get pods`` output.
        job_failed: Whether job status JSONPath queries report a failed job.
        wait_fails: Whether ``kubectl wait`` exits nonzero.
    """
    write_executable(
        path,
        textwrap.dedent(
            f"""\
            #!/usr/bin/env python3
            import sys

            NAMESPACE = {namespace!r}
            JOB_NAME = {job_name!r}
            POD_NAME = {pod_name!r}
            POD_STATUS = {pod_status!r}
            JOB_FAILED = {job_failed!r}
            WAIT_FAILS = {wait_fails!r}

            args = sys.argv[1:]
            if args[:2] == ["-n", NAMESPACE]:
                args = args[2:]

            job_resource = "job/" + JOB_NAME
            pod_resource = "pod/" + POD_NAME
            job_selector = "job-name=" + JOB_NAME

            if args and args[0] == "wait":
                if WAIT_FAILS:
                    print("timed out waiting for job", file=sys.stderr)
                    raise SystemExit(1)
                raise SystemExit(0)

            if args[:1] == ["get"] and args[1:2] == [job_resource] and "-o" not in args:
                raise SystemExit(0)

            if args[:3] == ["get", job_resource, "-o"]:
                expr = args[3]
                if expr == "jsonpath={{.status.succeeded}}":
                    print("0" if JOB_FAILED else "1")
                elif expr == "jsonpath={{.status.failed}}":
                    print("1" if JOB_FAILED else "0")
                elif expr == "jsonpath={{.status.active}}":
                    print("0")
                else:
                    print("unhandled jsonpath: " + expr, file=sys.stderr)
                    raise SystemExit(1)
                raise SystemExit(0)

            if args[:2] == ["describe", job_resource]:
                print("job describe output")
                raise SystemExit(0)

            if args[:4] == ["get", "pods", "-l", job_selector]:
                if any(part.startswith("jsonpath=") for part in args):
                    print(POD_NAME)
                else:
                    print("NAME STATUS")
                    print(POD_NAME + " " + POD_STATUS)
                raise SystemExit(0)

            if args[:3] == ["logs", "-l", job_selector]:
                print("job logs output")
                raise SystemExit(0)

            if args[:2] == ["describe", pod_resource]:
                print("pod describe output")
                raise SystemExit(0)

            if args[:2] == ["logs", pod_resource]:
                if "--previous" in args:
                    print("previous pod logs output")
                else:
                    print("pod logs output")
                raise SystemExit(0)

            print("unhandled kubectl args: " + repr(args), file=sys.stderr)
            raise SystemExit(1)
            """
        ),
    )
