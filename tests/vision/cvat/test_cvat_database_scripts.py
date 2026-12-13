"""Exercise the CVAT database script migration against Helm template boundaries."""

from pathlib import Path

import pytest

from vision.cvat.cvat_database_scripts import prepare_database_scripts

IMAGE = "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-operations@sha256:" + "a" * 64
REDIS = "charts/redis/templates/master/application.yaml"
CLICKHOUSE = "charts/clickhouse/templates/statefulset.yaml"
SCRIPT_CONFIGMAPS = (
    "charts/redis/templates/scripts-configmap.yaml",
    "charts/redis/templates/health-configmap.yaml",
    "charts/clickhouse/templates/scripts-configmap.yaml",
)
CHECKSUM = (
    "        checksum/health: {{ include "
    '(print $.Template.BasePath "/health-configmap.yaml") . | sha256sum }}\n'
)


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
            CHECKSUM
            + "      volumes:\n"
            + chart_volume("start-scripts", "scripts", ".")
            + chart_volume("health", "health", "."),
        ),
        (CLICKHOUSE, "      volumes:\n" + chart_volume("scripts", "scripts", "$")),
        *((name, "kind: ConfigMap\n") for name in SCRIPT_CONFIGMAPS),
    ):
        file = tmp_path / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(content)
    return tmp_path


def test_image_install_preserves_chart_guard_and_existing_mount_names(chart):
    """Install checksummed image scripts into the chart's volume names under a chart guard."""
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


def test_script_configmaps_render_only_through_include(chart):
    """Rename the script ConfigMaps to partials so they render only through the include."""
    prepare_database_scripts(chart, IMAGE)
    for name in SCRIPT_CONFIGMAPS:
        original = chart / name
        assert not original.exists()
        partial = original.with_name("_" + original.name)
        assert partial.read_text() == "kind: ConfigMap\n"
    redis = (chart / REDIS).read_text()
    assert '"/_health-configmap.yaml") . | sha256sum' in redis
    assert '"/_scripts-configmap.yaml") . | fromYaml' in redis
    assert '"/health-configmap.yaml"' not in redis
    clickhouse = (chart / CLICKHOUSE).read_text()
    assert '"/_scripts-configmap.yaml") $ | fromYaml' in clickhouse


def test_missing_script_configmap_is_rejected_before_any_change(chart):
    """A missing script ConfigMap stops the migration before any chart file changes."""
    redis = chart / REDIS
    original = redis.read_bytes()
    (chart / SCRIPT_CONFIGMAPS[2]).unlink()
    with pytest.raises(ValueError, match="clickhouse.*scripts"):
        prepare_database_scripts(chart, IMAGE)
    assert redis.read_bytes() == original
    assert (chart / SCRIPT_CONFIGMAPS[0]).exists()


def test_source_drift_is_rejected_before_either_template_changes(chart):
    """An unexpected chart template stops the migration before either template changes."""
    redis = chart / REDIS
    original = redis.read_bytes()
    (chart / CLICKHOUSE).write_text("unexpected chart")
    with pytest.raises(ValueError, match="clickhouse.*scripts"):
        prepare_database_scripts(chart, IMAGE)
    assert redis.read_bytes() == original


def test_mutable_installer_pin_is_rejected(chart):
    """Reject an installer image that is not pinned by digest."""
    with pytest.raises(ValueError, match="digest"):
        prepare_database_scripts(chart, IMAGE.split("@", 1)[0] + ":latest")
