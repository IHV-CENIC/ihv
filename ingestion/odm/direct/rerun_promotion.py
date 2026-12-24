"""Promote a reviewed rerun of a published direct-ODM set.

:func:`promote_rerun_entry` holds the one promotion path. It checks the completed rerun, its
COG, and its quality review. The earlier records of the set are the published map, its
alternate maps that the entry names, and the other reruns of the set. The promotion gives the
STAC item of each a copy in the archive collection ``<collection>-superseded``, with
``superseded_by`` and ``superseded_at``, and reads each copy back. Only then does it list the
rerun and unlist the earlier records, which stay in the catalog. A failed archive copy stops it
before any listing changes. Nothing deletes an object or sends an S3 delete.

Three callers share it. The batch tick runs :func:`advance_auto_promotions` for each completed
rerun entry with ``auto_promote: true``, while ``MAP_DIRECT_ODM_AUTO_PROMOTE_ENABLED`` is true.
The map must leave out the archive copies before we turn that setting on. The Dagster promote
job runs :func:`promote_manifest_entry` after we review a held map. Both record the result on
the entry as ``promotion``. The command line runs :func:`promote_manifest_entry` too, as a
fallback for a recovery, and leaves the manifest as it is.

A clean review promotes. A flagged review holds the entry as ``held_flagged_review``, and a
review that ended in an error holds it as ``held_review_error``. A missing review, a review
that does not read, or a COG that does not answer yet waits for a later tick.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from common.io.json_helpers import (
    load_json_object as _load_json_object,
    write_json_object_atomically as _write_json_object_atomically,
)
from common.s3.uri import parse_s3_uri
from common.values.time_helpers import utc_now_iso as _utc_now_iso
from ingestion.catalog.stac.collection_definitions import stac_collection_id
from ingestion.odm.direct import retry_policy
from ingestion.odm.direct.entry_outputs import entry_output_prefix, entry_run_token
from ingestion.odm.direct.orthophoto_quality_catalog import (
    quality_review_location,
    read_review,
)
from ingestion.odm.sorted.publication import public_asset_is_available
from ingestion.storage.media_storage_paths import published_cog_key
from ingestion.workflows.pipeline import set_dataset_listing

AUTO_PROMOTE_ENV = "MAP_DIRECT_ODM_AUTO_PROMOTE_ENABLED"
PROMOTED = "promoted"
# A tick tries again after a waiting state. The other states stay until we act.
WAITING = frozenset({"awaiting_public_cog", "awaiting_review"})

ReviewReader = Callable[[str], Mapping[str, Any] | None]


class RerunPromotionError(ValueError):
    """A rerun that cannot be promoted now, with the entry state that says why.

    Attributes:
        state: ``awaiting_review``, ``awaiting_public_cog``, ``held_flagged_review``,
            ``held_review_error``, ``promoted`` for an entry that is already promoted, or
            ``failed``.
    """

    def __init__(self, message: str, state: str = "failed") -> None:
        """Keep the message and the promotion state."""

        super().__init__(message)
        self.state = state


def promote_rerun_entry(
    manifest: Mapping[str, Any],
    entry: Mapping[str, Any],
    *,
    store: Any,
    report_root: str | Path,
    reason: str,
    accept_flagged: bool = False,
    dry_run: bool = False,
    public_asset_probe: Callable[[str], bool] | None = None,
    review_reader: ReviewReader | None = None,
    promoted_at: str | None = None,
    manifest_path: str | Path = "",
) -> dict[str, Any]:
    """List a reviewed rerun product and retire the earlier records of its set.

    The earlier records are the published map, the alternate maps in the entry's
    ``published_map``, and the other reruns of the set. First the STAC item of each earlier
    record that is still listed, or not yet marked, gets an archive copy in
    ``<collection>-superseded`` with ``superseded_by`` and ``superseded_at``, and each copy
    must read back. Only then does the rerun product become listed with ``supersedes``, and
    each earlier record become unlisted with the same two fields. Its live STAC item then goes,
    and the catalog audit keeps it.

    Args:
        manifest: Approval manifest that holds the entry and the other reruns of its set.
        entry: The completed rerun entry.
        store: Catalog backend that holds the records.
        report_root: Root for the operator audit.
        reason: Why we promote the rerun.
        accept_flagged: Whether a flagged quality review may still promote.
        dry_run: Whether to return the planned changes without writing.
        public_asset_probe: Returns whether a public COG URL answers.
        review_reader: Returns the quality review of a COG in S3, or None when it has none.
        promoted_at: Optional UTC timestamp for deterministic output.
        manifest_path: Manifest path for the audit.

    Returns:
        The rerun product, the retired and archived records, the review, and the audit path.

    Raises:
        RerunPromotionError: If the entry is not a completed rerun, its COG does not answer,
            its review is missing, failed, or flagged without ``accept_flagged``, or its
            catalog records do not match. Its ``state`` says which.
        RuntimeError: If an archive copy does not read back. No listing has changed then.
    """

    reason = reason.strip()
    if not reason:
        raise RerunPromotionError("a promotion needs a reason")
    dataset_id = str(entry.get("dataset_id"))
    token = entry_run_token(entry)
    execution = entry.get("execution")
    if token is None or not isinstance(execution, Mapping):
        raise RerunPromotionError(f"promote needs a rerun entry: {dataset_id}")
    if execution.get("state") != "completed":
        raise RerunPromotionError(f"promote needs a completed rerun: {dataset_id}")
    plan = _load_json_object(Path(str(dict(execution.get("report_paths") or {})["plan"])))
    product = dict((plan.get("orthomosaic_products") or [{}])[0])
    run = dict(dict(product.get("processing_metadata") or {}).get("odm_run") or {})
    _, key = parse_s3_uri(str(product.get("storage_uri") or "s3://missing/"))
    if run.get("run_token") != token or key != published_cog_key(entry_output_prefix(entry)):
        raise RerunPromotionError("the rerun plan does not name the rerun COG")
    rerun_id, published_id = str(product["dataset_id"]), str(run["rerun_of"])
    if not (public_asset_probe or public_asset_is_available)(str(product["public_asset_uri"])):
        raise RerunPromotionError(
            f"the rerun COG does not answer: {product['public_asset_uri']}",
            "awaiting_public_cog",
        )
    review_uri = quality_review_location(str(product["storage_uri"]))
    try:
        review = (review_reader or read_review)(str(product["storage_uri"]))
    except Exception as error:  # A read that fails now may work on a later tick.
        raise RerunPromotionError(
            f"the quality review did not read: {type(error).__name__}: {error}",
            "awaiting_review",
        ) from error
    if review is None:
        raise RerunPromotionError(
            f"the rerun has no quality review: {review_uri}", "awaiting_review"
        )
    status = review.get("status")
    if status not in {"clean", "flagged"}:
        raise RerunPromotionError(
            f"the quality review did not finish: {status!r}", "held_review_error"
        )
    if status == "flagged" and not accept_flagged:
        raise RerunPromotionError(
            "the quality review is flagged; promote it with accept_flagged after our review",
            "held_flagged_review",
        )
    rerun = _catalog_record(store, rerun_id)
    if rerun is None or rerun.data.get("storage_uri") != product["storage_uri"]:
        raise RerunPromotionError(
            f"the rerun product is not registered at its COG: {rerun_id}"
        )
    replaced = [published_id, *_alternate_maps(entry)]
    for replaced_id in replaced:
        if _catalog_record(store, replaced_id) is None:
            raise RerunPromotionError(
                f"the published record of the set is not in the catalog: {replaced_id}"
            )
    family = replaced + [
        f"{published_id}-{item['run_token']}"
        for item in manifest.get("candidates", [])
        if isinstance(item, Mapping)
        and item.get("dataset_id") != dataset_id
        and item.get("rerun_of") == entry.get("rerun_of")
        and isinstance(item.get("run_token"), str)
    ]
    retired = []
    for other_id in family:
        other = _catalog_record(store, other_id)
        if other is not None and (other.stac_listed or "superseded_by" not in other.data):
            retired.append(other)
    at = promoted_at or _utc_now_iso(timespec="seconds")
    result: dict[str, Any] = {
        "dataset_id": rerun_id,
        "dry_run": dry_run,
        "retired": [other.dataset_id for other in retired],
        "review": {
            "accepted_flagged": status == "flagged",
            "flags": list(review.get("flags") or []),
            "status": status,
            "uri": review_uri,
        },
        "supersedes": sorted({published_id, *(other.dataset_id for other in retired)}),
    }
    if dry_run:
        return result
    superseded = {"superseded_by": rerun_id, "superseded_at": at}
    result["archived"] = [
        other.dataset_id
        for other in retired
        if store.stac.archive_item(other.dataset_id, stac_collection_id(other), superseded)
    ]
    set_dataset_listing(
        store,
        rerun_id,
        listed=True,
        changes={"supersedes": result["supersedes"]},
        event="dataset_promoted",
    )
    for other in retired:
        set_dataset_listing(
            store,
            other.dataset_id,
            listed=False,
            changes=superseded,
            event="dataset_superseded",
        )
    audit = retry_policy.operator_audit_path(
        report_root, "rerun-audits", at, rerun_id, "promote"
    )
    _write_json_object_atomically(
        audit,
        {
            **result,
            "at": at,
            "entry": dataset_id,
            "manifest": str(manifest_path),
            "operation": "direct_odm_rerun_promoted",
            "reason": reason,
        },
    )
    return result | {"at": at, "audit": str(audit)}


def _alternate_maps(entry: Mapping[str, Any]) -> list[str]:
    """Return the IDs of the alternate maps that a rerun entry replaces with its map."""

    published_map = entry.get("published_map")
    if not isinstance(published_map, Mapping):
        return []
    return [str(dataset_id) for dataset_id in published_map.get("alternate_maps") or []]


def promote_manifest_entry(
    *,
    approval_manifest_path: str | Path,
    report_root: str | Path,
    dataset_id: str,
    reason: str,
    store: Any,
    record_by: str | None,
    accept_flagged: bool = False,
    dry_run: bool = False,
    public_asset_probe: Callable[[str], bool] | None = None,
    review_reader: ReviewReader | None = None,
    promoted_at: str | None = None,
) -> dict[str, Any]:
    """Promote one rerun entry of the manifest, and record the promotion when asked.

    The Dagster promote job records the promotion on the entry. It runs under the manifest
    concurrency limit, so no other run writes the manifest meanwhile. The command line
    fallback leaves the manifest as it is. A refusal, or a dry run, leaves it as it was.

    Args:
        approval_manifest_path: Durable direct-ODM approval manifest.
        report_root: Root for the operator audit.
        dataset_id: ID of the rerun entry, ``<source dataset ID>-<token>``.
        reason: Why we promote the rerun.
        store: Catalog backend that holds the records.
        record_by: Name that the entry evidence keeps, or None to leave the manifest as it is.
        accept_flagged: Whether a flagged quality review may still promote.
        dry_run: Whether to return the planned changes without writing.
        public_asset_probe: Returns whether a public COG URL answers.
        review_reader: Returns the quality review of a COG in S3, or None when it has none.
        promoted_at: Optional UTC timestamp for deterministic output.

    Returns:
        The result of :func:`promote_rerun_entry`.

    Raises:
        RerunPromotionError: If the entry is already promoted, or for each refusal of
            :func:`promote_rerun_entry`.
    """

    path = Path(approval_manifest_path)
    manifest = _load_json_object(path)
    entry = retry_policy.manifest_entry(manifest, dataset_id)
    if entry.get("promotion") == PROMOTED:
        raise RerunPromotionError(f"the rerun is already promoted: {dataset_id}", PROMOTED)
    result = promote_rerun_entry(
        manifest,
        entry,
        store=store,
        report_root=report_root,
        reason=reason,
        accept_flagged=accept_flagged,
        dry_run=dry_run,
        public_asset_probe=public_asset_probe,
        review_reader=review_reader,
        promoted_at=promoted_at,
        manifest_path=path,
    )
    if record_by is not None and not dry_run:
        _record(entry, PROMOTED, _evidence(result) | {"by": record_by})
        _write_json_object_atomically(path, manifest)
    return result


def advance_auto_promotions(
    manifest: Mapping[str, Any],
    *,
    report_root: str | Path,
    open_store: Callable[[], Any],
    enabled: bool,
    public_asset_probe: Callable[[str], bool] | None = None,
    review_reader: ReviewReader | None = None,
    manifest_path: str | Path = "",
    now: str | None = None,
) -> list[dict[str, str]]:
    """Promote each completed rerun entry with ``auto_promote: true`` whose review is clean.

    The caller writes the manifest after this step. An entry keeps ``promotion`` and
    ``promotion_evidence``: the promotion, or the reason it waits or is held. A tick tries a
    waiting entry again, and leaves a promoted, held, or failed entry alone. With the setting
    off, nothing changes.

    Args:
        manifest: Approval manifest of this tick. Its entries change in place.
        report_root: Root for the operator audits.
        open_store: Opens the catalog backend. It runs only when an entry is due.
        enabled: Whether ``MAP_DIRECT_ODM_AUTO_PROMOTE_ENABLED`` allows promotion.
        public_asset_probe: Returns whether a public COG URL answers.
        review_reader: Returns the quality review of a COG in S3, or None when it has none.
        manifest_path: Manifest path for the audit.
        now: Optional UTC timestamp for deterministic output.

    Returns:
        The dataset ID and promotion state of each due entry.
    """

    due = [
        entry
        for entry in manifest.get("candidates", [])
        if isinstance(entry, dict)
        and entry.get("auto_promote") is True
        and entry.get("run_token")
        and dict(entry.get("execution") or {}).get("state") == "completed"
        and entry.get("promotion", "awaiting_review") in WAITING
    ]
    if not due:
        return []
    if not enabled:
        return [
            {"dataset_id": str(entry["dataset_id"]), "promotion": "auto_promote_disabled"}
            for entry in due
        ]
    at = now or _utc_now_iso(timespec="seconds")
    results = []
    store = open_store()
    try:
        for entry in due:
            try:
                result = promote_rerun_entry(
                    manifest,
                    entry,
                    store=store,
                    report_root=report_root,
                    reason="automatic promotion after a clean quality review",
                    public_asset_probe=public_asset_probe,
                    review_reader=review_reader,
                    promoted_at=at,
                    manifest_path=manifest_path,
                )
            except RerunPromotionError as error:
                _record(entry, error.state, {"at": at, "reason": str(error)})
            except Exception as error:  # Each failure stays on its entry for our review.
                _record(
                    entry, "failed", {"at": at, "reason": f"{type(error).__name__}: {error}"}
                )
            else:
                _record(
                    entry, PROMOTED, _evidence(result) | {"by": "map_direct_odm_batch_job"}
                )
            results.append(
                {"dataset_id": str(entry["dataset_id"]), "promotion": entry["promotion"]}
            )
    finally:
        close = getattr(store, "close", None)
        if callable(close):
            close()
    return results


def _evidence(result: Mapping[str, Any]) -> dict[str, Any]:
    """Return the promotion evidence that the entry keeps."""

    return {
        "archived": result["archived"],
        "at": result["at"],
        "audit": result["audit"],
        "review_status": result["review"]["status"],
        "supersedes": result["supersedes"],
    }


def _record(entry: dict[str, Any], state: str, evidence: Mapping[str, Any]) -> None:
    """Keep the promotion state and its evidence on the entry."""

    entry["promotion"] = state
    entry["promotion_evidence"] = dict(evidence)


def _catalog_record(store: Any, dataset_id: str) -> Any | None:
    """Load one catalog record, or return None when the catalog has none."""

    try:
        return store.dataset_queries.load(dataset_id)
    except FileNotFoundError:
        return None


__all__ = [
    "AUTO_PROMOTE_ENV",
    "PROMOTED",
    "WAITING",
    "RerunPromotionError",
    "advance_auto_promotions",
    "promote_manifest_entry",
    "promote_rerun_entry",
]
