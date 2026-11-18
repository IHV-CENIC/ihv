"""Build durable plaintext provenance markers for split and combination sets."""

from __future__ import annotations

from collections.abc import Sequence
import re
from typing import Any

LINEAGE_SCHEMA_VERSION = 1
_UNSAFE_FILENAME = re.compile(r"[^A-Za-z0-9._ -]+")


def split_lineage_marker(
    source_relative_set_path: str,
    *,
    destination_block: str,
    sibling_blocks: Sequence[str],
) -> dict[str, Any]:
    """Return a generated-file plan that marks one child as a tracked split."""

    source = source_relative_set_path.strip("/")
    block = destination_block.strip()
    siblings = sorted({str(value).strip() for value in sibling_blocks if str(value).strip()})
    return {
        "content": (
            "IHV media-set lineage marker\n"
            "relation: split\n"
            f"source_set: {source}\n"
            f"destination_block: {block}\n"
            f"split_blocks: {', '.join(siblings)}\n"
            "duplicate_classification: tracked_split_sidecar_copy\n"
        ),
        "file_name": f"_SPLIT SET - from set {_filename_identity(source)}_.txt",
        "relation_type": "split",
        "schema_version": LINEAGE_SCHEMA_VERSION,
        "source_relative_set_path": source,
    }


def combination_lineage_markers(
    member_relative_set_paths: Sequence[str],
    *,
    block_id: str,
) -> list[dict[str, Any]]:
    """Return reciprocal generated-file plans for time-adjacent combo peers."""

    members = [str(value).strip("/") for value in member_relative_set_paths if str(value)]
    if len(members) < 2:
        return []
    plans: list[dict[str, Any]] = []
    for member in members:
        for peer in members:
            if peer == member:
                continue
            plans.append(
                {
                    "content": (
                        "IHV media-set lineage marker\n"
                        "relation: combination\n"
                        f"block: {block_id.strip()}\n"
                        f"set: {member}\n"
                        f"continues_set: {peer}\n"
                        "duplicate_classification: tracked_combination\n"
                    ),
                    "file_name": (
                        f"_COMBINED SET - continues {_filename_identity(peer)}_.txt"
                    ),
                    "relation_type": "combination",
                    "relative_set_path": member,
                    "schema_version": LINEAGE_SCHEMA_VERSION,
                    "continues_relative_set_path": peer,
                }
            )
    return plans


def _filename_identity(relative_set_path: str) -> str:
    """Return a slash-free, portable filename token for a set path."""

    token = relative_set_path.strip("/").replace("/", "__")
    token = _UNSAFE_FILENAME.sub("_", token).strip(" ._")
    return token or "unknown-set"


__all__ = [
    "LINEAGE_SCHEMA_VERSION",
    "combination_lineage_markers",
    "split_lineage_marker",
]
