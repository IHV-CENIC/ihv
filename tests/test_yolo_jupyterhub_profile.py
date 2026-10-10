"""Regression tests for the YOLO JupyterHub profile assets."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Any
from unittest.mock import patch
from zipfile import ZipFile

import yaml


REPO_ROOT = Path(__file__).resolve().parents[1]
CUSTOM_PROFILE_IMAGES = {
    "YOLO": (
        "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/yolo-jupyterhub@"
        "sha256:1aa168efa41b8eb8ab268c453ed90fe3652c59df32babfb4ab30f8e449f93ea0"
    ),
    "SAM3": (
        "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/sam3-jupyterhub@"
        "sha256:20fcd296ed74150d42de26a5dab9319bd9257394cbca6354b9e45a17176f30b7"
    ),
    "Nerfstudio": (
        "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/nerfstudio-jupyterhub@"
        "sha256:1a6b912c7335e170bae2f04d9f79ec52c4cea1a9f95242147a6c15ea19426cf7"
    ),
}


def _normalized_dockerfile(source: str) -> tuple[str, ...]:
    """Return functional Dockerfile lines without presentation-only differences."""

    return tuple(
        re.sub(r"\s+", " ", line.strip())
        for line in source.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    )


def test_profile_build_jobs_embed_the_canonical_dockerfiles() -> None:
    """Prevent standalone cluster builds from drifting from local image definitions."""

    for profile_name in ("yolo", "sam3", "nerfstudio"):
        dockerfile = (REPO_ROOT / f"notebooks/Dockerfile.{profile_name}-jupyterhub").read_text(
            encoding="utf-8"
        )
        build_job = _load_yaml(
            REPO_ROOT / f"notebooks/k8s/build-{profile_name}-jupyterhub.job.yaml"
        )
        writer = next(
            argument
            for container in build_job["spec"]["template"]["spec"]["initContainers"]
            for argument in container.get("args", [])
            if "cat > /workspace/Dockerfile <<'EOF'" in argument
        )
        embedded = writer.split("cat > /workspace/Dockerfile <<'EOF'\n", 1)[1].split(
            "\nEOF", 1
        )[0]

        assert _normalized_dockerfile(embedded) == _normalized_dockerfile(dockerfile)


def _load_yaml(path: Path) -> dict[str, Any]:
    """Load one repository YAML file."""
    return yaml.safe_load(path.read_text())


def _profile(display_name: str) -> dict[str, Any]:
    """Return one JupyterHub profile from the Helm values file."""
    config = _load_yaml(REPO_ROOT / "notebooks" / "config.yaml")
    profiles = config["singleuser"]["profileList"]
    return next(profile for profile in profiles if profile["display_name"] == display_name)


def _profile_storage(
    override: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Collect inherited shared storage and additive profile storage."""
    storage = _load_yaml(REPO_ROOT / "notebooks" / "config.yaml")["singleuser"]["storage"]
    volumes = {volume["name"]: volume for volume in storage["extraVolumes"]}
    mounts = {mount["name"]: mount for mount in storage["extraVolumeMounts"]}
    volumes.update(override.get("volumes", {}))
    mounts.update(override.get("volume_mounts", {}))
    return list(volumes.values()), list(mounts.values())


def test_gpu_profiles_extend_inherited_home_storage() -> None:
    """Profile overrides must merge with chart-generated home and shared mounts."""
    for name in ("YOLO", "SAM3"):
        override = _profile(name)["kubespawner_override"]
        for setting in ("volumes", "volume_mounts"):
            assert isinstance(override[setting], dict), (
                f"{name}: {setting} replaces home storage"
            )
            assert "ihv-data-cephfs" not in override[setting]
            assert all(value["name"] == key for key, value in override[setting].items())


