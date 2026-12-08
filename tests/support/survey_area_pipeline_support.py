"""Share the tick context and the activation policy of the survey-area pipeline tests."""

import json
from pathlib import Path

from ingestion.odm.direct_odm_batch_entry import DirectOdmBatchEntryContext


def context(root: Path, submit: bool = True) -> DirectOdmBatchEntryContext:
    """Return a local tick context that keeps its reports and catalog under ``root``."""
    return DirectOdmBatchEntryContext(
        metadata={},
        report_directory=root,
        batch_id="legacy",
        submit=submit,
        store_kind="local",
        store_root=root / "catalog",
        titiler_url="http://tiles",
        batch_api=object(),
    )


def policy(root: Path, **changes: object) -> None:
    """Write the test activation policy with any changed or added settings."""
    settings = dict(
        schema_version=1,
        enabled=True,
        approved_by="test-operator",
        bucket="ihv-cenic",
        processing_revision="v1",
        seed_prefixes=[],
    )
    (root / "survey-area-policy.json").write_text(json.dumps({**settings, **changes}))


__all__ = ["context", "policy"]
