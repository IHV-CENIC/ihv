"""Validate, read, write, and emit JSON values for repo-level scripts."""

from __future__ import annotations

import hashlib
import json
import sys
from collections.abc import Callable, Mapping
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, TypeVar


ReportT = TypeVar("ReportT")
JsonContainerT = TypeVar("JsonContainerT", dict[str, Any], list[Any])


def canonical_json_bytes(value: Any) -> bytes:
    """Encode finite JSON with sorted keys and compact separators as UTF-8 bytes.

    This byte layout binds persisted plans, source selections and admission files.
    Keep ordinary report formatting and permissive JSON encoding at their callers.

    Args:
        value: JSON-serializable value whose complete content identifies an artifact.

    Returns:
        Deterministic bytes with the standard encoder's ASCII escaping and number format.

    Raises:
        TypeError: If the value cannot be encoded or its object keys cannot be sorted.
        ValueError: If the value contains non-finite numbers or circular references.
    """
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def mapping_or_empty(value: object) -> Mapping[str, Any]:
    """Return a mapping value or an empty mapping for another decoded shape.

    Args:
        value: Decoded JSON, report, provider, or Kubernetes value expected to be a mapping.

    Returns:
        The original mapping without copying it, or an empty mapping when ``value`` has another
        shape.
    """

    return value if isinstance(value, Mapping) else {}