def test_gpu_profiles_reject_unsupported_devices_without_relaxing_west_placement() -> None:
    """Exercise both Kubernetes affinity branches against observed GPU architectures."""
    config = _load_yaml(REPO_ROOT / "notebooks" / "config.yaml")["singleuser"]

    def matches(term: dict[str, Any], labels: dict[str, str]) -> bool:
        for expression in term["matchExpressions"]:
            value = labels.get(expression["key"])
            if value is None:
                return False
            if expression["operator"] == "In":
                if value not in expression["values"]:
                    return False
            elif expression["operator"] == "NotIn":
                if value in expression["values"]:
                    return False
            elif expression["operator"] == "Gt":
                if int(value) <= int(expression["values"][0]):
                    return False
            else:
                raise AssertionError("Unsupported affinity operator")
        return True

    cases = [(5, 2, False), (6, 1, False), (7, 0, False), (7, 5, True)]
    cases += [(8, 0, True), (8, 6, True), (8, 9, True), (9, 0, True), (12, 0, True)]
    for profile in ("YOLO", "SAM3"):
        terms = _profile(profile)["kubespawner_override"].get(
            "node_affinity_required", config["extraNodeAffinity"]["required"]
        )
        for major, minor, supported in cases:
            for region in ("us-west", "us-east"):
                labels = {
                    "kubernetes.io/hostname": "healthy-gpu.example",
                    "topology.kubernetes.io/region": region,
                    "nvidia.com/gpu.compute.major": str(major),
                    "nvidia.com/gpu.compute.minor": str(minor),
                }
                accepted = any(matches(term, labels) for term in terms)
                assert accepted == (supported and region == "us-west"), (
                    profile,
                    labels,
                )
        assert not any(
            matches(term, {"topology.kubernetes.io/region": "us-west"}) for term in terms
        )
        for major, minor in [(7, 5), (8, 9)]:
            bad_node = {
                "kubernetes.io/hostname": "nautilus-it-gpu05.fullerton.edu",
                "topology.kubernetes.io/region": "us-west",
                "nvidia.com/gpu.compute.major": str(major),
                "nvidia.com/gpu.compute.minor": str(minor),
            }
            assert not any(matches(term, bad_node) for term in terms), profile


def test_all_profiles_use_west_shared_media_read_only() -> None:
    """Check inherited and explicit mounts without moving notebook home storage."""
    config = _load_yaml(REPO_ROOT / "notebooks" / "config.yaml")["singleuser"]
    storage = config["storage"]
    assert storage["dynamic"]["storageClass"] == "rook-ceph-block"
    assert storage["homeMountPath"] == "/home/jovyan"
    for profile in config["profileList"]:
        override = profile.get("kubespawner_override", {})
        volumes, mounts = _profile_storage(override)
        shared = next(volume for volume in volumes if volume["name"] == "ihv-data-cephfs")
        mount = next(mount for mount in mounts if mount["name"] == "ihv-data-cephfs")
        assert shared["persistentVolumeClaim"]["claimName"] == "ihv-data-cephfs-west-v1"
        assert mount["mountPath"] == "/home/shared/ihv-data"
        assert mount["readOnly"] is True


def test_jupyterhub_server_options_groups_ihv_and_nrp_profiles() -> None:
    """Keep the Server Options page split into IHV and NRP profile groups."""
    config = _load_yaml(REPO_ROOT / "notebooks" / "config.yaml")
    profiles = config["singleuser"]["profileList"]

    groups = {profile["display_name"]: profile.get("profile_group") for profile in profiles}

    assert groups["YOLO"] == "IHV"
    assert groups["SAM3"] == "IHV"
    assert groups["Nerfstudio"] == "IHV"
    assert all(group in {"IHV", "NRP"} for group in groups.values())
    assert {name for name, group in groups.items() if group == "IHV"} == {
        "YOLO",
        "SAM3",
        "Nerfstudio",
        "Sensor Data",
    }


def test_jupyter_profiles_use_current_stable_upstream_images() -> None:
    """Keep upstream notebook profiles on the reviewed current snapshot or release."""

    config = _load_yaml(REPO_ROOT / "notebooks" / "config.yaml")
    expected_images = {
        "Scipy": "quay.io/jupyter/scipy-notebook:2026-08-17",
        "R": "quay.io/jupyter/r-notebook:2026-08-17",
        "Julia": "quay.io/jupyter/julia-notebook:2026-08-17",
        "Tensorflow": "quay.io/jupyter/tensorflow-notebook:cuda-2026-08-17",
        "Pytorch": "quay.io/jupyter/pytorch-notebook:cuda12-2026-08-17",
        "Datascience (scipy, Julia, R)": ("quay.io/jupyter/datascience-notebook:2026-08-17"),
        "Pyspark": "quay.io/jupyter/pyspark-notebook:2026-08-17",
        "All Spark": "quay.io/jupyter/all-spark-notebook:2026-08-17",
    }

    assert {
        name: _profile(name)["kubespawner_override"]["image_spec"] for name in expected_images
    } == expected_images
    assert config["singleuser"]["image"] == {
        "name": "quay.io/jupyter/scipy-notebook",
        "tag": "2026-08-17",
    }


