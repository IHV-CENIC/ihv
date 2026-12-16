"""Protect mounted instance selection and both operational release callers."""

import json
import subprocess
import sys
from copy import deepcopy

import pytest
import yaml
from ingestion.dagster.diagnostics import instance_configmap as selection
from ingestion.dagster.diagnostics.admitted_queue import deploy as admission
from ingestion.dagster.diagnostics.alerts import deploy as alerts

from tests.support.k8s_manifest_support import pod_spec_of

NAME = "map-dagster-instance-future-v3"
OLD_IMAGE = alerts.PREFIX + "a" * 64
NEW_IMAGE = alerts.PREFIX + "b" * 64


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


@pytest.mark.parametrize("module", [admission, alerts])
def test_check_only_reads_current_instance_without_artifacts(
    module, monkeypatch, tmp_path, capsys
):
    """Read-only preflight needs no release artifacts and writes no files."""

    fixtures = objects()
    calls = []
    monkeypatch.chdir(tmp_path)

    def get(kind, name):
        calls.append((kind, name))
        return fixtures[(kind, name)]

    monkeypatch.setattr(module, "get", get)
    assert module.main(["--expected-instance-configmap", NAME, "--check-only"]) == 0
    assert json.loads(capsys.readouterr().out) == {
        "instance_configmap": NAME,
        "check_only": True,
    }
    assert calls[-1] == ("configmap", NAME)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("module", [admission, alerts])
def test_wrong_expected_name_stops_before_artifacts_or_mutation(
    module, monkeypatch, tmp_path, capsys
):
    """A wrong expectation stops before release artifacts or mutation."""

    fixtures = objects()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(module, "get", lambda kind, name: fixtures[(kind, name)])
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: pytest.fail("Unexpected mutation"))
    with pytest.raises(SystemExit) as error:
        module.main(["--expected-instance-configmap", "retired-name"])
    assert error.value.code == 2
    assert "does not match expected retired-name" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("module", [admission, alerts])
def test_missing_expected_name_stops_before_reads(module, monkeypatch):
    """Release commands must require an expectation before cluster reads."""

    monkeypatch.setattr(module, "get", lambda *a: pytest.fail("Unexpected cluster read"))
    with pytest.raises(SystemExit) as error:
        module.main([])
    assert error.value.code == 2


def test_admission_release_patches_resolved_identity_and_preserves_settings(
    monkeypatch, tmp_path
):
    """Admission release guards the active instance and preserves other settings."""

    fixtures = objects()
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "tmp/task-admitted-queue"
    root.mkdir(parents=True)
    (root / "release-image.txt").write_text(NEW_IMAGE)
    commands = []

    def k(*args):
        commands.append(args)
        if args[0] == "get":
            return json.dumps(fixtures[(args[1], args[2])])
        return "done"

    monkeypatch.setattr(admission, "k", k)
    assert admission.main(["--expected-instance-configmap", NAME]) == 0
    operation = next(c for c in commands if c[0] == "patch")
    assert operation[:4] == ("patch", "configmap", NAME, "--type=json")
    patch = json.loads((root / "instance-patch.json").read_text())
    assert patch[:3] == [
        {"op": "test", "path": "/metadata/uid", "value": "instance-uid"},
        {"op": "test", "path": "/metadata/resourceVersion", "value": "42"},
        {
            "op": "test",
            "path": "/data/dagster.yaml",
            "value": fixtures[("configmap", NAME)]["data"]["dagster.yaml"],
        },
    ]
    settings = yaml.safe_load(patch[-1]["value"])
    assert settings["run_launcher"]["config"]["job_image"] == NEW_IMAGE
    assert settings["retained_setting"] == {"flag": True}
    assert (root / "instance-before.json").exists()
    assert [c[2] for c in commands if c[:2] == ("set", "image")] == [
        "deployment/map-dagster-webserver",
        "deployment/map-dagster-daemon",
    ]
    assert all("--timeout=300s" not in c for c in commands)


def test_alert_release_patches_resolved_identity_and_retains_image_contract(
    monkeypatch, tmp_path
):
    """Alert release preserves verified image substitution on the active instance."""

    fixtures = objects()
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "tmp/alerts-20260910"
    root.mkdir(parents=True)
    (root / "dagster-build.log").write_text("export MAP_DAGSTER_IMAGE=" + NEW_IMAGE + "\n")
    manifest = tmp_path / "ingestion/deploy/dagster/k8s/dagster.yaml"
    manifest.parent.mkdir(parents=True)
    other = "image: registry/other@sha256:" + "d" * 64 + "\n"
    images = ("job_image: ", "image: ", "image: ")
    manifest.write_text(other + "".join(field + OLD_IMAGE + "\n" for field in images))
    calls = []
    monkeypatch.setattr(alerts, "get", lambda kind, name: fixtures[(kind, name)])
    monkeypatch.setattr(alerts, "patch", lambda *args: calls.append(args))
    assert alerts.main(["--expected-instance-configmap", NAME]) == 0
    assert calls[0][:2] == ("configmap", NAME)
    assert calls[0][2] == [
        {"op": "test", "path": "/metadata/uid", "value": "instance-uid"},
        {"op": "test", "path": "/metadata/resourceVersion", "value": "42"},
        {
            "op": "test",
            "path": "/data/dagster.yaml",
            "value": fixtures[("configmap", NAME)]["data"]["dagster.yaml"],
        },
        {
            "op": "replace",
            "path": "/data/dagster.yaml",
            "value": fixtures[("configmap", NAME)]["data"]["dagster.yaml"].replace(
                OLD_IMAGE, NEW_IMAGE
            ),
        },
    ]
    assert [c[1] for c in calls[1:]] == ["map-dagster-webserver", "map-dagster-daemon"]
    assert manifest.read_text() == other + "".join(
        field + NEW_IMAGE + "\n" for field in images
    )
    assert (root / "deployed-image.txt").read_text() == NEW_IMAGE + "\n"


@pytest.mark.parametrize("module", ["admitted_queue", "alerts"])
def test_module_help_is_inert_without_release_artifacts(module):
    """Command help works without release artifacts or instance selection."""

    result = subprocess.run(
        [sys.executable, "-m", f"ingestion.dagster.diagnostics.{module}.deploy", "--help"],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "--expected-instance-configmap" in result.stdout
    assert "--check-only" in result.stdout
