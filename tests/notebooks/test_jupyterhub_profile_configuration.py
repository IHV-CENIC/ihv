"""JupyterHub profile grouping, storage, and placement contracts."""

from __future__ import annotations

from typing import Any

import yaml

from tests.support.jupyterhub_profile_test_support import (
    CUSTOM_PROFILE_IMAGES,
    REPO_ROOT,
    _load_yaml,
    _profile,
)


def _profile_storage(
    override: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Collect inherited shared storage and additive profile storage."""
    storage = _load_yaml(REPO_ROOT / "notebooks/k8s/config.yaml")["singleuser"]["storage"]
    volumes = {volume["name"]: volume for volume in storage["extraVolumes"]}
    mounts = {mount["mountPath"]: mount for mount in storage["extraVolumeMounts"]}
    volumes.update(override.get("volumes", {}))
    mounts.update(
        {mount["mountPath"]: mount for mount in override.get("volume_mounts", {}).values()}
    )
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
    config = _load_yaml(REPO_ROOT / "notebooks/k8s/config.yaml")["singleuser"]

    def matches(term: dict[str, Any], labels: dict[str, str]) -> bool:
        """Evaluate the affinity operators used by the checked-in GPU profiles."""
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
    config = _load_yaml(REPO_ROOT / "notebooks/k8s/config.yaml")["singleuser"]
    storage = config["storage"]
    assert storage["dynamic"]["storageClass"] == "rook-ceph-block"
    assert storage["homeMountPath"] == "/home/jovyan"
    for profile in config["profileList"]:
        override = profile.get("kubespawner_override", {})
        volumes, mounts = _profile_storage(override)
        shared = next(volume for volume in volumes if volume["name"] == "ihv-data-cephfs")
        mount = next(mount for mount in mounts if mount["name"] == "ihv-data-cephfs")
        assert shared["persistentVolumeClaim"]["claimName"] == "ihv-data-cephfs-west-v1"
        assert mount["mountPath"] == "/home/shared/ihv-data/IHV"
        assert mount["readOnly"] is True


def test_jupyterhub_server_options_groups_ihv_and_nrp_profiles() -> None:
    """Keep the Server Options page split into IHV and NRP profile groups."""
    config = _load_yaml(REPO_ROOT / "notebooks/k8s/config.yaml")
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

    config = _load_yaml(REPO_ROOT / "notebooks/k8s/config.yaml")
    expected_images = {
        "Scipy": "quay.io/jupyter/scipy-notebook:2026-12-07",
        "R": "quay.io/jupyter/r-notebook:2026-12-07",
        "Julia": "quay.io/jupyter/julia-notebook:2026-12-07",
        "Tensorflow": "quay.io/jupyter/tensorflow-notebook:cuda-2026-12-07",
        "Pytorch": "quay.io/jupyter/pytorch-notebook:cuda13-2026-12-07",
        "Datascience (scipy, Julia, R)": ("quay.io/jupyter/datascience-notebook:2026-12-07"),
        "Pyspark": "quay.io/jupyter/pyspark-notebook:2026-12-07",
        "All Spark": "quay.io/jupyter/all-spark-notebook:2026-12-07",
    }

    assert {
        name: _profile(name)["kubespawner_override"]["image_spec"] for name in expected_images
    } == expected_images
    assert config["singleuser"]["image"] == {
        "name": "quay.io/jupyter/scipy-notebook",
        "tag": "2026-12-07",
    }


def test_jupyterhub_uses_grouped_kubespawner_profile_form() -> None:
    """Keep KubeSpawner pointed at the grouped Server Options form template."""
    config = _load_yaml(REPO_ROOT / "notebooks/k8s/config.yaml")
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

    config = _load_yaml(REPO_ROOT / "notebooks/k8s/config.yaml")
    schema = config["hub"]["extraFiles"]["jupyterhub-server-actions-schema"]
    parsed_schema = yaml.safe_load(schema["stringData"])

    assert schema["mountPath"].endswith("/jupyterhub/event-schemas/server-actions/v1.yaml")
    assert parsed_schema["$id"] == (
        "https://schema.jupyter.org/jupyterhub/events/server-action"
    )
    assert parsed_schema["version"] == "1"


def test_yolo_profile_uses_public_data_and_personal_exports() -> None:
    """Keep private CVAT exports in the user home instead of the backend volume."""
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
    }
    mounts = {mount["subPath"]: mount for mount in volume_mounts}
    assert mounts["IHV"]["mountPath"] == "/home/shared/ihv-data/IHV"
    assert mounts["IHV"]["readOnly"] is True
    assert mounts["IHV_UPLOAD/_unsorted"]["subPath"] == "IHV_UPLOAD/_unsorted"
    assert mounts["IHV_UPLOAD/_unsorted"]["readOnly"] is True

    env = override["environment"]
    assert env["NOTEBOOK_DATA_ROOT"] == "/home/shared/ihv-data"
    assert env["CVAT_DATA_ROOT"] == "/home/jovyan/datasets/cvat"
    assert env["YOLO_DATASET_YAML"] == "/home/jovyan/datasets/cvat/yolo-dataset/data.yaml"


def test_sam3_profile_mounts_data_without_a_shared_hf_token() -> None:
    """Keep shared data available without exposing the operator's provider token."""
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
    }
    secrets = {
        volume["name"]: volume["secret"]["secretName"]
        for volume in volumes
        if "secret" in volume
    }
    assert secrets == {}

    mounts = {mount["subPath"]: mount for mount in volume_mounts}
    assert mounts["IHV"]["mountPath"] == "/home/shared/ihv-data/IHV"
    assert mounts["IHV"]["readOnly"] is True
    assert mounts["IHV_UPLOAD/_unsorted"]["subPath"] == "IHV_UPLOAD/_unsorted"
    assert mounts["IHV_UPLOAD/_unsorted"]["readOnly"] is True

    env = override["environment"]
    assert env["SAM3_MODEL_DIR"] == "/home/jovyan/models/sam3"
    assert "HF_TOKEN_FILE" not in env


def test_ordinary_profiles_mount_only_public_subpaths() -> None:
    """Never expose CVAT server keys, private tasks, or recovery files through the Hub."""
    config = _load_yaml(REPO_ROOT / "notebooks/k8s/config.yaml")["singleuser"]
    approved = {
        ("IHV", "/home/shared/ihv-data/IHV"),
        ("IHV_UPLOAD/_unsorted", "/home/shared/ihv-data/IHV_UPLOAD/_unsorted"),
    }
    for profile in config["profileList"]:
        volumes, mounts = _profile_storage(profile.get("kubespawner_override", {}))
        claims = [v["persistentVolumeClaim"]["claimName"] for v in volumes]
        assert claims and set(claims) == {"ihv-data-cephfs-west-v1"}
        assert {(m.get("subPath"), m["mountPath"]) for m in mounts} == approved
        assert all(m["readOnly"] for m in mounts)