def test_jupyterhub_uses_grouped_kubespawner_profile_form() -> None:
    """Keep KubeSpawner pointed at the grouped Server Options form template."""
    config = _load_yaml(REPO_ROOT / "notebooks" / "config.yaml")
    extra_files = config["hub"]["extraFiles"]
    form = extra_files["kubespawner-profile-form"]
    template = form["stringData"]
    extra_config = "\n".join(config["hub"]["extraConfig"].values())

    assert form["mountPath"].endswith("/kubespawner-profile-form/form.html")
    assert "IHV containers" in template
    assert "NRP default containers" in template
    assert 'selectattr("profile_group", "equalto", group_id)' in template
    assert "additional_profile_form_template_paths" in extra_config
    assert "/usr/local/share/jupyterhub/kubespawner-profile-form" in extra_config


def test_jupyterhub_overlays_the_corrected_server_action_schema() -> None:
    """Keep the stable Hub image free of its upstream event-schema coercion warning."""

    config = _load_yaml(REPO_ROOT / "notebooks" / "config.yaml")
    schema = config["hub"]["extraFiles"]["jupyterhub-server-actions-schema"]
    parsed_schema = yaml.safe_load(schema["stringData"])

    assert schema["mountPath"].endswith("/jupyterhub/event-schemas/server-actions/v1.yaml")
    assert parsed_schema["$id"] == (
        "https://schema.jupyter.org/jupyterhub/events/server-action"
    )
    assert parsed_schema["version"] == "1"


def test_custom_profiles_and_smoke_pods_share_immutable_release_images() -> None:
    """Keep each check pod on the exact image selected by its production profile."""

    for profile_name, expected_image in CUSTOM_PROFILE_IMAGES.items():
        profile = _profile(profile_name)["kubespawner_override"]
        check_name = profile_name.lower()
        check_pod = _load_yaml(
            REPO_ROOT / f"notebooks/k8s/check-{check_name}-jupyterhub-env.pod.yaml"
        )

        assert profile["image_spec"] == expected_image
        assert check_pod["spec"]["containers"][0]["image"] == expected_image


def test_yolo_profile_mounts_cvat_and_ihv_data() -> None:
    """Keep the YOLO profile wired to both shared CephFS data claims."""
    override = _profile("YOLO")["kubespawner_override"]

    assert override["image_spec"] == CUSTOM_PROFILE_IMAGES["YOLO"]
    assert override["image_pull_secrets"] == ["gitlab-registry-push"]
    assert override["extra_resource_limits"]["nvidia.com/gpu"] == "1"
    assert override["extra_resource_guarantees"]["nvidia.com/gpu"] == "1"

    volumes, volume_mounts = _profile_storage(override)
    claims = {
        volume["name"]: volume["persistentVolumeClaim"]["claimName"]
        for volume in volumes
        if "persistentVolumeClaim" in volume
    }
    assert claims == {
        "ihv-data-cephfs": "ihv-data-cephfs-west-v1",
        "cvat-backend-data": "cvat-backend-data-west-v1",
    }
    mounts = {mount["name"]: mount for mount in volume_mounts}
    assert mounts["ihv-data-cephfs"]["mountPath"] == "/home/shared/ihv-data"
    assert mounts["ihv-data-cephfs"]["readOnly"] is True
    assert mounts["cvat-backend-data"]["mountPath"] == "/home/shared/cvat-data"
    assert mounts["cvat-backend-data"]["readOnly"] is True

    env = override["environment"]
    assert env["NOTEBOOK_DATA_ROOT"] == "/home/shared/ihv-data"
    assert env["CVAT_DATA_ROOT"] == "/home/shared/cvat-data"
    assert env["YOLO_DATASET_YAML"] == "/home/shared/cvat-data/yolo-dataset/data.yaml"


