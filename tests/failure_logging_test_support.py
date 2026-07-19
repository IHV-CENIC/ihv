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
from pathlib import Path

from shell_script_test_support import read_lines, write_arg_logger_executable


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
        "--status",
        "failing",
        "--exit-code",
        exit_code_text,
    ]


def wrapped_command_ok_alert_args(
    resource_type: str,
    resource_name: str,
    namespace: str,
) -> list[str]:
    """Return the standard alert helper argv for a successful wrapped command."""

    return [
        resource_type,
        resource_name,
        namespace,
        "--reason",
        "wrapped command succeeded",
        "--status",
        "ok",
        "--exit-code",
        "0",
    ]


def alert_module_call(args: list[str]) -> str:
    """Return the canonical Python module command with the supplied alert arguments."""

    return " ".join(["-m", "scripts.send_k8s_failure_alert", *args])


def wrapped_command_failure_log_args(
    resource_type: str,
    resource_name: str,
    namespace: str,
    exit_code: int,
) -> list[str]:
    """Return the standard persistence helper argv for a failed wrapped command.

    Args:
        resource_type: Kubernetes resource type passed to the log persistence helper.
        resource_name: Kubernetes resource name passed to the log persistence helper.
        namespace: Kubernetes namespace passed to the log persistence helper.
        exit_code: Wrapped command exit status included in the failure reason.

    Returns:
        Persistence helper arguments through ``--tail`` in stable order.
    """
    return [
        resource_type,
        resource_name,
        namespace,
        "--reason",
        f"wrapped command failed with exit code {exit_code}",
        "--tail",
        "2000",
    ]


def wrapped_command_failure_log_shell_args(
    resource_type: str,
    resource_name: str,
    namespace: str,
    exit_code: int,
) -> str:
    """Return shell-logger text for standard wrapped-command persistence helper argv.

    Args:
        resource_type: Kubernetes resource type passed to the log persistence helper.
        resource_name: Kubernetes resource name passed to the log persistence helper.
        namespace: Kubernetes namespace passed to the log persistence helper.
        exit_code: Wrapped command exit status included in the failure reason.

    Returns:
        Single line recorded by the shell argv logger.
    """
    return " ".join(
        wrapped_command_failure_log_args(
            resource_type,
            resource_name,
            namespace,
            exit_code,
        )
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


def setup_alert_module_python_harness(
    tmp_path: Path,
    *,
    base_env: Mapping[str, str] | None = None,
) -> LoggedCommandHarness:
    """Stage a fake Python binary that records the canonical alert module invocation.

    The fake replaces ``python3`` through ``PATH`` only in shell-wrapper tests. Production
    wrappers still invoke ``scripts.send_k8s_failure_alert`` directly, so test setup cannot
    exercise a retired helper-path override.

    Args:
        tmp_path: Pytest temporary directory used for the fake helper and log.
        base_env: Optional starting environment. Defaults to the current process environment.

    Returns:
        Logged-command harness whose environment contains ``ALERT_MODULE_LOG`` and a
        ``PATH`` that resolves the fake Python binary first.
    """

    return setup_shell_arg_logger_harness(
        tmp_path,
        executable_path=tmp_path / "bin" / "python3",
        log_name="alert-module.log",
        log_env_var="ALERT_MODULE_LOG",
        base_env=base_env,
        prepend_executable_dir_to_path=True,
    )
