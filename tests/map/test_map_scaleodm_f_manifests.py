"""Safety contracts for the approved F multispectral ODM publication jobs."""

from __future__ import annotations

from pathlib import Path

import yaml

from tests.support.k8s_manifest_support import manifest_documents, pod_spec_of


ROOT = Path(__file__).parents[2]
F_PREFIX = "IHV/SORTED/BLOCKS/F/2026-07-03/m3m/DJI_202607031233_004"
F_OUTPUT_PREFIX = F_PREFIX.replace("/SORTED/", "/PUBLISHED/")
F_COG_KEY = "IHV/PUBLISHED/BLOCKS/F/2026-07-03/m3m/DJI_202607031233_004/odm_orthophoto.cog.tif"


def _manifest(name: str) -> dict:
    """Load one named ScaleODM manifest from the map Kubernetes directory."""

    return yaml.safe_load((ROOT / "map/k8s" / name).read_text())


def test_f_direct_odm_job_is_gpu_bounded_and_uploads_only_derivatives() -> None:
    """Bound the ODM Job to one GPU and upload only its derivative outputs."""

    manifest = _manifest("scaleodm-direct-odm-f-202607031233.yaml")
    spec = pod_spec_of(manifest)
    process, upload = spec["containers"]
    download = spec["initContainers"][0]

    assert manifest["metadata"]["namespace"] == "scaleodm"
    assert manifest["metadata"]["labels"]["ihv.cenic/dataset"] == "m3m-f-202607031233-004"
    assert spec["nodeSelector"]["feature.node.kubernetes.io/pci-10de.present"] == "true"
    assert process["resources"]["limits"]["nvidia.com/gpu"] == "1"
    assert "--max-concurrency 32" in process["args"][0]
    assert F_PREFIX in download["args"][0]
    assert "- derivatives/**" in download["args"][0]
    assert f"{F_OUTPUT_PREFIX}/derivatives/odm/" in upload["args"][0]
    assert "ODM processing failed; skipping upload" in upload["args"][0]


def test_f_cog_job_preserves_the_orthophoto_contract_before_publication() -> None:
    """Check the COG size and band count, and skip publication when conversion fails."""

    manifest = _manifest("scaleodm-fullres-cog-f-202607031233.yaml")
    spec = pod_spec_of(manifest)
    download = spec["initContainers"][0]
    cog, upload = spec["containers"]

    assert manifest["metadata"]["namespace"] == "scaleodm"
    source_key = f"{F_OUTPUT_PREFIX}/derivatives/odm/odm_orthophoto/odm_orthophoto.tif"
    assert source_key in download["args"][0]
    assert "-of COG" in cog["args"][0]
    assert "COG size changed" in cog["args"][0]
    assert "COG band count changed" in cog["args"][0]
    assert F_COG_KEY in upload["args"][0]
    assert "COG conversion failed; skipping publication" in upload["args"][0]


def test_all_standalone_odm_manifests_separate_raw_inputs_from_outputs() -> None:
    """Exercise every runnable standalone template to catch paths missed by generators."""
    import re

    for path in sorted((ROOT / "map/k8s").glob("scaleodm-*.yaml")):
        for manifest in manifest_documents(path):
            if manifest.get("kind") != "Job":
                continue
            spec = pod_spec_of(manifest)
            for container in spec.get("initContainers", []) + spec.get("containers", []):
                script = "\n".join(container.get("args", []))
                assert not re.search(r"IHV/SORTED/[^\s'\"]*/derivatives/", script), path
                assert "IHV/PUBLISHED/COG/BLOCKS/" not in script, path
                assert "IHV/PUBLISHED/COG/UGCS/" not in script, path
                assert "IHV/SORTED/MISSIONS/" not in script, path