def test_yolo_build_stages_tracked_notebooks_for_a_visible_home_symlink() -> None:
    """Keep the image-build notebook source and JupyterLab entrypoint aligned."""
    notebooks_dir = REPO_ROOT / "notebooks"
    sync_script = (notebooks_dir / "sync_profile_notebooks.sh").read_text()
    dockerfile = (notebooks_dir / "Dockerfile.yolo-jupyterhub").read_text()
    build_job = (notebooks_dir / "k8s" / "build-yolo-jupyterhub.job.yaml").read_text()

    for notebook_name in (
        "ultralytics_yolov8_quickstart_workflow.ipynb",
        "yolo_training_inference_workflow.ipynb",
        "yolov8_custom_object_detection_workflow.ipynb",
        "yolo26_vineyard_semantic_workflow.ipynb",
        "vineyard_semantic_dataset.py",
    ):
        assert notebook_name in sync_script
    assert 'create configmap "${CONFIGMAP_NAME}"' in sync_script
    assert "--dry-run=client" in sync_script
    assert "apply -f -" in sync_script
    assert sync_script.count("kubectl -n") == 2
    for source in (dockerfile, build_job):
        assert (
            "COPY *.ipynb vineyard_semantic_dataset.py /usr/local/share/ihv-notebooks/"
            in source
        )
        assert "ln -sfnT /usr/local/share/ihv-notebooks /home/jovyan/ihv-notebooks" in source
    assert "cp /source-notebooks/*.ipynb /workspace/" in build_job
    assert "cp /source-notebooks/vineyard_semantic_dataset.py /workspace/" in build_job
    assert "cuda12-2026-08-17" in dockerfile
    assert 'kubectl_version="v1.34.10"' in dockerfile
    assert "ultralytics==8.4.121" in dockerfile
    assert "opencv-python==5.0.0.93" in dockerfile
    assert "opencv-python-headless" not in dockerfile
    assert "ultralytics==8.4.121" in build_job
    assert "name: yolo-profile-notebooks" in build_job


def test_sam3_profile_mounts_data_and_hf_token() -> None:
    """Keep the SAM3 profile wired to shared data and gated-model credentials."""
    override = _profile("SAM3")["kubespawner_override"]

    assert override["image_spec"] == CUSTOM_PROFILE_IMAGES["SAM3"]
    assert override["image_pull_secrets"] == ["gitlab-registry-push"]
    assert override["extra_resource_limits"]["nvidia.com/gpu"] == "1"
    assert override["extra_resource_guarantees"]["nvidia.com/gpu"] == "1"

    volumes, volume_mounts = _profile_storage(override)
    claims = {
        volume["name"]: volume["persistentVolumeClaim"]["claimName"]
        for volume in volumes
        if "persistentVolumeClaim" in volume
    }
    assert claims == {
        "ihv-data-cephfs": "ihv-data-cephfs-west-v1",
        "cvat-backend-data": "cvat-backend-data-west-v1",
    }
    secrets = {
        volume["name"]: volume["secret"]["secretName"]
        for volume in volumes
        if "secret" in volume
    }
    assert secrets == {"huggingface-token": "huggingface-token"}

    mounts = {mount["name"]: mount for mount in volume_mounts}
    assert mounts["ihv-data-cephfs"]["mountPath"] == "/home/shared/ihv-data"
    assert mounts["ihv-data-cephfs"]["readOnly"] is True
    assert mounts["cvat-backend-data"]["mountPath"] == "/home/shared/cvat-data"
    assert mounts["cvat-backend-data"]["readOnly"] is True
    assert mounts["huggingface-token"]["mountPath"] == "/home/shared/huggingface"
    assert mounts["huggingface-token"]["readOnly"] is True

    env = override["environment"]
    assert env["SAM3_MODEL_DIR"] == "/home/shared/ihv-data/models/sam3"
    assert env["HF_TOKEN_FILE"] == "/home/shared/huggingface/HF_TOKEN"


