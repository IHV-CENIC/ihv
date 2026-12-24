"""Keep raw media and processing outputs in matching, canonical set trees.

A sorted raw set under ``IHV/SORTED`` has one published set prefix under ``IHV/PUBLISHED``.
This module also owns the ODM layout inside that published set. The full ODM project goes
below ``derivatives/odm``. A failed processor's project goes below
``derivatives/odm-checkpoints/<job>``. The published COG sits in the set prefix itself.

A rerun of a published set goes below ``derivatives/odm-<token>``. That folder has the layout
of a published set: its own COG, ``derivatives/odm``, and ``derivatives/odm-checkpoints``.
"""

from __future__ import annotations

import re

from ingestion.spatial.spatial_boundary_labels import (
    block_directory_name,
    route_directory_name,
)

PUBLISHED_COG_NAME = "odm_orthophoto.cog.tif"
ODM_STATS_PATH = "odm_report/stats.json"
ODM_ORTHOPHOTO_PATH = "odm_orthophoto/odm_orthophoto.tif"
_RUN_TOKEN = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?")


def canonical_set_path(value: str) -> str:
    """Normalize boundary folders without changing capture dates or set names.

    Args:
        value: Set path relative to a raw or published root.

    Returns:
        The same set path with canonical boundary directory names.

    Raises:
        ValueError: If the path is empty, absolute, or contains unsafe components.
    """
    parts = value.rstrip("/").split("/")
    if any(part in {"", ".", ".."} or any(c in part for c in "\r\n") for part in parts):
        raise ValueError("Media set path contains unsafe components")
    if len(parts) > 1 and parts[0] in {"BLOCKS", "UGCS"}:
        resolve = block_directory_name if parts[0] == "BLOCKS" else route_directory_name
        boundaries = parts[1].split("+")
        if any(not boundary.strip() for boundary in boundaries):
            raise ValueError("Media set boundary must not be empty")
        parts[1] = "+".join(sorted({resolve(b) for b in boundaries}, key=str.casefold))
    return "/".join(parts)


def published_set_prefix(source_prefix: str) -> str:
    """Map a sorted raw set to its matching processing-output prefix.

    Args:
        source_prefix: Canonical raw-set key beneath ``IHV/SORTED``.

    Returns:
        Output key beneath ``IHV/PUBLISHED``, with no product-first hierarchy.

    Raises:
        ValueError: If the input does not identify a sorted raw set.
    """
    if not source_prefix.startswith("IHV/SORTED/"):
        raise ValueError("Processing output requires a sorted source prefix")
    relative = canonical_set_path(source_prefix.removeprefix("IHV/SORTED/"))
    if relative.split("/", 1)[0] == "MISSIONS":
        raise ValueError("Processing output requires a reviewed boundary assignment")
    return "IHV/PUBLISHED/" + relative


def odm_output_key(published_prefix: str, *paths: str) -> str:
    """Place the ODM project folder, or a path inside it, in one published set.

    The helper joins plain path text, so the prefix can be an object key or an ``s3://`` URI.

    Args:
        published_prefix: Published set prefix from :func:`published_set_prefix`.
        *paths: Optional paths inside the ODM project, such as :data:`ODM_STATS_PATH`.

    Returns:
        The project folder, or the given path inside it, with no trailing slash.
    """
    return "/".join([published_prefix.rstrip("/"), "derivatives/odm", *paths])


def odm_checkpoint_key(published_prefix: str, job_name: str) -> str:
    """Place the kept project of one failed ODM processor Job.

    Args:
        published_prefix: Published set prefix from :func:`published_set_prefix`.
        job_name: Kubernetes Job name of the failed processor.

    Returns:
        The checkpoint folder for that Job, with no trailing slash.
    """
    return f"{published_prefix.rstrip('/')}/derivatives/odm-checkpoints/{job_name}"


def odm_run_folder(run_token: str) -> str:
    """Return the folder name of one rerun below ``derivatives``.

    Args:
        run_token: Lowercase letters, digits, and inner hyphens, at most 40 characters.

    Returns:
        ``odm-<token>``.

    Raises:
        ValueError: If the token is not a safe folder name, or names the checkpoint folder.
    """
    if not _RUN_TOKEN.fullmatch(run_token) or run_token.startswith("checkpoints"):
        raise ValueError(f"ODM run token must be a short lowercase slug: {run_token!r}")
    return f"odm-{run_token}"


def odm_run_prefix(published_prefix: str, run_token: str) -> str:
    """Place the outputs of one rerun beside the published outputs of its set.

    The result takes the place of the published set prefix in the other helpers. So the rerun
    COG is ``<set>/derivatives/odm-<token>/odm_orthophoto.cog.tif``.

    Args:
        published_prefix: Published set prefix from :func:`published_set_prefix`.
        run_token: Token accepted by :func:`odm_run_folder`.

    Returns:
        The rerun folder, with no trailing slash.

    Raises:
        ValueError: If the token is not a safe folder name.
    """
    return f"{published_prefix.rstrip('/')}/derivatives/{odm_run_folder(run_token)}"


def published_cog_key(published_prefix: str) -> str:
    """Place the published orthophoto COG directly in its published set.

    Args:
        published_prefix: Published set prefix from :func:`published_set_prefix`.

    Returns:
        The COG object key.
    """
    return f"{published_prefix.rstrip('/')}/{PUBLISHED_COG_NAME}"


def published_prefix_of_cog(cog_key: str) -> str | None:
    """Find the published set that holds a published orthophoto COG.

    Args:
        cog_key: Object key or ``s3://`` URI from :func:`published_cog_key`.

    Returns:
        The published set prefix, or ``None`` when the location does not name a published COG.
    """
    prefix, separator, name = cog_key.rpartition("/")
    return prefix if separator and name == PUBLISHED_COG_NAME else None
