"""Render the complete readback ConfigMap locally for a separately authorized recovery run."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


READBACK_CONFIGMAP_NAME = "regional-s3-report-readback-bundle-v1"
READBACK_SOURCE_PATHS = {
    "storage-init.py": "storage/s3/__init__.py",
    "report_readback.py": "storage/recovery/report_readback.py",
    "report_readback_budget.py": "storage/recovery/report_readback_budget.py",
    "report_readback_core.py": "storage/recovery/report_readback_core.py",
    "report_readback_checkpoint.py": "storage/recovery/report_readback_checkpoint.py",
}


def build_readback_configmap(name: str = READBACK_CONFIGMAP_NAME) -> dict[str, Any]:
    """Render immutable source data for the reader's exact mounted package layout.

    Args:
        name: ConfigMap name to match in the recovery Job manifest.

    Returns:
        A ConfigMap object containing all five maintained source files. It uses
        the Job's existing namespace and contains no credentials.

    Raises:
        OSError: If a required maintained source file cannot be read.
    """
    root = Path(__file__).resolve().parents[2]
    return {
        "apiVersion": "v1",
        "kind": "ConfigMap",
        "metadata": {"name": name, "namespace": "ihv-cenic"},
        "immutable": True,
        "data": {
            key: (root / relative).read_text(encoding="utf-8")
            for key, relative in READBACK_SOURCE_PATHS.items()
        },
    }


def main(argv: list[str] | None = None) -> int:
    """Print the source bundle as JSON without contacting Kubernetes.

    Args:
        argv: Optional command-line arguments, excluding the program name.

    Returns:
        Zero after writing the complete ConfigMap to standard output.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", default=READBACK_CONFIGMAP_NAME)
    args = parser.parse_args(argv)
    print(json.dumps(build_readback_configmap(args.name), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
