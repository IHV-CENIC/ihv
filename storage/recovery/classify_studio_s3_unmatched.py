#!/usr/bin/env python3
"""Classify unmatched deleted versions against a bucket-wide live inventory."""

from __future__ import annotations

import argparse
import sys
import csv
import json
import re
from collections import defaultdict
from pathlib import Path, PurePosixPath
from typing import Any


sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from common.io.json_helpers import load_json_object  # noqa: E402


PLAIN_MD5 = re.compile(r"^[0-9a-f]{32}$")
ARCHIVE_TEMP_MARKER = "/.ArchiveServiceTemp."


def parse_args() -> argparse.Namespace:
    """Parse classifier paths."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidates", type=Path, required=True)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--correction-report", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    return parser.parse_args()


def correction_moves(report: dict[str, Any], bucket: str) -> list[tuple[str, str]]:
    """Return verified duplicate-retirement source/destination prefix pairs."""

    prefix = f"s3://{bucket}/"
    moves: list[tuple[str, str]] = []
    for item in report.get("syncs") or []:
        if not isinstance(item, dict):
            continue
        if item.get("status") != "synced":
            continue
        if item.get("operation") != "verified_duplicate_retirement":
            continue
        source = str(item.get("source_uri") or "")
        destination = str(item.get("destination_uri") or "")
        if not source.startswith(prefix) or not destination.startswith(prefix):
            continue
        moves.append((source.removeprefix(prefix), destination.removeprefix(prefix)))
    return sorted(moves)


def normalized_move_targets(key: str) -> list[str]:
    """Return known destination keys for namespace-only reorganizations."""

    mappings = (
        ("IHV_UPLOAD/research papers/", "IHV_UPLOAD/_reference/research-papers/"),
        ("IHV_UPLOAD/sensor reference/", "IHV_UPLOAD/_reference/sensor-reference/"),
    )
    return [
        target + key.removeprefix(source)
        for source, target in mappings
        if key.startswith(source)
    ]


def inventory_indexes(
    path: Path,
    candidate_size_names: set[tuple[int, str]],
    candidate_sizes: set[int],
    candidate_hashes: set[tuple[int, str]],
    explicit_targets: set[str],
) -> tuple[
    dict[tuple[int, str], list[dict[str, Any]]],
    dict[int, list[dict[str, Any]]],
    dict[tuple[int, str], list[dict[str, Any]]],
    dict[str, dict[str, Any]],
    int,
]:
    """Index only current objects relevant to the unmatched candidate set."""

    by_size_name: dict[tuple[int, str], list[dict[str, Any]]] = defaultdict(list)
    by_size: dict[int, list[dict[str, Any]]] = defaultdict(list)
    by_hash: dict[tuple[int, str], list[dict[str, Any]]] = defaultdict(list)
    by_key: dict[str, dict[str, Any]] = {}
    row_count = 0
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.reader(handle):
            if len(row) != 3:
                raise ValueError(f"Unexpected inventory row with {len(row)} columns")
            size_text, md5, key = row
            size = int(size_text)
            row_count += 1
            item = {"key": key, "size": size, "md5": md5.lower()}
            selector = (size, PurePosixPath(key).name)
            if selector in candidate_size_names:
                by_size_name[selector].append(item)
            if size in candidate_sizes:
                by_size[size].append(item)
            hash_selector = (size, md5.lower())
            if hash_selector in candidate_hashes:
                by_hash[hash_selector].append(item)
            if key in explicit_targets:
                by_key[key] = item
    return by_size_name, by_size, by_hash, by_key, row_count


def compact_matches(items: list[dict[str, Any]], limit: int = 20) -> dict[str, Any]:
    """Return a bounded match summary."""

    return {"count": len(items), "examples": items[:limit]}


def main() -> int:
    """Classify all unmatched candidates and write a compact report."""

    args = parse_args()
    source = load_json_object(
        args.candidates, error_message=f"Expected a JSON object in {args.candidates}"
    )
    bucket = str(source["bucket"])
    candidates = source.get("recovery_candidates") or []
    correction = load_json_object(
        args.correction_report,
        error_message=f"Expected a JSON object in {args.correction_report}",
    )
    verified_moves = correction_moves(correction, bucket)
    deleted_by_fingerprint: dict[tuple[int, str], list[dict[str, Any]]] = defaultdict(list)
    deleted_by_size_name: dict[tuple[int, str], list[dict[str, Any]]] = defaultdict(list)

    candidate_size_names: set[tuple[int, str]] = set()
    candidate_sizes: set[int] = set()
    candidate_hashes: set[tuple[int, str]] = set()
    explicit_targets: set[str] = set()
    for candidate in candidates:
        key = str(candidate["key"])
        prior = candidate.get("prior_version") or {}
        size = int(prior.get("size") or 0)
        etag = str(prior.get("etag") or "").lower()
        if etag:
            deleted_by_fingerprint[(size, etag)].append(candidate)
        deleted_by_size_name[(size, PurePosixPath(key).name)].append(candidate)
        candidate_size_names.add((size, PurePosixPath(key).name))
        candidate_sizes.add(size)
        if PLAIN_MD5.fullmatch(etag):
            candidate_hashes.add((size, etag))
        explicit_targets.update(normalized_move_targets(key))
        for source_prefix, destination_prefix in verified_moves:
            if key.startswith(source_prefix):
                explicit_targets.add(destination_prefix + key.removeprefix(source_prefix))

    by_size_name, by_size, by_hash, by_key, inventory_count = inventory_indexes(
        args.inventory,
        candidate_size_names,
        candidate_sizes,
        candidate_hashes,
        explicit_targets,
    )

    results: list[dict[str, Any]] = []
    counts: dict[str, int] = defaultdict(int)
    bytes_by_class: dict[str, int] = defaultdict(int)
    for candidate in candidates:
        key = str(candidate["key"])
        prior = candidate.get("prior_version") or {}
        size = int(prior.get("size") or 0)
        etag = str(prior.get("etag") or "").lower()
        result: dict[str, Any] = {
            "key": key,
            "deleted_at": candidate["deleted_at"],
            "size": size,
            "etag": etag,
            "prior_version_id": prior.get("version_id"),
        }

        report_target = ""
        for source_prefix, destination_prefix in verified_moves:
            if key.startswith(source_prefix):
                report_target = destination_prefix + key.removeprefix(source_prefix)
                break
        normalized_targets = normalized_move_targets(key)
        exact_matches = by_hash.get((size, etag), []) if PLAIN_MD5.fullmatch(etag) else []
        later_deleted_matches = [
            item
            for item in deleted_by_fingerprint.get((size, etag), [])
            if item["key"] != key and item["deleted_at"] > candidate["deleted_at"]
        ]
        later_deleted_name_matches = [
            item
            for item in deleted_by_size_name.get((size, PurePosixPath(key).name), [])
            if item["key"] != key and item["deleted_at"] > candidate["deleted_at"]
        ]
        name_matches = by_size_name.get((size, PurePosixPath(key).name), [])
        size_matches = by_size.get(size, [])

        if ARCHIVE_TEMP_MARKER in key:
            classification = "archive_utility_temporary"
        elif (
            report_target and (target := by_key.get(report_target)) and target["size"] == size
        ):
            classification = "verified_duplicate_retirement"
            result["matched_key"] = report_target
        elif later_deleted_matches:
            classification = "moved_to_later_deleted_key"
            result["matches"] = compact_matches(
                [
                    {
                        "key": item["key"],
                        "deleted_at": item["deleted_at"],
                        "size": int((item.get("prior_version") or {}).get("size") or 0),
                        "etag": str((item.get("prior_version") or {}).get("etag") or ""),
                    }
                    for item in later_deleted_matches
                ]
            )
        elif later_deleted_name_matches:
            classification = "possible_move_to_later_deleted_same_name_size"
            result["matches"] = compact_matches(
                [
                    {
                        "key": item["key"],
                        "deleted_at": item["deleted_at"],
                        "size": int((item.get("prior_version") or {}).get("size") or 0),
                        "etag": str((item.get("prior_version") or {}).get("etag") or ""),
                    }
                    for item in later_deleted_name_matches
                ]
            )
        elif exact_matches:
            classification = "moved_exact_md5"
            result["matches"] = compact_matches(exact_matches)
        elif any(
            (target := by_key.get(target_key)) and target["size"] == size
            for target_key in normalized_targets
        ):
            classification = "moved_known_namespace_same_size"
            result["matches"] = compact_matches(
                [
                    by_key[target_key]
                    for target_key in normalized_targets
                    if target_key in by_key
                ]
            )
        elif name_matches:
            classification = "possible_move_same_name_size"
            result["matches"] = compact_matches(name_matches)
        else:
            classification = "missing_no_live_name_or_hash_match"
            result["same_size_matches"] = compact_matches(size_matches)

        result["classification"] = classification
        counts[classification] += 1
        bytes_by_class[classification] += size
        results.append(result)

    output = {
        "source": str(args.candidates),
        "inventory": str(args.inventory),
        "inventory_current_objects": inventory_count,
        "verified_duplicate_moves": [
            {"source_prefix": source_prefix, "destination_prefix": destination_prefix}
            for source_prefix, destination_prefix in verified_moves
        ],
        "summary": {
            "candidate_count": len(candidates),
            "classification_counts": dict(sorted(counts.items())),
            "classification_bytes": dict(sorted(bytes_by_class.items())),
        },
        "results": results,
    }
    args.output.write_text(
        json.dumps(output, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(output["summary"], indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
