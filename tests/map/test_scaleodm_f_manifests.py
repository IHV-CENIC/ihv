"""Safety contracts for the approved F multispectral ODM publication jobs."""

from __future__ import annotations

from pathlib import Path

import yaml

from tests.support.k8s_manifest_support import manifest_documents, pod_spec_of


ROOT = Path(__file__).parents[2]
F_PREFIX = "IHV/SORTED/BLOCKS/F/2026-07-03/m3m/DJI_202607031233_004"
F_OUTPUT_PREFIX = F_PREFIX.replace("/SORTED/", "/PUBLISHED/")
F_COG_KEY = "IHV/PUBLISHED/BLOCKS/F/2026-07-03/m3m/DJI_202607031233_004/odm_orthophoto.cog.tif"


def _manifest(folder: str) -> dict:
    """Load the Job of one named ScaleODM folder of the map Kubernetes directory."""

    return yaml.safe_load((ROOT / "map/k8s" / folder / "job.yaml").read_text())


def _script(folder: str, name: str) -> str:
    """Return one script of a named ScaleODM folder of the map Kubernetes directory."""

    return (ROOT / "map/k8s" / folder / name).read_text()


def test_f_direct_odm_job_is_gpu_bounded_and_uploads_only_derivatives() -> None:
    """Bound the ODM Job to one GPU and upload only its derivative outputs."""

    folder = "scaleodm-direct-odm-f-202607031233"
    manifest = _manifest(folder)
    spec = pod_spec_of(manifest)
    process = spec["containers"][0]
    download, upload = _script(folder, "download.sh"), _script(folder, "upload.sh")

    assert manifest["metadata"]["namespace"] == "scaleodm"
    assert manifest["metadata"]["labels"]["ihv.cenic/dataset"] == "m3m-f-202607031233-004"
    assert spec["nodeSelector"]["feature.node.kubernetes.io/pci-10de.present"] == "true"
    assert process["resources"]["limits"]["nvidia.com/gpu"] == "1"
    assert "--max-concurrency 32" in _script(folder, "process.sh")
    assert F_PREFIX in download
    assert "- derivatives/**" in download
    assert f"{F_OUTPUT_PREFIX}/derivatives/odm/" in upload
    assert "ODM processing failed; skipping upload" in upload


def test_f_cog_job_preserves_the_orthophoto_contract_before_publication() -> None:
    """Check the COG size and band count, and skip publication when conversion fails."""

    folder = "scaleodm-fullres-cog-f-202607031233"
    manifest = _manifest(folder)
    download, cog, upload = (
        _script(folder, name) for name in ("download.sh", "cog.sh", "upload.sh")
    )

    assert manifest["metadata"]["namespace"] == "scaleodm"
    source_key = f"{F_OUTPUT_PREFIX}/derivatives/odm/odm_orthophoto/odm_orthophoto.tif"
    assert source_key in download
    assert "-of COG" in cog
    assert "COG size changed" in cog
    assert "COG band count changed" in cog
    assert F_COG_KEY in upload
    assert "COG conversion failed; skipping publication" in upload


def test_all_standalone_odm_manifests_separate_raw_inputs_from_outputs() -> None:
    """Exercise every runnable standalone template to catch paths missed by generators."""
    import re

    scripts = [
        (path, path.read_text()) for path in sorted((ROOT / "map/k8s").glob("scaleodm-*/*.sh"))
    ]
    for path in sorted((ROOT / "map/k8s").rglob("scaleodm-*.yaml")):
        for manifest in manifest_documents(path):
            if manifest.get("kind") != "Job":
                continue
            spec = pod_spec_of(manifest)
            for container in spec.get("initContainers", []) + spec.get("containers", []):
                scripts.append((path, "\n".join(container.get("args", []))))
    # The six ScaleODM folders hold three scripts each.
    assert len(scripts) >= 18
    for path, script in scripts:
        assert not re.search(r"IHV/SORTED/[^\s'\"]*/derivatives/", script), path
        assert "IHV/PUBLISHED/COG/BLOCKS/" not in script, path
        assert "IHV/PUBLISHED/COG/UGCS/" not in script, path
        assert "IHV/SORTED/MISSIONS/" not in script, path
