"""Check the Helm migration of the GitLab runner's executable assets."""

from copy import deepcopy
import json
from pathlib import Path

import pytest
import yaml

from k8s.ci.runner_postrenderer import render
from tests.support.gitlab_runner_support import load_runner
from tests.support.k8s_manifest_support import (
    assert_prefers_west_in_north_america,
    pod_spec_of,
)


RUNNER = "ihv-image-runner-gitlab-runner"
IMAGE = "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-gitlab-runner@sha256:" + "a" * 64
SCRIPTS = Path(__file__).resolve().parents[3] / "k8s/ci/runner_postrenderer/scripts"
US_REGIONS = ["us-west", "us-mountain", "us-central", "us-east"]


@pytest.fixture
def runner_resources() -> list[dict]:
    """Supply the Helm resources that the renderer needs to change."""
    metadata = {
        "name": RUNNER,
        "namespace": "ihv-cenic",
        "labels": {"chart": render.CHART},
    }
    config = {path.name: path.read_text() for path in SCRIPTS.iterdir()}
    config.update({"config.toml": "concurrent = 2\n", "config.template.toml": "[[runners]]\n"})
    deployment = {
        "apiVersion": "apps/v1",
        "kind": "Deployment",
        "metadata": deepcopy(metadata),
        "spec": {
            "template": {
                "metadata": {"annotations": {"checksum/configmap": "fixture"}},
                "spec": {
                    "containers": [
                        {
                            "name": RUNNER,
                            "image": render.UPSTREAM_IMAGE,
                            "command": [
                                "/usr/bin/dumb-init",
                                "--",
                                "/bin/bash",
                                "/configmaps/entrypoint",
                            ],
                            "volumeMounts": [
                                {"name": "configmaps", "mountPath": "/configmaps"}
                            ],
                        },
                    ],
                    "volumes": [{"name": "configmaps", "configMap": {"name": RUNNER}}],
                },
            },
        },
    }
    return [
        deployment,
        {"apiVersion": "v1", "kind": "ConfigMap", "metadata": metadata, "data": config},
    ]


def test_renderer_drops_the_script_map_and_mounts_only_settings(runner_resources) -> None:
    """The new manager gets read-only TOML mounts, and no ConfigMap ships the scripts."""
    original = deepcopy(runner_resources)
    deployment, settings = render.render(runner_resources, IMAGE)
    assert runner_resources == original
    assert settings["metadata"]["name"] == RUNNER + "-settings"
    assert settings["data"] == {
        "config.toml": "concurrent = 2\n",
        "config.template.toml": "[[runners]]\n",
    }
    expected = original[0]
    pod = pod_spec_of(expected)
    pod["volumes"][0]["configMap"]["name"] = RUNNER + "-settings"
    manager = pod["containers"][0]
    manager["image"] = IMAGE
    manager["volumeMounts"] = [
        {
            "name": "configmaps",
            "mountPath": f"/configmaps/{key}",
            "subPath": key,
            "readOnly": True,
        }
        for key in ("config.toml", "config.template.toml")
    ]
    assert deployment == expected


def test_renderer_requires_matching_chart_scripts(runner_resources) -> None:
    """A chart or values change must not replace a live startup hook with stale code."""
    runner_resources[1]["data"]["pre-entrypoint-script"] = "echo setup\n"
    with pytest.raises(ValueError, match="pre-entrypoint-script"):
        render.render(runner_resources, IMAGE)


def test_renderer_rejects_a_mutable_image(runner_resources) -> None:
    """The runner must use a receipt digest from its CI registry repository."""
    with pytest.raises(ValueError, match="digest"):
        render.render(runner_resources, IMAGE.split("@", 1)[0] + ":latest")


