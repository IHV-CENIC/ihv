"""Run kubectl for operator commands and decode its JSON output.

Operator commands in ``k8s``, ``dev``, ``storage``, and ``sensors`` share this one boundary.
It builds the command line (context, request timeout, namespace), sends an optional body on
standard input, and raises one error type that carries kubectl's own message. Each caller
keeps its timeouts, resource checks, and failure policy.

``k8s.jobs.kubectl_job_commands`` stays separate because its callers read the exit status
themselves.
"""

from __future__ import annotations

import json
import subprocess
from typing import Any

from common.io.subprocess_helpers import run_text_command


class KubectlError(subprocess.CalledProcessError):
    """A kubectl command that exited with an error.

    It keeps ``returncode``, ``cmd``, ``stdout``, and ``stderr`` from
    ``subprocess.CalledProcessError``. The message ends with the last line that kubectl wrote
    to standard error, so a traceback shows the cause.
    """

    def __str__(self) -> str:
        lines = (self.stderr or "").strip().splitlines()
        return f"{super().__str__()} {lines[-1] if lines else 'kubectl wrote no error text.'}"


def run(
    *args: str,
    namespace: str | None = None,
    context: str | None = None,
    request_timeout: int | None = None,
    timeout: float | None = None,
    input_text: str | None = None,
) -> str:
    """Run one kubectl command and return its standard output.

    Args:
        *args: kubectl arguments after the global options, for example ``"get", "job", name``.
        namespace: Namespace passed with ``-n``. ``None`` leaves the namespace to ``args`` or
            to the kubeconfig.
        context: kubeconfig context passed with ``--context``.
        request_timeout: Seconds for ``--request-timeout``, the limit of each API request.
        timeout: Seconds before the kubectl process is stopped.
        input_text: Text sent on standard input, for example a manifest for ``-f -``.

    Returns:
        Standard output as UTF-8 text.

    Raises:
        KubectlError: If kubectl exits with an error.
        subprocess.TimeoutExpired: If kubectl runs longer than ``timeout``.
        OSError: If kubectl cannot start.
    """

    command = ["kubectl"]
    if context is not None:
        command += ["--context", context]
    if request_timeout is not None:
        command.append(f"--request-timeout={request_timeout}s")
    if namespace is not None:
        command += ["-n", namespace]
    command += args
    result = run_text_command(command, input_text=input_text, timeout=timeout)
    if result.returncode:
        raise KubectlError(result.returncode, command, result.stdout, result.stderr)
    return result.stdout


def run_json(
    *args: str,
    namespace: str | None = None,
    context: str | None = None,
    request_timeout: int | None = None,
    timeout: float | None = None,
    body: Any = None,
) -> Any:
    """Run one kubectl command and decode its JSON output.

    Args:
        *args: kubectl arguments. Include ``-o json`` when the verb needs it.
        namespace: Namespace passed with ``-n``.
        context: kubeconfig context passed with ``--context``.
        request_timeout: Seconds for ``--request-timeout``.
        timeout: Seconds before the kubectl process is stopped.
        body: JSON value sent on standard input, for example a Job for ``create -f -``.

    Returns:
        The decoded value, or ``None`` when kubectl writes no output, for example a
        ``--ignore-not-found`` read of an absent resource.

    Raises:
        KubectlError: If kubectl exits with an error.
        json.JSONDecodeError: If the output is not JSON.
        subprocess.TimeoutExpired: If kubectl runs longer than ``timeout``.
        OSError: If kubectl cannot start.
    """

    output = run(
        *args,
        namespace=namespace,
        context=context,
        request_timeout=request_timeout,
        timeout=timeout,
        input_text=None if body is None else json.dumps(body),
    )
    return json.loads(output) if output.strip() else None


def apply_manifest(manifest: str) -> str:
    """Apply one rendered manifest from standard input, never from the command line.

    A manifest can hold Secret data, so it must not appear in process arguments.

    Args:
        manifest: Complete Kubernetes YAML or JSON.

    Returns:
        The kubectl report of each applied resource.

    Raises:
        KubectlError: If kubectl exits with an error.
    """

    return run("apply", "-f", "-", input_text=manifest)


__all__ = ["KubectlError", "apply_manifest", "run", "run_json"]
