"""Render each direct-ODM stage Job and print its us-west rule, for image qualification.

Usage: python probe.py (inside the Dagster image, with the registry mounted)
Prints one line per Job: name, the us-west rule (required or preferred), and the count of
us-west rules. Exits 1 when a Job has a rule that differs from the expected one.
"""

from ingestion.odm.direct.batch_process_job import build_direct_odm_job
from ingestion.odm.direct.batch_transfer_jobs import build_direct_odm_transfer_job
from ingestion.odm.direct.fullres_cog_jobs import build_fullres_cog_job
from ingestion.odm.direct.local_job import build_local_odm_job, build_local_odm_metadata_job
from ingestion.odm.direct.metadata_job import build_odm_metadata_job
from ingestion.odm.direct.retry_jobs import build_retry_metadata_job, build_retry_processor

WEST = {"key": "topology.kubernetes.io/region", "operator": "In", "values": ["us-west"]}
ENTRY = {
    "asset_class": "drone_multispectral",
    "dataset_id": "drone-multispectral-20260108-h4-dji-202601081557-002",
    "set_prefix": "IHV/SORTED/BLOCKS/H4/2026-01-08/m3m/DJI_202601081557_002",
}
LOCAL = {
    "dataset_id": "rgb-example",
    "set_prefix": "IHV/SORTED/example",
    "asset_class": "drone_rgb_image",
    "file_count": 141,
    "total_size": 8 * 1024**3,
    "source_image_scope": "root_native_only",
}
NODE_LOCAL = {**LOCAL, "workspace_mode": "node_local"}
COG = {
    "odm_orthophoto_uri": "s3://ihv-cenic/IHV/PUBLISHED/example/odm_orthophoto.tif",
    "storage_uri": "s3://ihv-cenic/IHV/PUBLISHED/example/odm_orthophoto.cog.tif",
}
JOBS = {
    "metadata": ("required", lambda: build_odm_metadata_job(ENTRY, batch_id="probe")),
    "processor": ("required", lambda: build_direct_odm_job(ENTRY, batch_id="probe")),
    "download": (
        "required",
        lambda: build_direct_odm_transfer_job(
            ENTRY, stage="source-download", batch_id="probe"
        ),
    ),
    "upload": (
        "required",
        lambda: build_direct_odm_transfer_job(
            ENTRY, stage="workspace-upload", batch_id="probe"
        ),
    ),
    "local metadata": (
        "preferred",
        lambda: build_local_odm_metadata_job(
            NODE_LOCAL, batch_id="probe", job_name="map-odm-metadata-rgb-example-probe"
        ),
    ),
    "local processor": ("preferred", lambda: build_local_odm_job(LOCAL, batch_id="probe")),
    "cog": ("preferred", lambda: build_fullres_cog_job(ENTRY, COG, batch_id="probe")),
    "retry processor": (
        "required",
        lambda: build_retry_processor(
            ENTRY,
            retry_token="probe",
            previous_job_name="map-odm-probe",
            excluded_node="x.org",
        ),
    ),
    "retry local processor": (
        "preferred",
        lambda: build_retry_processor(
            NODE_LOCAL,
            retry_token="probe",
            previous_job_name="map-local-odm-probe",
            excluded_node="x.org",
        ),
    ),
    "retry metadata": (
        "required",
        lambda: build_retry_metadata_job(
            ENTRY, job_name="map-odm-metadata-probe-retry", excluded_node="x.org"
        ),
    ),
    "retry local metadata": (
        "preferred",
        lambda: build_retry_metadata_job(
            NODE_LOCAL, job_name="map-odm-metadata-rgb-example-retry", excluded_node="x.org"
        ),
    ),
}
failed = 0
for name, (expected, build) in JOBS.items():
    affinity = build()["spec"]["template"]["spec"]["affinity"]["nodeAffinity"]
    terms = affinity["requiredDuringSchedulingIgnoredDuringExecution"]["nodeSelectorTerms"]
    required = sum(term["matchExpressions"].count(WEST) for term in terms)
    preferred = sum(
        rule["preference"]["matchExpressions"].count(WEST)
        for rule in affinity.get("preferredDuringSchedulingIgnoredDuringExecution", [])
    )
    hosts = sum(
        len(e["values"])
        for term in terms
        for e in term["matchExpressions"]
        if e["key"] == "kubernetes.io/hostname"
    )
    rule = "required" if (required, preferred) == (1, 0) else "preferred"
    if (required, preferred) not in {(1, 0), (0, 1)} or rule != expected:
        rule, failed = f"WRONG required={required} preferred={preferred}", failed + 1
    print(f"{name}: {rule} (expected {expected}), {hosts} excluded hostnames")
raise SystemExit(1 if failed else 0)