def test_runner_version_pins_agree() -> None:
    """Use one upstream image and chart in the renderer, values, recipe, and install step."""

    root = SCRIPTS.parents[3]
    image = load_runner()[0]["image"]
    recipe = (root / "k8s/ci/Dockerfile.gitlab-runner").read_text().splitlines()[0]
    readme = (root / "k8s/ci/README.md").read_text()

    assert render.UPSTREAM_IMAGE == f"{image['registry']}/{image['image']}:{image['tag']}"
    assert recipe == f"FROM {render.UPSTREAM_IMAGE}"
    assert f"--version {render.CHART.removeprefix('gitlab-runner-')} " in readme


def test_runner_job_pods_avoid_the_registry_ci_nodes() -> None:
    """Keep CI job Pods off every node in the registry's ci-runner-jobs profile."""

    root = SCRIPTS.parents[3]
    values, runner = load_runner()
    kubernetes = runner["kubernetes"]
    affinity = kubernetes["affinity"]["node_affinity"]
    required = affinity["required_during_scheduling_ignored_during_execution"]
    terms = required["node_selector_terms"]
    registry = json.loads((root / "k8s/config/cluster-node-exclusions.json").read_text())
    excluded = {
        "key": "kubernetes.io/hostname",
        "operator": "NotIn",
        "values": registry["profiles"]["ci-runner-jobs"],
    }
    assert terms and all(excluded in term["match_expressions"] for term in terms)


def test_runner_job_pods_prefer_west_and_wait_for_a_node() -> None:
    """Let CI Pods use any US region, prefer West, and wait 15 minutes for a node."""
    kubernetes = load_runner()[1]["kubernetes"]
    region = "topology.kubernetes.io/region"
    affinity = kubernetes["affinity"]["node_affinity"]
    required = affinity["required_during_scheduling_ignored_during_execution"]
    (preferred,) = affinity["preferred_during_scheduling_ignored_during_execution"]

    assert region not in kubernetes["node_selector"]
    us_regions = {"key": region, "operator": "In", "values": US_REGIONS}
    terms = required["node_selector_terms"]
    assert terms and all(us_regions in term["match_expressions"] for term in terms)
    assert preferred["weight"] == 100
    assert preferred["preference"]["match_expressions"] == [
        {"key": region, "operator": "In", "values": ["us-west"]}
    ]
    assert kubernetes["poll_timeout"] == 900


def test_runner_retries_an_admission_webhook_timeout() -> None:
    """Retry a Kubernetes API call that an admission webhook failed, such as the Pod delete.

    On January 1 the Gatekeeper webhook timed out once on the delete of a finished job Pod, and
    the Pod stayed until its deadline. The runner matches each key as a substring of the error.
    """
    kubernetes = load_runner()[1]["kubernetes"]
    assert kubernetes["retry_limits"] == {"failed calling webhook": 5}
    assert "cleanup_resources_timeout" not in kubernetes  # the 5-minute default bounds retries


def test_runner_manager_and_native_image_jobs_prefer_west_in_north_america() -> None:
    """Let the manager and the native builders that CI Pods start use any US region.

    They read no claim, so they prefer West. A preference alone let other Pods start in Korea
    on December 28, so each also requires a North America region.
    """
    root = SCRIPTS.parents[3]
    values = load_runner()[0]
    manager = {"nodeSelector": values["nodeSelector"], "affinity": values["affinity"]}
    assert_prefers_west_in_north_america(manager)
    gpu_free = {"key": "nvidia.com/gpu.present", "operator": "DoesNotExist"}
    terms = values["affinity"]["nodeAffinity"][
        "requiredDuringSchedulingIgnoredDuringExecution"
    ]
    assert all(gpu_free in term["matchExpressions"] for term in terms["nodeSelectorTerms"])
    for manifest in (
        "k8s/jobs/build-support-image.job.yaml",
        "splat/k8s/jobs/build-colmap-image.job.yaml",
        "splat/k8s/jobs/build-runtime-image.job.yaml",
        "splat/k8s/jobs/build-train-image.job.yaml",
    ):
        assert_prefers_west_in_north_america(
            pod_spec_of(yaml.safe_load((root / manifest).read_text()))
        )
