"""Protect the selection of the mounted Dagster instance ConfigMap."""

from copy import deepcopy

import pytest
import yaml
from ingestion.dagster.diagnostics import instance_configmap as selection

from tests.support.k8s_manifest_support import pod_spec_of

NAME = "map-dagster-instance-future-v3"
OLD_IMAGE = "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-map-dagster@sha256:" + "a" * 64


def objects():
    settings = {
        "run_coordinator": {"class": "MediaReportRunCoordinator"},
        "run_launcher": {"config": {"job_image": OLD_IMAGE}},
        "retained_setting": {"flag": True},
    }
    result = {
        ("configmap", NAME): {
            "metadata": {"name": NAME, "uid": "instance-uid", "resourceVersion": "42"},
            "data": {"dagster.yaml": yaml.safe_dump(settings), "other": "keep"},
        }
    }
    for name in selection.DEPLOYMENTS:
        result[("deployment", name)] = {
            "metadata": {"name": name},
            "spec": {
                "template": {
                    "spec": {
                        "containers": [
                            {
                                "image": OLD_IMAGE,
                                "volumeMounts": [
                                    {
                                        "name": "active-instance",
                                        "mountPath": "/dagster-home/dagster.yaml",
                                        "subPath": "dagster.yaml",
                                    },
                                ],
                            }
                        ],
                        "volumes": [
                            {
                                "name": "old-unmounted",
                                "configMap": {"name": "map-dagster-instance-object-v1"},
                            },
                            {"name": "active-instance", "configMap": {"name": NAME}},
                        ],
                    }
                }
            },
        }
    return result


def test_selection_follows_mounts_and_future_version():
    """Only the mounted file selects a later instance generation."""

    fixtures = objects()
    calls = []

    def get(kind, name):
        calls.append((kind, name))
        return fixtures[(kind, name)]

    cm = selection.load_instance_configmap(get, NAME)
    assert cm == fixtures[("configmap", NAME)]
    assert calls == [("deployment", n) for n in selection.DEPLOYMENTS] + [("configmap", NAME)]


def test_explicit_dagster_key_mapping_selects_the_same_instance():
    """An explicit mapping must retain the mounted dagster.yaml key."""

    fixtures = objects()
    for name in selection.DEPLOYMENTS:
        pod_spec_of(fixtures[("deployment", name)])["volumes"][1]["configMap"]["items"] = [
            {"key": "dagster.yaml", "path": "dagster.yaml"}
        ]
    assert (
        selection.load_instance_configmap(lambda kind, name: fixtures[(kind, name)], NAME)[
            "metadata"
        ]["name"]
        == NAME
    )


@pytest.mark.parametrize("expected", ["", " ", " " + NAME, NAME + " "])
def test_invalid_expected_name_rejects_before_reads(expected):
    """Invalid expectations must fail before any cluster request."""

    def forbidden(*args):
        raise AssertionError("Invalid name reached the cluster")

    with pytest.raises(ValueError, match="expected ConfigMap name"):
        selection.load_instance_configmap(forbidden, expected)


@pytest.mark.parametrize(
    "change",
    [
        "missing_mount",
        "duplicate_mount",
        "wrong_subpath",
        "missing_volume",
        "duplicate_volume",
        "projected_volume",
        "null_configmap",
        "wrong_key",
        "different_consumer",
        "wrong_deployment",
    ],
)
def test_invalid_or_disagreeing_consumers_reject_before_configmap_read(change):
    """Unsafe consumer references cannot select a ConfigMap."""

    fixtures = objects()
    daemon = fixtures[("deployment", selection.DEPLOYMENTS[0])]
    pod = pod_spec_of(daemon)
    mounts = pod["containers"][0]["volumeMounts"]
    volume = pod["volumes"][1]
    if change == "missing_mount":
        mounts.clear()
    elif change == "duplicate_mount":
        mounts.append(deepcopy(mounts[0]))
    elif change == "wrong_subpath":
        mounts[0]["subPath"] = "other.yaml"
    elif change == "missing_volume":
        pod["volumes"].pop()
    elif change == "duplicate_volume":
        pod["volumes"].append(deepcopy(volume))
    elif change == "projected_volume":
        volume["projected"] = {"sources": [{"configMap": volume.pop("configMap")}]}
    elif change == "null_configmap":
        volume["configMap"] = None
    elif change == "wrong_key":
        volume["configMap"]["items"] = [{"path": "dagster.yaml", "key": "other.yaml"}]
    elif change == "different_consumer":
        pod_spec_of(fixtures[("deployment", selection.DEPLOYMENTS[1])])["volumes"][1][
            "configMap"
        ]["name"] = "different"
    else:
        daemon["metadata"]["name"] = "wrong-deployment"
    calls = []

    def get(kind, name):
        calls.append((kind, name))
        assert kind == "deployment", "Unsafe selection reached a ConfigMap"
        return fixtures[(kind, name)]

    with pytest.raises(ValueError):
        selection.load_instance_configmap(get, NAME)
    assert calls


@pytest.mark.parametrize("missing", ["name", "uid", "resourceVersion", "dagster.yaml"])
def test_incomplete_selected_configmap_rejects(missing):
    """Missing instance identity or data must stop selection."""

    fixtures = objects()
    cm = fixtures[("configmap", NAME)]
    (cm["data"] if missing == "dagster.yaml" else cm["metadata"]).pop(missing)
    with pytest.raises(ValueError):
        selection.load_instance_configmap(lambda kind, name: fixtures[(kind, name)], NAME)
