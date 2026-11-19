"""Bind a maintained manifest and its subjects to a Kubernetes namespace."""

import argparse
from pathlib import Path
import re


def render_manifest_namespace(source: str, namespace: str) -> str:
    """Replace declared namespaces after validating the target namespace."""
    if not re.fullmatch(r"[a-z0-9](?:[-a-z0-9]{0,61}[a-z0-9])?", namespace):
        raise ValueError("Invalid Kubernetes namespace.")
    return re.sub(r"(?m)^([ ]*namespace: )[^\n]+$", lambda match: match[1] + namespace, source)


def main() -> int:
    """Print the rendered manifest for kubectl."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--namespace", required=True)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    print(render_manifest_namespace(args.manifest.read_text(), args.namespace), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