def test_yolo_notebook_has_training_and_inference_cells() -> None:
    """Keep the tracked YOLO notebook valid and pointed at the mounted data roots."""
    notebook = json.loads(
        (REPO_ROOT / "notebooks" / "yolo_training_inference_workflow.ipynb").read_text()
    )
    sources = ["".join(cell.get("source", [])) for cell in notebook["cells"]]

    assert notebook["nbformat"] == 4
    assert notebook["metadata"]["kernelspec"]["name"] == "python3"
    assert any("NOTEBOOK_DATA_ROOT" in source for source in sources)
    assert any("CVAT_DATA_ROOT" in source for source in sources)
    assert any("model.train" in source for source in sources)
    assert any("predict_model.predict" in source for source in sources)
    assert any("torch.cuda.empty_cache" in source for source in sources)


def test_yolo_home_export_selects_absolute_paths_in_the_current_kernel(
    tmp_path: Path,
) -> None:
    """Run the documented export before selection without changing shared inputs."""
    notebook = json.loads(
        (REPO_ROOT / "notebooks/yolo_training_inference_workflow.ipynb").read_text()
    )
    home = tmp_path / "home"
    home.mkdir()
    shared_yaml = tmp_path / "shared.yaml"
    shared_yaml.write_text("path: /read-only/shared\ntrain: train.txt\n")
    shared_before = shared_yaml.read_bytes()
    with ZipFile(home / "cvat-yolo-export.zip", "w") as archive:
        archive.writestr("data.yaml", "train: train.txt\nval: val.txt\nnames: [vine]\n")
        for split in ("train", "val"):
            archive.writestr(f"{split}.txt", f"images/{split}/vine.jpg\n")
            archive.writestr(f"images/{split}/vine.jpg", b"fixture image")
    instructions = "".join(notebook["cells"][4]["source"])
    preparation = re.findall(r"```python\n(.*?)\n```", instructions, re.DOTALL)
    assert len(preparation) == 1
    kernel: dict[str, Any] = {}
    with (
        patch.object(Path, "home", return_value=home),
        patch.dict(
            os.environ,
            {"YOLO_DATASET_YAML": str(shared_yaml), "YOLO_RUNS_ROOT": str(home / "runs")},
        ),
    ):
        exec("".join(notebook["cells"][1]["source"]), kernel)
        assert kernel["DATASET_YAML"] == shared_yaml
        exec(preparation[0], kernel)
        exec("".join(notebook["cells"][5]["source"]), kernel)
    root = home / "datasets/cvat-yolo-export"
    assert kernel["DATASET_YAML"] == root / "data.yaml"
    assert yaml.safe_load((root / "data.yaml").read_text())["path"] == str(root)
    for split in ("train", "val"):
        listed = Path((root / f"{split}.txt").read_text().strip())
        assert listed.is_absolute() and listed == root / f"images/{split}/vine.jpg"
        assert listed.read_bytes() == b"fixture image"
    assert shared_yaml.read_bytes() == shared_before


def test_yolo_reference_notebooks_are_cluster_local_and_dry_run_safe() -> None:
    """Keep the added YOLO reference notebooks runnable without a required dataset."""
    notebook_paths = [
        REPO_ROOT / "notebooks" / "yolov8_custom_object_detection_workflow.ipynb",
        REPO_ROOT / "notebooks" / "ultralytics_yolov8_quickstart_workflow.ipynb",
    ]
    for notebook_path in notebook_paths:
        notebook = json.loads(notebook_path.read_text())
        sources = ["".join(cell.get("source", [])) for cell in notebook["cells"]]

        assert notebook["nbformat"] == 4
        assert notebook["metadata"]["kernelspec"]["name"] == "python3"
        assert any("from ultralytics import YOLO" in source for source in sources)
        assert any("YOLO_RUNS_ROOT" in source for source in sources)
        assert any(
            "DRY_RUN" in source or "YOLO_RUN_QUICKSTART_PREDICT" in source
            for source in sources
        )


