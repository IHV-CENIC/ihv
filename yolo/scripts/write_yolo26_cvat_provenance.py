"""Write the mandatory provenance sidecar for a staged CVAT YOLO26 checkpoint."""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

from yolo.yolo26_shim.cvat import labels_for_kind
from yolo.yolo26_shim.model_artifacts import sha256_file as _sha256_file


def provenance(checkpoint: Path, role: str, training_run: str | None) -> dict[str, object]:
    """Build the exact ``model.json`` contract enforced by the direct CVAT shim.

    Args:
        checkpoint: Reviewed YOLO26 artifact represented by the sidecar.
        role: Detector contract, either ``semantic`` or ``instance``.
        training_run: Optional training-run identity retained for audit history.

    Returns:
        Provenance fields written beside the checkpoint and validated before inference.

    Raises:
        OSError: If the checkpoint cannot be read for digest calculation.
        ValueError: If ``role`` is not a supported detector contract.
    """

    if role not in {"semantic", "instance"}:
        raise ValueError("role must be semantic or instance")
    return {
        "model_family": "YOLO26",
        "model_role": role,
        "checkpoint": checkpoint.name,
        "checkpoint_sha256": _sha256_file(checkpoint),
        "labels": list(labels_for_kind(role)),
        "training_run": training_run,
        "created_at": datetime.now(UTC).isoformat(),
    }


def main() -> None:
    """Write ``model.json`` beside a reviewed checkpoint before its S3 upload."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("--role", choices=("semantic", "instance"), required=True)
    parser.add_argument("--training-run")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    if not args.checkpoint.is_file():
        raise SystemExit(f"checkpoint is not a file: {args.checkpoint}")
    output = args.output or args.checkpoint.with_name("model.json")
    output.write_text(
        json.dumps(provenance(args.checkpoint, args.role, args.training_run), indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"wrote {output}")


if __name__ == "__main__":
    main()
