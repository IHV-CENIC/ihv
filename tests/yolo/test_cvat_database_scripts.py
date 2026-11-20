"""Exercise the CVAT database script migration against Helm template boundaries."""

from pathlib import Path

import pytest

from yolo.cvat.cvat_database_scripts import prepare_database_scripts

IMAGE = "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-operations@sha256:" + "a" * 64
REDIS = "charts/redis/templates/master/application.yaml"
CLICKHOUSE = "charts/clickhouse/templates/statefulset.yaml"


def chart_volume(volume, suffix, context):
    return (
        f"        - name: {volume}\n"
        "          configMap:\n"
        f'            name: {{{{ printf "%s-{suffix}" '
        f'(include "common.names.fullname" {context}) }}}}\n'
        "            defaultMode: 0755\n"
    )


@pytest.fixture
def chart(tmp_path: Path) -> Path:
    for name, content in (
        (
            REDIS,
            chart_volume("start-scripts", "scripts", ".")
            + chart_volume("health", "health", "."),
        ),
        (CLICKHOUSE, chart_volume("scripts", "scripts", "$")),
    ):
        file = tmp_path / name
        file.parent.mkdir(parents=True)
        file.write_text("      volumes:\n" + content)
    return tmp_path


def test_image_install_preserves_chart_guard_and_existing_mount_names(chart):
    values = prepare_database_scripts(chart, IMAGE)
    expected = {
        "redis": (
            values["redis"]["master"]["initContainers"],
            REDIS,
            ["start-scripts", "health"],
        ),
        "clickhouse": (values["clickhouse"]["initContainers"], CLICKHOUSE, ["scripts"]),
    }
    for installers, file, mounts in expected.values():
        (installer,) = installers
        assert installer["image"] == IMAGE
        assert installer["securityContext"]["runAsUser"] == 1001
        assert [mount["name"] for mount in installer["volumeMounts"]] == mounts
        assert "sha256sum -c -" in installer["args"][0]
        changed = (chart / file).read_text()
        assert changed.count("sizeLimit: 1Mi") == len(mounts)
        assert "sha256sum" in changed and "| fromYaml" in changed


def test_source_drift_is_rejected_before_either_template_changes(chart):
    redis = chart / REDIS
    original = redis.read_bytes()
    (chart / CLICKHOUSE).write_text("unexpected chart")
    with pytest.raises(ValueError, match="clickhouse.*scripts"):
        prepare_database_scripts(chart, IMAGE)
    assert redis.read_bytes() == original


def test_mutable_installer_pin_is_rejected(chart):
    with pytest.raises(ValueError, match="digest"):
        prepare_database_scripts(chart, IMAGE.split("@", 1)[0] + ":latest")