def clone_json_object(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Return a detached object through JSON serialization and decoding.

    This clone enforces the same JSON-safe value contract as a persisted report instead of
    preserving arbitrary Python objects.

    Args:
        payload: Object-shaped JSON-compatible value to clone.

    Returns:
        Detached mutable object containing decoded JSON values.

    Raises:
        TypeError: If ``payload`` contains a value that JSON cannot serialize.
    """

    return json.loads(json.dumps(payload))


def required_json_text(
    value: object,
    name: str,
    *,
    error_message: str | None = None,
) -> str:
    """Return one required non-empty string from a decoded JSON value.

    Args:
        value: Decoded value to validate.
        name: JSON field name used in validation errors.
        error_message: Optional caller-specific validation diagnostic.

    Returns:
        The stripped non-empty string.

    Raises:
        ValueError: If ``value`` is not a string or contains only whitespace.
    """

    if not isinstance(value, str) or not value.strip():
        raise ValueError(
            error_message
            if error_message is not None
            else f"{name} must be a non-empty string"
        )
    return value.strip()


def required_json_container(
    value: object,
    name: str,
    container_type: type[JsonContainerT],
    *,
    error_message: str | None = None,
) -> JsonContainerT:
    """Return one decoded JSON value with the required container shape.

    Args:
        value: Decoded value to validate.
        name: JSON field name used in the default validation error.
        container_type: Required ``dict`` or ``list`` runtime type.
        error_message: Optional caller-specific validation diagnostic.

    Returns:
        The original object- or list-shaped value.

    Raises:
        TypeError: If ``container_type`` is neither ``dict`` nor ``list``.
        ValueError: If ``value`` does not have the requested container shape.
    """

    if container_type is dict:
        shape_description = "an object"
    elif container_type is list:
        shape_description = "a list"
    else:
        raise TypeError("container_type must be dict or list")
    if not isinstance(value, container_type):
        raise ValueError(
            error_message
            if error_message is not None
            else f"{name} must be {shape_description}"
        )
    return value


def load_json_object(path: Path, *, error_message: str | None = None) -> dict[str, Any]:
    """Load an object-shaped JSON file from disk.

    Args:
        path: JSON file path to read.
        error_message: Optional diagnostic for a decoded value that is not an object.

    Returns:
        The parsed JSON payload.

    Raises:
        ValueError: If the JSON payload is not an object.
    """
    return required_json_container(
        json.loads(path.read_text(encoding="utf-8")),
        "payload",
        dict,
        error_message=(
            f"Expected object JSON in {path}" if error_message is None else error_message
        ),
    )


def load_json_object_if_exists(path: Path) -> dict[str, Any] | None:
    """Load one object-shaped JSON file when it exists on disk."""
    if not path.exists():
        return None
    return load_json_object(path)


def load_json_object_or_empty(path: Path) -> dict[str, Any]:
    """Load one optional object-shaped JSON file, treating any failure as no data.

    A missing or unreadable file, invalid JSON, and a decoded value that is not an object each
    return an empty object. Callers decide whether empty data means a first run, a cache miss,
    or a failed check.

    Args:
        path: JSON file path to read.

    Returns:
        The parsed object, or an empty object when the read or the validation fails.
    """
    try:
        return load_json_object(path)
    except (OSError, ValueError):
        return {}


def load_json_records(directory: Path) -> list[dict[str, Any]]:
    """Load object-shaped JSON files from one directory in stable filename order."""
    if not directory.exists():
        return []
    return [load_json_object(path) for path in sorted(directory.glob("*.json"))]


def write_json(
    path: Path,
    payload: Any,
    *,
    create_parents: bool = False,
    ensure_ascii: bool = True,
    sort_keys: bool = False,
    compact: bool = False,
) -> None:
    """Write one JSON payload to disk with the repo's canonical formatting.

    Args:
        path: Destination JSON document location.
        payload: JSON-serializable content to persist.
        create_parents: Create missing parent directories before writing.
        ensure_ascii: Escape non-ASCII characters when ``True``.
        sort_keys: Serialize object keys in stable lexical order.
        compact: Omit insignificant JSON whitespace instead of using two-space indentation.

    Raises:
        OSError: If a parent directory or the destination file cannot be written.
        TypeError: If ``payload`` contains a value that JSON cannot serialize.

    Side Effects:
        Optionally creates parent directories and writes one newline-terminated UTF-8 file.
    """
    if create_parents:
        path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            payload,
            ensure_ascii=ensure_ascii,
            indent=None if compact else 2,
            separators=(",", ":") if compact else None,
            sort_keys=sort_keys,
        )
        + "\n",
        encoding="utf-8",
    )


def emit_json_report(
    payload: Any,
    *,
    output_path: Path | None = None,
    create_parents: bool = True,
    sort_keys: bool = True,
) -> None:
    """Persist and print one canonical operator report.

    Args:
        payload: JSON-serializable report to emit.
        output_path: Optional durable report path.
        create_parents: Create missing parent directories before writing an output artifact.
        sort_keys: Order object keys lexically in both the artifact and standard output.

    Raises:
        OSError: If the report path cannot be created or written.
        TypeError: If the report contains a value that JSON cannot serialize.

    Side Effects:
        Writes a newline-terminated JSON artifact when ``output_path`` is provided and prints
        the same two-space-indented report to standard output. Key ordering and parent creation
        are caller-selectable so existing command contracts remain explicit.
    """

    if output_path is not None:
        write_json(
            output_path,
            payload,
            create_parents=create_parents,
            sort_keys=sort_keys,
        )
    print(json.dumps(payload, indent=2, sort_keys=sort_keys))


def run_json_report_command(
    operation: Callable[[], ReportT],
    *,
    output_path: Path | None,
    failure_prefix: str,
    handled_errors: tuple[type[Exception], ...] = (OSError, ValueError),
    exit_code: Callable[[ReportT], int] | None = None,
) -> int:
    """Run one report operation with canonical failure and emission behavior.

    Args:
        operation: Deferred command-specific report collection.
        output_path: Optional durable report path passed to :func:`emit_json_report`.
        failure_prefix: Operator-facing context placed before an expected failure.
        handled_errors: Exception types rendered to standard error as command failures.
        exit_code: Optional post-emission status selector. Successful commands default to zero.

    Returns:
        One for a handled operation failure. Otherwise, the selected post-emission status or
        zero when no selector is provided.

    Raises:
        OSError: If persisting a successfully collected report fails.
        TypeError: If a successfully collected report is not JSON serializable.

    Examples:
        >>> run_json_report_command(
        ...     lambda: {"status": "ready"},
        ...     output_path=None,
        ...     failure_prefix="Audit failed",
        ... )
        {
          "status": "ready"
        }
        0
    """

    try:
        report = operation()
    except handled_errors as error:
        print(f"{failure_prefix}: {error}", file=sys.stderr)
        return 1
    emit_json_report(report, output_path=output_path)
    return exit_code(report) if exit_code is not None else 0


def write_json_object_atomically(
    path: Path,
    payload: Mapping[str, Any],
    *,
    parent_mode: int | None = None,
    file_mode: int | None = None,
    sort_keys: bool = True,
) -> None:
    """Atomically replace an object-shaped JSON document, with stable key order by default.

    Args:
        path: Destination JSON document location.
        payload: Object-shaped content to persist.
        parent_mode: Optional permissions applied to the destination directory.
        file_mode: Optional permissions applied before the temporary file becomes visible.
        sort_keys: Order object keys lexically. ``False`` keeps the payload's key order.

    Side Effects:
        Creates missing parent directories and replaces ``path`` through a unique temporary
        file in the same directory.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    if parent_mode is not None:
        path.parent.chmod(parent_mode)
    with NamedTemporaryFile(
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
        delete=False,
    ) as temporary_file:
        temporary = Path(temporary_file.name)
    try:
        write_json(temporary, payload, sort_keys=sort_keys)
        if file_mode is not None:
            temporary.chmod(file_mode)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


class PlanRefused(Exception):
    """A plan file that an apply step refuses: not approved, or not a plan of its command."""


def read_approved_plan(plan_file: Path, approve: str | None) -> tuple[Any, str]:
    """Return the JSON value of a plan file and its SHA-256 sum, after our approval check.

    A plan step prints the sum of the plan that it writes, and we approve that sum. An apply
    step gives it as ``--approve``, so a plan that changed after our review is refused. The
    caller then checks the form of the plan.

    Args:
        plan_file: The saved plan.
        approve: The sum that we approved, or ``None`` when no sum was given.

    Returns:
        The JSON value of the file and its lowercase SHA-256 sum.

    Raises:
        OSError: If the file cannot be read.
        PlanRefused: If the sum of the file is not ``approve``.
        ValueError: If the file is not JSON.
    """

    data = plan_file.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != approve:
        raise PlanRefused(
            f"--approve is not the SHA-256 sum of {plan_file}. Read the plan, get our "
            "approval, and pass the sum that the plan step printed."
        )
    return json.loads(data), digest
