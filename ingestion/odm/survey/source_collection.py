"""Collect stable survey sources through bounded crawling and fair qualification turns."""

from collections.abc import Mapping
from hashlib import sha256
from pathlib import Path
import time
from typing import Any

from common.io.json_helpers import load_json_object, write_json_object_atomically
from ingestion.odm.survey.area_sources import advance_survey_source_review
from ingestion.odm.survey.relocations import SourceRelocations
from ingestion.odm.survey.source_inventory import (
    SURVEY_ROOTS,
    CAPTURE_PATTERN,
    first_seen_inventory,
    source_inventory,
    native_objects,
)
from ingestion.odm.survey.source_scheduling import source_review_turns

_SETTLED = frozenset({"qualified", "held", "absent"})


def _crawl(
    client: Any,
    policy: Mapping[str, Any],
    state: dict[str, Any],
    relocations: SourceRelocations,
) -> None:
    """Resume eight delimiter pages per tick without entering capture derivatives.

    A folder that holds relocated files belongs to its first-seen capture, so the crawl
    does not add it as a source of its own.
    """
    crawl = state.setdefault("crawl", dict(queue=list(SURVEY_ROOTS), token=None))
    if not crawl["queue"]:
        crawl.update(queue=list(SURVEY_ROOTS), token=None)
    sources = state.setdefault("sources", {})
    for prefix in policy.get("seed_prefixes", []):
        sources.setdefault(
            relocations.first_seen_prefix(prefix),
            dict(first_seen=time.time(), status="pending"),
        )
    for _ in range(8):
        if not crawl["queue"]:
            break
        prefix = crawl["queue"][0]
        args = dict(Bucket=policy["bucket"], Prefix=prefix, Delimiter="/", MaxKeys=1000)
        if crawl.get("token"):
            args["ContinuationToken"] = crawl["token"]
        page = client.list_objects_v2(**args)
        for row in page.get("CommonPrefixes", []):
            child = row["Prefix"]
            if not child.startswith(prefix) or ".." in child.split("/"):
                raise ValueError("Survey source listing escaped its prefix")
            leaf = child.rstrip("/").split("/")[-1]
            if CAPTURE_PATTERN.fullmatch(leaf):
                if not relocations.is_piece(child):
                    sources.setdefault(child, dict(first_seen=time.time(), status="pending"))
            elif (
                child.startswith("IHV/SORTED/")
                and len(child.strip("/").split("/")) <= 7
                and leaf not in {"derivatives", "odm", "reports"}
            ):
                crawl["queue"].append(child)
        if page.get("IsTruncated"):
            crawl["token"] = page["NextContinuationToken"]
        else:
            crawl["queue"].pop(0)
            crawl["token"] = None


def _check_relocated(
    client: Any,
    bucket: str,
    prefix: str,
    item: dict[str, Any],
    root: Path,
    relocations: SourceRelocations,
) -> None:
    """Keep a relocated capture's settled record, or hold it when it no longer matches.

    Native review reads objects at their first-seen keys, which no longer exist after a
    move. A relocated capture therefore never enters native review again.
    """
    inventory = first_seen_inventory(client, prefix, bucket=bucket, relocations=relocations)
    if inventory["inventory_sha256"] != item.get("inventory_sha256"):
        reason = "relocated_source_changed"
    elif item.get("status") not in _SETTLED:
        reason = "relocated_source_review_incomplete"
    else:
        return
    path = root / "sources" / (sha256(prefix.encode()).hexdigest() + ".json")
    write_json_object_atomically(path, {"status": "held", "reason": reason})
    item.update(status="held", report=str(path))


def collect_survey_sources(
    client: Any,
    policy: Mapping[str, Any],
    state: dict[str, Any],
    root: Path,
    relocations: SourceRelocations | None = None,
) -> list[dict[str, Any]]:
    """Refresh inventories fairly and resume native qualification within one tick budget.

    Args:
        client: S3 client for delimiter listings and native reads.
        policy: Survey activation policy with the bucket and seed prefixes.
        state: Survey journal. Its ``sources`` stay keyed by first-seen prefix.
        root: Survey journal folder for source reports and native checkpoints.
        relocations: Verified moves and splits. A relocated capture keeps its first-seen
            prefix, inventory digest, and report, so its map version does not change.

    Returns:
        One record per first-seen capture with its status and qualification report.
    """
    relocations = relocations or SourceRelocations()
    _crawl(client, policy, state, relocations)
    records = state["sources"]
    # A crawl during a copy can record a piece before the ledger names it.
    for prefix in [p for p in records if relocations.is_piece(p)]:
        del records[prefix]
    turns = source_review_turns(state, now=time.time())
    deadline = time.monotonic() + 120
    for turn in turns:
        if time.monotonic() >= deadline:
            break
        prefix = turn.prefix
        if turn.next_source_cursor is not None:
            state["source_cursor"] = turn.next_source_cursor
        item = records[prefix]
        if time.time() < item.get("retry_after", 0):
            continue
        try:
            if relocations.is_relocated(prefix):
                _check_relocated(client, policy["bucket"], prefix, item, root, relocations)
                continue
            inventory = source_inventory(client, prefix, bucket=policy["bucket"])
            digest = inventory["inventory_sha256"]
            if not native_objects(inventory):
                path = root / "sources" / (sha256(prefix.encode()).hexdigest() + ".json")
                write_json_object_atomically(
                    path, {"status": "absent", "reason": "source_native_images_missing"}
                )
                item.update(inventory_sha256=digest, status="absent", report=str(path))
                continue
            if item.get("inventory_sha256") != digest:
                item.update(
                    inventory_sha256=digest,
                    stable_since=time.time(),
                    status="pending",
                    report=None,
                )
                continue
            # Two hours without inventory changes separates flight uploads from processing.
            if time.time() - item.get("stable_since", time.time()) < 7200:
                continue
            report = advance_survey_source_review(
                client,
                inventory,
                root / "native",
                budget_seconds=max(
                    0.01,
                    min(turn.budget_seconds, deadline - time.monotonic()),
                ),
            )
            binding = sha256(prefix.encode()).hexdigest()
            path = root / "sources" / (binding + ".json")
            write_json_object_atomically(path, report)
            item.update(status=report["status"], report=str(path))
            item.pop("error", None)
            item.pop("retry_after", None)
        except (ValueError, KeyError, TypeError) as exc:
            path = root / "sources" / (sha256(prefix.encode()).hexdigest() + ".json")
            write_json_object_atomically(path, {"status": "held", "reason": str(exc)[:250]})
            item.update(status="held", report=str(path))
        except Exception as exc:
            item.update(error=type(exc).__name__, retry_after=time.time() + 600)
        write_json_object_atomically(root / "state.json", state)
    result = []
    pending_days = set()
    for prefix, item in sorted(records.items()):
        name = prefix.rstrip("/").split("/")[-1]
        day = f"{name[4:8]}-{name[8:10]}-{name[10:12]}"
        if item.get("report") and item.get("status") in {"qualified", "held", "absent"}:
            report = load_json_object(Path(item["report"]))
            result.append(dict(report, capture=name, prefix=prefix, capture_date=day))
        else:
            pending_days.add(day)
            result.append(
                dict(status="pending", capture=name, prefix=prefix, capture_date=day)
            )
    # A pending same-day capture must not silently disappear from a processing unit.
    return [
        dict(s, status="pending") if s["capture_date"] in pending_days else s for s in result
    ]


__all__ = ["collect_survey_sources"]
