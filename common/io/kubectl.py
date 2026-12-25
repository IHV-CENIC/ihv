"""Run kubectl for operator commands and decode its JSON output.

Operator commands in ``k8s``, ``dev``, ``storage``, ``sensors``, ``security``, and ``map``
share this one boundary.
It builds the command line (context, request timeout, namespace), sends an optional body on
standard input, and raises one error type that carries kubectl's own message. Each caller
keeps its timeouts, resource checks, and failure policy. `contains_manifest` checks a live
object that kubectl returned against the reviewed manifest it came from.
"""

from __future__ import annotations

import base64
from collections.abc import Mapping, Sequence
import json
import subprocess
from typing import Any

from common.io import cluster_access
from common.io.subprocess_helpers import run_text_command

_pinned = False


def enable_access() -> None:
    """Pin the context on the next operator request. Leave offline modes offline."""

    global _pinned
    _pinned = True


def context_id() -> str:
    """Pin subsequent calls and identify this context without saving its configuration."""

    enable_access()
    return cluster_access.operator_access().context_id


def active_context() -> str | None:
    """Return the context fingerprint only after an operator request."""

    if not _pinned:
        return None
    return (
        cluster_access.operator_access().context_id
        if cluster_access.operator_access.cache_info().currsize
        else None
    )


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

    if _pinned:
        try:
            client = cluster_access.operator_access()
        except cluster_access.ContextError as error:
            raise SystemExit(str(error)) from None
        if context and context != client.context:
            raise ValueError("The requested context differs from the pinned context.")
        result = client.run(args, namespace, input_text, request_timeout, timeout)
        if result.returncode:
            raise KubectlError(result.returncode, result.args, result.stdout, result.stderr)
        return result.stdout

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


def decode_secret_values(
    secret: Mapping[str, Any], keys: Sequence[str], *, reference: str
) -> dict[str, str]:
    """Decode the named data keys of one Secret object that kubectl returned.

    Args:
        secret: The Secret as decoded JSON from ``kubectl get secret -o json``.
        keys: The data keys that the Secret must contain.
        reference: The Secret as ``namespace/name``, for the error message.

    Returns:
        The decoded value of each key, in the order of ``keys``.

    Raises:
        ValueError: If a key is missing, or a value is not base64-encoded UTF-8 text.
    """

    data = secret.get("data") or {}
    missing = [key for key in keys if key not in data]
    if missing:
        raise ValueError(f"Secret {reference} is missing required keys: {', '.join(missing)}")
    return {key: base64.b64decode(data[key], validate=True).decode("utf-8") for key in keys}


def secret_values(name: str, keys: Sequence[str], *, namespace: str) -> dict[str, str]:
    """Read and decode the named data keys of one Kubernetes Secret.

    The values stay in memory. They never appear in process arguments or in output.

    Args:
        name: Secret name.
        keys: The data keys that the Secret must contain.
        namespace: Namespace that holds the Secret.

    Returns:
        The decoded value of each key, in the order of ``keys``.

    Raises:
        ValueError: If a key is missing, or a value is not base64-encoded UTF-8 text.
        KubectlError: If kubectl cannot read the Secret.
    """

    secret = run_json("get", "secret", name, "-o", "json", namespace=namespace)
    return decode_secret_values(secret or {}, keys, reference=f"{namespace}/{name}")


def contains_manifest(live: object, manifest: object) -> bool:
    """Return whether a live object holds every field of a reviewed manifest.

    A mapping may hold more keys than the manifest, because Kubernetes adds default fields.
    A list must have the same length and order. Other values must have the same type and
    value, so ``True`` does not match ``1``.

    Args:
        live: The object or part of it that kubectl returned.
        manifest: The reviewed manifest, or the matching part of it.

    Returns:
        True when every field of ``manifest`` is in ``live`` with the same value.
    """

    if isinstance(manifest, dict):
        return isinstance(live, dict) and all(
            key in live and contains_manifest(live[key], value)
            for key, value in manifest.items()
        )
    if isinstance(manifest, list):
        return (
            isinstance(live, list)
            and len(live) == len(manifest)
            and all(
                contains_manifest(live_item, manifest_item)
                for live_item, manifest_item in zip(live, manifest, strict=True)
            )
        )
    return type(live) is type(manifest) and live == manifest


__all__ = [
    "KubectlError",
    "apply_manifest",
    "contains_manifest",
    "decode_secret_values",
    "run",
    "run_json",
    "secret_values",
]
