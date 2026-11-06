"""Build immutable ConfigMap names and source data from the same collected bytes."""

from __future__ import annotations

import argparse
from collections.abc import Iterable
import hashlib
import json
from pathlib import Path
from typing import Any


def build_immutable_code_configmap(
    namespace: str, name_prefix: str, source_paths: Iterable[Path]
) -> dict[str, Any]:
    """Collect UTF-8 code files once and bind their content to its existing ordered hash.

    Args:
        namespace: Namespace included in the rendered ConfigMap.
        name_prefix: Prefix before the source SHA-256 in the object name.
        source_paths: Files in the caller's stable order. Basenames become data keys.

    Returns:
        An immutable ConfigMap whose name hashes each basename, a NUL byte, its raw
        content, and another NUL byte. Data uses those same bytes decoded as UTF-8.
        This identifies the collected content without locking the checkout.

    Raises:
        ValueError: If no files are supplied or two basenames are the same.
        OSError: If a source cannot be read.
        UnicodeDecodeError: If a source is not UTF-8 text.
    """
    digest = hashlib.sha256()
    data = {}
    for source in source_paths:
        key = source.name
        if key in data:
            raise ValueError(f"Duplicate source key: {key}")
        content = source.read_bytes()
        data[key] = content.decode("utf-8")
        digest.update(key.encode() + b"\0" + content + b"\0")
    if not data:
        raise ValueError("At least one source file is required.")
    return {
        "apiVersion": "v1",
        "kind": "ConfigMap",
        "metadata": {"name": f"{name_prefix}-{digest.hexdigest()}", "namespace": namespace},
        "immutable": True,
        "data": data,
    }


def main(argv: list[str] | None = None) -> int:
    """Print the complete source ConfigMap as JSON without contacting Kubernetes."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--namespace", required=True)
    parser.add_argument("--name-prefix", required=True)
    parser.add_argument("sources", nargs="+", type=Path)
    args = parser.parse_args(argv)
    print(
        json.dumps(
            build_immutable_code_configmap(args.namespace, args.name_prefix, args.sources)
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
