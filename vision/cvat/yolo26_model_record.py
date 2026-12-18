"""Own the ``model.json`` record staged beside each CVAT YOLO26 checkpoint.

The provenance writer builds this record. The YOLO26 detector shim checks it before it
loads a checkpoint, and the semantic launcher checks it before it starts a detector.
This module holds the field names and the checks that need no checkpoint bytes. It
imports only the standard library, so both runtime images stage it with no other
repository code.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

MODEL_FAMILY = "YOLO26"
MODEL_ROLES = ("semantic", "instance")
CHECKPOINT_FILE = "best.pt"
RECORD_FILE = "model.json"
APPROVED_STATUS = "reviewed_approved"

__all__ = [
    "APPROVED_STATUS",
    "CHECKPOINT_FILE",
    "MODEL_FAMILY",
    "MODEL_ROLES",
    "RECORD_FILE",
    "check_model_record",
    "model_record",
]


def model_record(
    *,
    role: str,
    checkpoint: str,
    checkpoint_sha256: str,
    labels: Sequence[str],
    training_run: str | None,
    created_at: str,
) -> dict[str, object]:
    """Return the record fields for one reviewed checkpoint.

    The record has no ``validation_status``. Approval is a separate manual step.

    Args:
        role: Detector contract, either ``semantic`` or ``instance``.
        checkpoint: File name of the checkpoint in its S3 prefix.
        checkpoint_sha256: Hex SHA-256 digest of the checkpoint bytes.
        labels: Ordered label names the detector role must emit.
        training_run: Optional training-run identity kept for audit history.
        created_at: Time the record was written.

    Returns:
        The record fields in their written order.

    Raises:
        ValueError: If ``role`` is not a supported detector role.
    """

    if role not in MODEL_ROLES:
        raise ValueError("role must be semantic or instance")
    return {
        "model_family": MODEL_FAMILY,
        "model_role": role,
        "checkpoint": checkpoint,
        "checkpoint_sha256": checkpoint_sha256,
        "labels": list(labels),
        "training_run": training_run,
        "created_at": created_at,
    }


def check_model_record(
    record: object, *, role: str, checkpoint: str, labels: Sequence[str]
) -> Mapping[str, Any]:
    """Require a parsed record to describe one detector's staged checkpoint.

    The digest check here is only its format. A caller that holds the checkpoint bytes
    must compare the digest with them.

    Args:
        record: Parsed ``model.json`` content.
        role: Detector role the caller serves.
        checkpoint: Checkpoint file name the caller stages.
        labels: Ordered label names the caller's detector role must emit.

    Returns:
        The record, typed as a mapping.

    Raises:
        ValueError: With the first field that does not match.
    """

    if not isinstance(record, Mapping):
        raise ValueError("model provenance must be a JSON object")
    if record.get("model_family") != MODEL_FAMILY:
        raise ValueError(f"model provenance must declare model_family={MODEL_FAMILY}")
    if record.get("model_role") != role:
        raise ValueError("model provenance role does not match this detector service")
    if record.get("checkpoint") != checkpoint:
        raise ValueError("model provenance checkpoint name does not match the staged file")
    if tuple(record.get("labels", ())) != tuple(labels):
        raise ValueError("model provenance labels do not match the fixed detector contract")
    digest = record.get("checkpoint_sha256")
    if not isinstance(digest, str) or len(digest) != 64:
        raise ValueError("model provenance needs a SHA-256 checkpoint digest")
    return record
