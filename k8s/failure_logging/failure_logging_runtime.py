"""Package the shared failure harness without changing application import paths.

The immutable ZIP runs in each application's existing Python image. Only helper subprocesses
import its package. The original child retains its environment and working directory.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
from typing import Any
import zipfile

ROOT = Path(__file__).resolve().parents[2]
PLACEHOLDER = "name: ihv-direct-monitoring-failure-code\n"


def build_runtime_configmap(namespace: str) -> dict[str, Any]:
    """Collect the canonical package once and return its immutable binary ConfigMap.

    Args:
        namespace: Namespace for the ConfigMap.

    Returns:
        A ConfigMap whose name hashes its deterministic ZIP bytes. Its Python modules come
        from the existing failure-logging asset inventory.
    """
    if not re.fullmatch(r"[a-z0-9](?:[-a-z0-9]{0,61}[a-z0-9])?", namespace):
        raise ValueError("Invalid Kubernetes namespace.")
    inventory = subprocess.check_output(
        [
            "bash",
            "-c",
            'source "$1"; failure_logging_asset_paths',
            "bash",
            str(ROOT / "k8s/failure_logging/failure_logging_asset_paths.sh"),
        ],
        text=True,
    ).splitlines()
    sources = {name: (ROOT / name).read_bytes() for name in inventory if name.endswith(".py")}
    for name in list(sources):
        for parent in Path(name).parents:
            if parent != Path("."):
                sources.setdefault(str(parent / "__init__.py"), b"")
    sources["__main__.py"] = (
        b"from k8s.failure_logging.run_with_python_failure_logging import main\nraise "
        b"SystemExit(main())\n"
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_STORED) as archive:
        for name, content in sorted(sources.items()):
            entry = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, content)
    payload = buffer.getvalue()
    return {
        "apiVersion": "v1",
        "kind": "ConfigMap",
        "metadata": {
            "name": "ihv-monitor-failure-code-" + hashlib.sha256(payload).hexdigest(),
            "namespace": namespace,
        },
        "immutable": True,
        "binaryData": {"failure-logging.pyz": base64.b64encode(payload).decode("ascii")},
    }


def render_manifest(source: str, code_name: str, namespace: str) -> str:
    """Bind a monitoring manifest to the same collected package without other edits.

    Args:
        source: Original manifest with its dedicated ConfigMap marker.
        code_name: Immutable ConfigMap name returned by the package builder.
        namespace: Namespace shared by the package and workload.

    Returns:
        Manifest text with only the dedicated code reference replaced.

    Raises:
        ValueError: If the manifest has no package reference.
    """
    if PLACEHOLDER not in source:
        raise ValueError("Monitoring manifest has no failure-package reference.")
    bound = source.replace(PLACEHOLDER, f"name: {code_name}\n")
    return re.sub(r"(?m)^([ ]*namespace: )[^\n]+$", lambda m: m[1] + namespace, bound)


def main() -> int:
    """Print the bound ConfigMap and workload as one Kubernetes manifest stream."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--namespace", required=True)
    parser.add_argument("--manifest", type=Path)
    args = parser.parse_args()
    config = build_runtime_configmap(args.namespace)
    manifest = (
        render_manifest(args.manifest.read_text(), config["metadata"]["name"], args.namespace)
        if args.manifest
        else None
    )
    print(json.dumps(config))
    if manifest is not None:
        print("---")
        print(manifest, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
