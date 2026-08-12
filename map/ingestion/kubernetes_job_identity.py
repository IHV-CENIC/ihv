"""Build shared Kubernetes identity for map-ingestion batch stages.

Direct-ODM, full-resolution COG, and I360 renderers use these helpers for deterministic Job
names and labels while retaining their own pipeline and resource-profile decisions.
"""

from __future__ import annotations

import hashlib
import re


def kubernetes_slug(value: str) -> str:
    """Normalize a value for Kubernetes Job names and label values.

    Args:
        value: Source identifier to normalize.

    Returns:
        Lowercase ASCII text with non-alphanumeric runs replaced by one hyphen.
    """

    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def bounded_kubernetes_job_name(
    prefix: str,
    value: str,
    *,
    hash_value: str | None = None,
) -> str:
    """Build a bounded Job name that remains distinct after value-slug truncation.

    Args:
        prefix: Pipeline- and stage-specific Job-name prefix.
        value: Value rendered as the readable Job-name slug.
        hash_value: Optional value that determines the collision-prevention digest. This allows
            batch-scoped retries to keep a readable dataset slug.

    Returns:
        A DNS-compatible Kubernetes Job name no longer than 63 characters.
    """

    slug = kubernetes_slug(value)
    digest_source = hash_value if hash_value is not None else value
    digest = hashlib.sha1(digest_source.encode("utf-8")).hexdigest()[:8]
    return f"{prefix}-{slug[: 53 - len(prefix)]}-{digest}".rstrip("-")


def kubernetes_stage_labels(
    application_name: str,
    batch_id: str,
    dataset_id: str,
    stage: str,
    *,
    resource_profile: str | None = None,
) -> dict[str, str]:
    """Return common identity and optional resource-profile labels for a batch Job stage.

    Args:
        application_name: Stable ``app.kubernetes.io/name`` value for one pipeline.
        batch_id: Manifest batch identifier.
        dataset_id: Source dataset identifier.
        stage: Pipeline-stage identifier.
        resource_profile: Optional scheduler-facing profile selected by the calling pipeline.

    Returns:
        Labels shared by the Job and its Pod template. The resource-profile label is omitted
        when the stage has no profile selection.
    """

    labels = {
        "app.kubernetes.io/name": application_name,
        "ihv.cenic/batch": kubernetes_slug(batch_id)[:63],
        "ihv.cenic/dataset": kubernetes_slug(dataset_id)[:63],
        "ihv.cenic/stage": stage,
    }
    if resource_profile is not None:
        labels["ihv.cenic/resource-profile"] = resource_profile
    return labels


__all__ = [
    "bounded_kubernetes_job_name",
    "kubernetes_slug",
    "kubernetes_stage_labels",
]
