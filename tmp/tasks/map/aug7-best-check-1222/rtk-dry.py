(
    """Dry run of bind_published_rtk_summary on the production plan, before the publish.

Run with production-plan.json as PLAN_JSON first on stdin, as register_new.py runs:
    { echo 'PLAN_JSON = r"""
    "; cat production-plan.json; echo "
    """'; cat rtk-dry.py; } | python3 -
"""
)

import json
from ingestion.odm.sorted.rtk_summary import (
    bind_published_rtk_summary,
    _load_published_artifact,
)

CK = "s3://ihv-cenic/IHV/PUBLISHED/BLOCKS/B-North/2026-08-07/m3m/DJI_202608071204_002/derivatives/odm-checkpoints/map-odm-retry-drone-multispectral-20260807-b-north-dji-53df48fa/"


def loader(uri):
    name = uri.rsplit("/", 1)[1]
    return _load_published_artifact(CK + name)


plan = json.loads(PLAN_JSON)  # noqa: F821 - set by the plan prefix
bound = bind_published_rtk_summary(plan, bytes_loader=loader)
ev = bound["orthomosaic_products"][0]["processing_metadata"]["source_rtk_summary"]
print(json.dumps(ev, indent=1))
man = json.loads(loader("x/odm-metadata-source-sha256.json"))
print(
    "manifest photos", man.get("photos"), "schema", man.get("schema"), "keys", sorted(man)[:12]
)