def test_yolo26_vineyard_semantic_notebook_has_a_review_gated_workflow() -> None:
    """Keep semantic pre-annotation separate from later instance-label truth."""
    notebook = json.loads(
        (REPO_ROOT / "notebooks" / "yolo26_vineyard_semantic_workflow.ipynb").read_text()
    )
    sources = ["".join(cell.get("source", [])) for cell in notebook["cells"]]
    combined = "\n".join(sources)

    assert notebook["nbformat"] == 4
    assert notebook["metadata"]["kernelspec"]["name"] == "python3"
    assert "yolo26m-sem.pt" in combined
    assert "YOLO_RUN_SEMANTIC_TRAIN" in combined
    assert "YOLO_RUN_SEMANTIC_PREDICT" in combined
    assert "validate_review_manifest" in combined
    assert "block/date" in combined
    assert "not an instance label generator" in combined
    expected_labels = ("canopy", "ground_soil", "sky_road", "trellis_row")
    assert all(label in combined for label in expected_labels)


def test_vineyard_semantic_dataset_contract_rejects_block_date_leakage(tmp_path: Path) -> None:
    """Validate the checked-in semantic template before spending GPU time on training."""
    validator = REPO_ROOT / "notebooks" / "vineyard_semantic_dataset.py"
    dataset_yaml = REPO_ROOT / "yolo" / "vineyard-semantic.dataset.yaml"
    manifest = REPO_ROOT / "yolo" / "vineyard-semantic.sample-manifest.example.jsonl"

    valid = subprocess.run(
        [
            sys.executable,
            str(validator),
            str(dataset_yaml),
            str(manifest),
            "--skip-file-check",
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert valid.returncode == 0, valid.stderr
    assert "2 samples in 2 block/date groups across train, val" in valid.stdout

    leaking_records = manifest.read_text().splitlines()
    leaking = json.loads(leaking_records[1])
    leaking["block_id"] = "block-a"
    leaking["capture_date"] = "2026-06-15"
    leaking_path = tmp_path / "leaking-review-manifest.jsonl"
    leaking_path.write_text(leaking_records[0] + "\n" + json.dumps(leaking) + "\n")
    leaked = subprocess.run(
        [
            sys.executable,
            str(validator),
            str(dataset_yaml),
            str(leaking_path),
            "--skip-file-check",
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert leaked.returncode != 0
    assert "leaks across" in leaked.stderr


def test_sam3_notebook_has_training_and_inference_cells() -> None:
    """Keep the tracked SAM3 notebook valid and pointed at the mounted data roots."""
    notebook = json.loads(
        (REPO_ROOT / "notebooks" / "sam3_training_inference_workflow.ipynb").read_text()
    )
    sources = ["".join(cell.get("source", [])) for cell in notebook["cells"]]

    assert notebook["nbformat"] == 4
    assert notebook["metadata"]["kernelspec"]["name"] == "python3"
    assert any("SAM3_MODEL_DIR" in source for source in sources)
    assert any("HF_TOKEN_FILE" in source for source in sources)
    assert any("AutoModel" in source for source in sources)
    assert any("post_process_masks" in source for source in sources)
    assert any("train_loader" in source for source in sources)


def test_yolo_build_and_check_manifests_use_profile_image_and_mounts() -> None:
    """Keep the build/check manifests aligned with the JupyterHub profile image."""
    build_job = _load_yaml(REPO_ROOT / "notebooks" / "k8s" / "build-yolo-jupyterhub.job.yaml")
    check_pod = _load_yaml(
        REPO_ROOT / "notebooks" / "k8s" / "check-yolo-jupyterhub-env.pod.yaml"
    )

    init_args = [
        arg
        for container in build_job["spec"]["template"]["spec"]["initContainers"]
        for arg in container.get("args", [])
    ]
    assert any("yolo-jupyterhub:latest" in arg for arg in init_args)
    assert any("ultralytics==8.4.121" in arg for arg in init_args)
    assert any("numpy==2.4.6" in arg for arg in init_args)
    assert any("opencv-python==5.0.0.93" in arg for arg in init_args)

    check_container = check_pod["spec"]["containers"][0]
    assert check_container["image"] == _profile("YOLO")["kubespawner_override"]["image_spec"]
    assert "ultralytics" in check_container["args"][0]
    assert "/usr/local/share/ihv-notebooks" in check_container["args"][0]
    for notebook_name in (
        "ultralytics_yolov8_quickstart_workflow.ipynb",
        "yolo_training_inference_workflow.ipynb",
        "yolov8_custom_object_detection_workflow.ipynb",
        "yolo26_vineyard_semantic_workflow.ipynb",
        "vineyard_semantic_dataset.py",
    ):
        assert notebook_name in check_container["args"][0]
    assert check_container["resources"] == {
        "requests": {"cpu": "1", "memory": "2Gi"},
        "limits": {"cpu": "1", "memory": "2Gi"},
    }

    claims = {
        volume["name"]: volume["persistentVolumeClaim"]["claimName"]
        for volume in check_pod["spec"]["volumes"]
    }
    assert claims["ihv-data-cephfs"] == "ihv-data-cephfs-west-v1"
    assert claims["cvat-backend-data"] == "cvat-backend-data-west-v1"


def test_sam3_build_and_check_manifests_use_profile_image_mounts_and_token() -> None:
    """Keep the SAM3 build/check manifests aligned with the JupyterHub profile image."""
    build_job = _load_yaml(REPO_ROOT / "notebooks" / "k8s" / "build-sam3-jupyterhub.job.yaml")
    check_pod = _load_yaml(
        REPO_ROOT / "notebooks" / "k8s" / "check-sam3-jupyterhub-env.pod.yaml"
    )

    init_args = [
        arg
        for container in build_job["spec"]["template"]["spec"]["initContainers"]
        for arg in container.get("args", [])
    ]
    assert any("sam3-jupyterhub:latest" in arg for arg in init_args)
    assert any("transformers==5.15.0" in arg for arg in init_args)
    assert any("huggingface-hub==1.28.0" in arg for arg in init_args)
    assert any("accelerate==1.14.0" in arg for arg in init_args)
    assert any("opencv-python-headless==5.0.0.93" in arg for arg in init_args)

    check_container = check_pod["spec"]["containers"][0]
    assert check_container["image"] == _profile("SAM3")["kubespawner_override"]["image_spec"]
    assert "AutoModel" in check_container["args"][0]

    claims = {
        volume["name"]: volume["persistentVolumeClaim"]["claimName"]
        for volume in check_pod["spec"]["volumes"]
        if "persistentVolumeClaim" in volume
    }
    assert claims["ihv-data-cephfs"] == "ihv-data-cephfs-west-v1"
    assert claims["cvat-backend-data"] == "cvat-backend-data-west-v1"
    secrets = {
        volume["name"]: volume["secret"]["secretName"]
        for volume in check_pod["spec"]["volumes"]
        if "secret" in volume
    }
    assert secrets["huggingface-token"] == "huggingface-token"


def test_nerfstudio_profile_pins_upstream_and_jupyter_releases() -> None:
    """Keep the wrapper on reproducible latest stable upstream components."""

    dockerfile = (REPO_ROOT / "notebooks/Dockerfile.nerfstudio-jupyterhub").read_text(
        encoding="utf-8"
    )
    build_job = (REPO_ROOT / "notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml").read_text(
        encoding="utf-8"
    )

    for source in (dockerfile, build_job):
        assert "nerfstudio:1.1.5" in source
        assert "jupyterhub==5.5.1" in source
        assert "jupyter_server_terminals==0.5.4" in source
        assert "jupyterlab==4.6.3" in source
        assert "notebook==7.6.2" in source
        assert "jupyter_server==2.20.0" in source
        assert "jupyterlab_server==2.28.0" in source
        assert "jupyter_builder==1.2.2" in source
        assert "typing_extensions==4.16.0" in source
        assert "ninja==1.13.0" in source
        assert "pip==26.2.1" in source
        assert "python -m pip check" in source
    assert 'kubectl_version="v1.34.10"' in dockerfile
    assert "nerfstudio:latest" not in dockerfile


def test_nerfstudio_builder_records_replaced_package_metadata_deletions() -> None:
    """Keep stale base-image dist-info out of the published wrapper image."""

    build_job = _load_yaml(REPO_ROOT / "notebooks/k8s/build-nerfstudio-jupyterhub.job.yaml")
    builder = next(
        container
        for container in build_job["spec"]["template"]["spec"]["initContainers"]
        if container["name"] == "kaniko-build"
    )

    assert "--snapshot-mode=redo" in builder["args"]
    assert "--use-new-run" not in builder["args"]
