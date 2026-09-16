"""Prevent ordinary CVAT upgrades from dropping TLS or reviving a retired writer."""

import copy
import pytest
from yolo.cvat_postgres_deployment import deployment_mode


def resources():
    labels = {"app": "postgres"}
    source = {
        "spec": {
            "replicas": 1,
            "selector": {"matchLabels": labels},
            "template": {
                "spec": {
                    "containers": [
                        {"name": "postgresql"},
                        {"name": "tls-reload", "args": ["--tls-only"]},
                    ]
                }
            },
        },
        "status": {"readyReplicas": 1},
    }
    certificate = {
        "metadata": {"generation": 1},
        "status": {
            "conditions": [{"type": "Ready", "status": "True", "observedGeneration": 1}]
        },
    }
    return [
        source,
        certificate,
        {"status": {"phase": "Bound"}},
        {"spec": {"selector": labels}},
    ]


def test_fresh_install_and_existing_tls_have_distinct_values():
    assert deployment_mode({}, {}, {}, {}) == "bootstrap"
    assert deployment_mode(*resources()) == "regional"
    legacy = resources()
    legacy[0]["spec"]["template"]["spec"]["containers"].pop()
    legacy[1] = {}
    assert deployment_mode(*legacy) == "bootstrap"


@pytest.mark.parametrize(
    "change",
    [
        "scaled_down",
        "redirected",
        "missing_certificate",
        "removed_reloader",
        "unbound",
        "stale_certificate",
        "deleted_source",
    ],
)
def test_incomplete_tls_or_retired_writer_fails_closed(change):
    objects = copy.deepcopy(resources())
    if change == "scaled_down":
        objects[0]["spec"]["replicas"] = 0
    elif change == "redirected":
        objects[3]["spec"]["selector"] = {"cnpg.io/cluster": "promoted-replica"}
    elif change == "missing_certificate":
        objects[1] = {}
    elif change == "removed_reloader":
        objects[0]["spec"]["template"]["spec"]["containers"].pop()
    elif change == "unbound":
        objects[2]["status"]["phase"] = "Pending"
    elif change == "stale_certificate":
        objects[1]["metadata"]["generation"] = 2
    elif change == "deleted_source":
        objects[0] = {}
        objects[1] = {}
    with pytest.raises(RuntimeError):
        deployment_mode(*objects)


def test_legacy_source_cannot_ignore_redirected_writer():
    objects = resources()
    objects[0]["spec"]["template"]["spec"]["containers"].pop()
    objects[1] = {}
    objects[3]["spec"]["selector"] = {"cnpg.io/cluster": "promoted-replica"}
    with pytest.raises(RuntimeError, match="another writer"):
        deployment_mode(*objects)


def test_retained_tls_volume_prevents_silent_bootstrap_downgrade():
    objects = resources()
    objects[0]["spec"]["template"]["spec"]["containers"].pop()
    objects[1] = {}
    objects[0]["spec"]["template"]["spec"]["volumes"] = [{"name": "regional-tls"}]
    with pytest.raises(RuntimeError, match="incomplete"):
        deployment_mode(*objects)
