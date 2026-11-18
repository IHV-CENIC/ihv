"""Protect source closure and mounted package identity for report readback."""

import json
from pathlib import Path

import yaml

from storage.recovery.report_readback_bundle import (
    READBACK_SOURCE_PATHS,
    build_readback_configmap,
    main,
)

ROOT = Path(__file__).resolve().parents[2]


def test_bundle_matches_exact_job_sources_and_immutable_delivery():
    """Stage maintained bytes for every mounted file, including the regular package root."""
    bundle = build_readback_configmap()
    job = yaml.safe_load(
        (ROOT / "storage/k8s/regional-s3-report-readback.job.yaml").read_text()
    )
    pod = job["spec"]["template"]["spec"]
    mount = next(v["configMap"] for v in pod["volumes"] if v["name"] == "readback")
    assert bundle["immutable"] is True
    assert bundle["metadata"] == {
        "namespace": job["metadata"]["namespace"],
        "name": mount["name"],
    }
    assert {item["key"]: item["path"] for item in mount["items"]} == READBACK_SOURCE_PATHS
    assert set(bundle["data"]) == set(READBACK_SOURCE_PATHS)
    for key, relative in READBACK_SOURCE_PATHS.items():
        assert bundle["data"][key].encode() == (ROOT / relative).read_bytes()


def test_bundle_cli_renders_complete_sources_without_cluster_access(capsys):
    """Produce the exact source object with a caller-selected immutable resource name."""
    assert main(["--name", "readback-isolated-preflight"]) == 0
    assert json.loads(capsys.readouterr().out) == build_readback_configmap(
        "readback-isolated-preflight"
    )
