"""Locate the outputs of one direct-ODM approval entry.

An ordinary entry writes its ODM project and COG to the published set prefix of its source.
A rerun entry carries ``run_token`` and writes below ``derivatives/odm-<token>`` of that set,
so the published map stays as it is until we promote the rerun. Every Job builder and review
that writes or reads an entry's outputs takes the prefix from :func:`entry_output_prefix`.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping
from typing import Any
from urllib.parse import quote

from common.s3.uri import parse_s3_uri, s3_uri
from ingestion.storage.media_storage_paths import (
    ODM_ORTHOPHOTO_PATH,
    odm_output_key,
    odm_run_folder,
    odm_run_prefix,
    published_cog_key,
    published_set_prefix,
)


def entry_run_token(entry: Mapping[str, Any]) -> str | None:
    """Return the run token of a rerun entry, or None for an ordinary entry.

    Raises:
        ValueError: If a rerun entry has no token, or the token is not a safe folder name.
    """

    token = entry.get("run_token")
    if token is None:
        if entry.get("rerun_of") is not None:
            raise ValueError(f"rerun entry has no run token: {entry.get('dataset_id')}")
        return None
    if not isinstance(token, str):
        raise ValueError("run_token must be text")
    odm_run_folder(token)
    return token


def entry_output_prefix(entry: Mapping[str, Any]) -> str:
    """Return the prefix that receives the ODM project and COG of one entry.

    Args:
        entry: Approved direct-ODM entry with ``set_prefix`` and an optional ``run_token``.

    Returns:
        The published set prefix, or its ``derivatives/odm-<token>`` folder for a rerun.
    """

    prefix = published_set_prefix(str(entry["set_prefix"]).strip("/"))
    token = entry_run_token(entry)
    return odm_run_prefix(prefix, token) if token else prefix


def apply_entry_outputs(plan: Mapping[str, Any], entry: Mapping[str, Any]) -> dict[str, Any]:
    """Point the planned product of a rerun entry at the rerun folder.

    The product gets the ID of the published map that the entry names, with the token, the
    rerun COG and orthophoto, and ``stac_listed: false``. Its ``processing_metadata.odm_run``
    names the token and that published map. The published map keeps its own ID, which can
    differ from the ID that the current plan gives the set. An ordinary entry's plan comes back
    unchanged.

    Args:
        plan: Sorted-ODM plan with one planned orthomosaic product.
        entry: Approved direct-ODM entry.

    Returns:
        The plan for this entry.

    Raises:
        ValueError: If a rerun plan has more than one product, its product does not name the
            published COG of the entry's set, or the entry names no published map.
    """

    token = entry_run_token(entry)
    if token is None:
        return dict(plan)
    products = plan.get("orthomosaic_products") or []
    if len(products) != 1:
        raise ValueError("a rerun plan needs exactly one orthomosaic product")
    result = copy.deepcopy(dict(plan))
    result["orthomosaic_products"] = [_rerun_product(products[0], entry, token)]
    return result


def _rerun_product(
    product: Mapping[str, Any], entry: Mapping[str, Any], token: str
) -> dict[str, Any]:
    """Move one planned product from the published set to the rerun folder."""

    published_map = entry.get("published_map")
    replaced = published_map.get("dataset_id") if isinstance(published_map, Mapping) else None
    if not isinstance(replaced, str) or not replaced:
        raise ValueError(f"the rerun entry names no published map: {entry.get('dataset_id')}")
    published = published_set_prefix(str(entry["set_prefix"]).strip("/"))
    bucket, key = parse_s3_uri(str(product["storage_uri"]))
    old_tail = f"/{bucket}/{quote(key, safe='/')}"
    public = str(product["public_asset_uri"])
    if (
        key != published_cog_key(published)
        or str(product.get("ihv_storage_prefix") or "").rstrip("/") != published
        or not public.endswith(old_tail)
    ):
        raise ValueError("planned product does not name the published COG of its set")
    run_prefix = odm_run_prefix(published, token)
    run_key = published_cog_key(run_prefix)
    run_tail = f"/{bucket}/{quote(run_key, safe='/')}"
    orthophoto = s3_uri(bucket, odm_output_key(run_prefix, ODM_ORTHOPHOTO_PATH))
    result = copy.deepcopy(dict(product))
    result.update(
        dataset_id=f"{replaced}-{token}",
        ihv_storage_prefix=run_prefix + "/",
        odm_orthophoto_uri=orthophoto,
        public_asset_uri=public.removesuffix(old_tail) + run_tail,
        stac_listed=False,
        storage_uri=s3_uri(bucket, run_key),
    )
    metadata = dict(result.get("processing_metadata") or {})
    metadata["source_orthophoto_uri"] = orthophoto
    metadata["odm_run"] = {"rerun_of": replaced, "run_token": token}
    result["processing_metadata"] = metadata
    return result


__all__ = ["apply_entry_outputs", "entry_output_prefix", "entry_run_token"]
