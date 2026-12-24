"""Update the paths of a relocated survey capture after its copies pass, before any delete.

A sorting executor calls this step between the verified copy of a set and the delete of its
original folder. A dry run checks the relocation and lists every change, and it writes nothing.
An applied run writes the relocation ledger first, then each changed catalog record with its
STAC item, then a receipt. A rerun finds its own ledger step and changes nothing more.

Each changed record keeps the original folders and lists the current folders. A source record
points ``storage_uri`` at the folder that got most of its files. A map record does the same for
``set_prefix`` in each source input. ``deletion_ready`` tells the executor when the delete is
safe.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
import copy
from pathlib import Path
import re
from typing import Any

from common.io.json_helpers import load_json_object_if_exists, write_json_object_atomically
from ingestion.catalog.source_folders import current_folder_uris
from ingestion.odm.survey.relocations import SourceRelocations
from ingestion.odm.survey.source_inventory import capture_subfolders, source_inventory
from ingestion.workflows.pipeline import update_dataset_record

_SETTLED = frozenset({"qualified", "held", "absent"})
_FINISHED = frozenset({"completed", "failed"})


def _folder(prefix: str) -> str:
    return prefix.rstrip("/") + "/"


def _journal(report_root: Path) -> dict[str, Any]:
    return load_json_object_if_exists(report_root / "survey-areas" / "state.json") or {}


def _entry_reads(entry: Mapping[str, Any]) -> set[str]:
    """Return the folders that an admitted map downloads its images from."""
    locations = entry.get("source_locations") or {}
    objects = (entry.get("source_family_selection") or {}).get("source_objects") or []
    keys = [str(locations.get(o["key"], o["key"])) for o in objects]
    if keys:
        return {key[: key.rindex("/") + 1] for key in keys}
    return {
        _folder(str(member["set_prefix"]))
        for member in entry.get("source_inputs", [])
        if member.get("set_prefix")
    }


def _unfinished_reads(state: Mapping[str, Any], folders: Sequence[str]) -> list[str]:
    """Name each unfinished map that downloads from one of the folders."""
    reasons = []
    for version, item in sorted((state.get("products") or {}).items()):
        if item.get("state") in _FINISHED:
            continue
        read = sorted(_entry_reads(item.get("entry") or {}) & set(folders))
        if read:
            reasons.append(f"Unfinished map {version[:16]} reads {read[0]}")
    return reasons


def _flows(
    originals: Sequence[Mapping[str, Any]], pieces: Sequence[Mapping[str, Any]]
) -> dict[str, Counter[str]]:
    """Count, for each original folder, the files that each piece got from it."""
    origin: dict[str, str] = {}
    for inventory in originals:
        prefix = _folder(str(inventory["prefix"]))
        for item in inventory["objects"]:
            origin.setdefault(str(item["key"])[len(prefix) :], prefix)
    flows: dict[str, Counter[str]] = {}
    for inventory in pieces:
        piece = _folder(str(inventory["prefix"]))
        for item in inventory["objects"]:
            flows.setdefault(origin[str(item["key"])[len(piece) :]], Counter())[piece] += 1
    return flows


def _follow(
    folders: Sequence[str], primary: str, flows: Mapping[str, Counter[str]]
) -> tuple[list[str], str]:
    """Replace each moved folder by its pieces, and the main folder by its largest piece."""
    current = sorted({p for f in folders for p in (flows[f] if f in flows else [f])})
    if primary in flows:
        flow = flows[primary]
        primary = max(sorted(flow), key=lambda piece: flow[piece])
    return current, primary


def _styled(value: str, like: str) -> str:
    """Write a folder with or without its last slash, as the field had it."""
    return value if like.endswith("/") else value.rstrip("/")


def _record_plan(
    data: dict[str, Any], base: str, flows: Mapping[str, Counter[str]]
) -> list[tuple[str, Any, Any]]:
    """Change a record in place and return each changed field with its old and new value."""
    changes: list[tuple[str, Any, Any]] = []
    folders = [
        _folder(u[len(base) :]) for u in current_folder_uris(data) if u.startswith(base)
    ]
    old_uri = str(data.get("storage_uri") or "")
    if old_uri.startswith(base) and any(f in flows for f in folders):
        current, primary = _follow(folders, _folder(old_uri[len(base) :]), flows)
        relocation = {
            "original_folders": list(
                (data.get("relocation") or {}).get("original_folders") or [old_uri]
            ),
            "current_folders": [_styled(base + f, old_uri) for f in current],
        }
        changes.append(("storage_uri", old_uri, _styled(base + primary, old_uri)))
        changes.append(("relocation", data.get("relocation"), relocation))
        data["storage_uri"], data["relocation"] = changes[0][2], relocation
    inputs = (data.get("source_metadata") or {}).get("source_inputs") or []
    for index, item in enumerate(inputs):
        if not isinstance(item, dict) or not item.get("set_prefix"):
            continue
        prefix = str(item["set_prefix"])
        moved = dict(item.get("relocation") or {})
        folders = [_folder(f) for f in moved.get("current_folders") or [prefix]]
        if not any(f in flows for f in folders):
            continue
        current, primary = _follow(folders, _folder(prefix), flows)
        relocation = {
            "original_folders": list(moved.get("original_folders") or [prefix]),
            "current_folders": [_styled(f, prefix) for f in current],
        }
        field = f"source_metadata.source_inputs[{index}]"
        changes.append((field + ".set_prefix", prefix, _styled(primary, prefix)))
        changes.append((field + ".relocation", item.get("relocation"), relocation))
        inputs[index] = dict(item, set_prefix=_styled(primary, prefix), relocation=relocation)
    return changes


def update_capture_paths(
    *,
    client: Any,
    store: Any,
    report_root: Path,
    bucket: str,
    originals: Sequence[str],
    pieces: Sequence[str],
    at: str,
    apply: bool,
) -> dict[str, Any]:
    """Check one verified move, split, or regroup, and when asked write its new paths.

    Args:
        client: S3 client for delimiter listings of the folders.
        store: Catalog store with the source and map records.
        report_root: Report folder that holds ``survey-areas/``.
        bucket: Bucket of the folders.
        originals: Capture folders before the relocation. They still exist.
        pieces: Capture folders after the relocation. Their copies have passed.
        at: Time of the relocation, recorded in the ledger history.
        apply: Write the ledger, the catalog, and a receipt. Otherwise only check.

    Returns:
        A receipt. ``status`` is ``refused`` with ``refusals``, ``ready`` after a dry run,
        or ``applied``. ``catalog`` lists each changed field with its old and new value.
    """
    root = report_root / "survey-areas"
    ledger_path = root / "relocations.json"
    ledger = SourceRelocations.load(ledger_path)
    receipt: dict[str, Any] = dict(
        schema_version=1,
        at=at,
        originals=[_folder(p) for p in originals],
        pieces=[_folder(p) for p in pieces],
        refusals=[],
        captures=[],
        catalog=[],
        ledger=dict(path=str(ledger_path), before_sha256=ledger.digest()),
    )
    step = {"from": sorted(receipt["originals"]), "to": sorted(receipt["pieces"])}
    recorded = any(s["from"] == step["from"] and s["to"] == step["to"] for s in ledger.history)
    try:
        listed = {
            p: source_inventory(client, p, bucket=bucket, include_empty=True)
            for p in receipt["originals"] + receipt["pieces"]
        }
        for prefix in listed:
            # Files in a subfolder, such as video frames, would stay behind unchecked.
            nested = capture_subfolders(client, prefix, bucket=bucket)
            if nested:
                raise ValueError(
                    f"{prefix} has subfolders, such as {nested[0]}. The step checks only "
                    "the files of a capture folder."
                )
        old = [listed[p] for p in receipt["originals"]]
        new = [listed[p] for p in receipt["pieces"]]
        # Check the copies on their own first, so that a rerun checks them again.
        SourceRelocations().record(old, new, at=at)
        after = ledger if recorded else ledger.record(old, new, at=at)
    except ValueError as exc:
        receipt["refusals"].append(str(exc))
        return _finish(receipt, root, apply, status="refused")
    receipt["ledger"].update(after_sha256=after.digest(), recorded_before=recorded)
    receipt["captures"] = sorted({after.first_seen_prefix(p) for p in receipt["pieces"]})
    state = _journal(report_root)
    sources = state.get("sources") or {}
    for capture in receipt["captures"]:
        status = (sources.get(capture) or {}).get("status")
        if status is None:
            receipt["refusals"].append(f"{capture} is not in the survey journal yet")
        elif status not in _SETTLED:
            receipt["refusals"].append(
                f"The survey has not settled {capture} (status {status})"
            )
    receipt["refusals"] += _unfinished_reads(state, receipt["originals"])
    flows = _flows(old, new)
    plans = []
    for record in store.dataset_queries.list():
        data = copy.deepcopy(record.to_dict())
        changes = _record_plan(data, f"s3://{bucket}/", flows)
        receipt["catalog"] += [
            dict(dataset_id=record.dataset_id, field=f, before=b, after=a)
            for f, b, a in changes
        ]
        if changes:
            plans.append((record, data))
    if receipt["refusals"]:
        return _finish(receipt, root, apply, status="refused")
    if not apply:
        return _finish(receipt, root, apply, status="ready")
    if not recorded:
        after.save(ledger_path)
    for record, data in plans:
        update_dataset_record(store, record, data, event="dataset_relocated")
    return _finish(receipt, root, apply, status="applied")


def _finish(
    receipt: dict[str, Any], root: Path, apply: bool, *, status: str
) -> dict[str, Any]:
    """Set the status, and keep a receipt of every applied or refused write."""
    receipt["status"] = status
    if apply:
        digest = receipt["ledger"].get("after_sha256") or receipt["ledger"]["before_sha256"]
        name = re.sub(r"[^0-9A-Za-z]", "", receipt["at"]) + f"-{status}-{digest[:12]}.json"
        receipt["receipt"] = str(root / "path-updates" / name)
        write_json_object_atomically(Path(receipt["receipt"]), receipt)
    return receipt


def deletion_ready(report_root: Path, receipt: Mapping[str, Any]) -> list[str]:
    """Return why the original folders of an applied update cannot be deleted yet.

    A survey tick that loaded the old ledger can admit a map that reads an original folder. So
    the delete waits until the journal records a tick with the new ledger, and until no
    unfinished map reads an original folder. An empty list means the delete is safe.
    """
    if receipt.get("status") != "applied":
        return ["The path update is not applied"]
    state = _journal(report_root)
    reasons = []
    if state.get("relocations_sha256") != receipt["ledger"]["after_sha256"]:
        reasons.append("The survey has not run with the new ledger yet")
    return reasons + _unfinished_reads(state, receipt["originals"])


__all__ = ["deletion_ready", "update_capture_paths"]
