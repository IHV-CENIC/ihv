"""Reject CVAT chart drift and preserve legacy storage when no claim is supplied."""

import subprocess
from pathlib import Path

import pytest
import yaml
from vision.cvat.cvat_backend_storage import patch_backend_storage


def chart_fixture(tmp_path: Path) -> Path:
    """Use the claim and storage expressions from the pinned 2.84.0 chart."""
    root = tmp_path / "templates" / "cvat_backend"
    for name in [
        "server",
        "worker_annotation",
        "worker_chunks",
        "worker_export",
        "worker_import",
        "worker_utils",
    ]:
        path = root / name / "deployment.yml"
        path.parent.mkdir(parents=True)
        path.write_text(
            'claimName: "{{ .Release.Name }}-backend-data"\n'
            + (
                '{{- include "cvat.backend.initContainers" . | nindent 8 }}\n'
                if name != "worker_chunks"
                else ""
            )
        )
    (root.parent / "_helpers.tpl").write_text(
        '{{- define "cvat.backend.initContainers" -}}\n'
        "{{- $localValues := .Values.cvat.backend.server }}\n"
        "- name: user-data-permission-fix\n"
        "  image: probe\n"
        "  {{- with merge $localValues.resources .Values.cvat.backend.resources }}\n"
        "  resources:\n"
        "  {{- toYaml . | nindent 4 }}\n"
        "  {{- end }}\n"
        "  volumeMounts:\n"
        "    - name: cvat-backend-data\n"
        "      mountPath: /home/django/data\n"
        "  {{- with concat .Values.cvat.backend.additionalVolumeMounts "
        "$localValues.additionalVolumeMounts }}\n"
        "  {{- toYaml . | nindent 4 }}\n"
        "  {{- end }}\n"
        "{{- end }}\n"
    )
    (root / "storage.yml").write_text(
        "{{- if .Values.cvat.backend.defaultStorage.enabled }}\n"
        "metadata:\n  name: {{ .Release.Name }}-backend-data\n{{- end }}\n"
    )
    return tmp_path


def test_existing_claim_covers_every_consumer_and_preserves_legacy_default(
    tmp_path: Path,
) -> None:
    """Every writable backend consumer uses the claim while legacy fallback remains."""
    chart = chart_fixture(tmp_path)
    patch_backend_storage(chart)
    templates = chart / "templates" / "cvat_backend"
    for path in templates.rglob("deployment.yml"):
        text = path.read_text()
        assert ".defaultStorage.existingClaim" in text
        assert 'default (printf "%s-backend-data" .Release.Name) | quote' in text
    storage = (templates / "storage.yml").read_text()
    assert "(not .Values.cvat.backend.defaultStorage.existingClaim)" in storage
    assert "name: {{ .Release.Name }}-backend-data" in storage


@pytest.mark.parametrize(
    "drift",
    [
        "missing_mount",
        "extra_mount",
        "compensating_mounts",
        "storage_guard",
        "missing_initializer",
        "extra_initializer",
        "unexpected_initializer",
        "helper_mounts",
        "helper_identity",
        "initializer_context",
    ],
)
def test_chart_drift_leaves_all_templates_unchanged(tmp_path: Path, drift: str) -> None:
    """Any claim, initializer, or helper drift fails before changing a template."""
    chart = chart_fixture(tmp_path)
    root = chart / "templates" / "cvat_backend"
    if drift == "missing_mount":
        (root / "server" / "deployment.yml").write_text("claimName: another-claim\n")
    elif drift == "extra_mount":
        path = root / "server" / "deployment.yml"
        path.write_text(path.read_text() * 2)
    elif drift == "compensating_mounts":
        (root / "server" / "deployment.yml").write_text("claimName: another-claim\n")
        path = root / "worker_import" / "deployment.yml"
        path.write_text(path.read_text() * 2)
    elif drift == "storage_guard":
        (root / "storage.yml").write_text("unexpected chart storage\n")
    elif drift == "missing_initializer":
        path = root / "worker_annotation" / "deployment.yml"
        path.write_text(path.read_text().split("{{- include", 1)[0])
    elif drift in {"extra_initializer", "unexpected_initializer"}:
        name = "worker_annotation" if drift == "extra_initializer" else "worker_chunks"
        path = root / name / "deployment.yml"
        path.write_text(
            path.read_text() + '{{- include "cvat.backend.initContainers" . | nindent 8 }}\n'
        )
    elif drift == "initializer_context":
        path = root / "worker_annotation" / "deployment.yml"
        path.write_text(
            path.read_text().replace('initContainers" . |', 'initContainers" .wrong |')
        )
    elif drift == "helper_identity":
        path = root.parent / "_helpers.tpl"
        path.write_text(
            path.read_text().replace(
                'define "cvat.backend.initContainers"', 'define "another"'
            )
        )
    else:
        (root.parent / "_helpers.tpl").write_text("unexpected initializer helper\n")
    before = {p: p.read_bytes() for p in root.parent.rglob("*") if p.is_file()}
    with pytest.raises(RuntimeError):
        patch_backend_storage(chart)
    assert {p: p.read_bytes() for p in root.parent.rglob("*") if p.is_file()} == before


def test_rendered_initializers_keep_local_mounts_and_existing_resources(
    tmp_path: Path,
) -> None:
    """Empty worker mounts stay empty while server/import shares and init budgets remain."""
    chart = chart_fixture(tmp_path)
    (chart / "Chart.yaml").write_text("apiVersion: v2\nname: probe\nversion: 1.0.0\n")
    backend = {
        "additionalVolumes": [],
        "additionalVolumeMounts": [],
        "resources": {},
        "defaultStorage": {"enabled": True},
        "server": {"additionalVolumes": [], "additionalVolumeMounts": [], "resources": {}},
        "worker": {
            role: {"additionalVolumes": [], "additionalVolumeMounts": []}
            for role in ["annotation", "chunks", "export", "import", "utils"]
        },
    }
    (chart / "values.yaml").write_text(yaml.safe_dump({"cvat": {"backend": backend}}))
    for path in (chart / "templates/cvat_backend").rglob("deployment.yml"):
        role = path.parent.name
        local = "server" if role == "server" else "worker." + role.removeprefix("worker_")
        path.write_text(
            "{{- $localValues := .Values.cvat.backend." + local + " -}}\n"
            "apiVersion: v1\nkind: Pod\nmetadata:\n  name: "
            + role.replace("_", "-")
            + "\nspec:\n"
            "  containers:\n    - name: backend\n      image: probe\n"
            "      volumeMounts:\n        - name: cvat-backend-data\n"
            "          mountPath: /home/django/data\n"
            "      {{- with concat .Values.cvat.backend.additionalVolumeMounts "
            "$localValues.additionalVolumeMounts }}\n"
            "      {{- toYaml . | nindent 8 }}\n      {{- end }}\n"
            + (
                "  initContainers:\n"
                '  {{- include "cvat.backend.initContainers" . | nindent 4 }}\n'
                if role != "worker_chunks"
                else ""
            )
            + "  volumes:\n    - name: cvat-backend-data\n"
            "      persistentVolumeClaim:\n"
            '        claimName: "{{ .Release.Name }}-backend-data"\n'
            "    {{- with concat .Values.cvat.backend.additionalVolumes "
            "$localValues.additionalVolumes }}\n"
            "    {{- toYaml . | nindent 4 }}\n    {{- end }}\n"
        )
    patch_backend_storage(chart)
    values = Path(__file__).parents[3] / "vision/cvat/k8s/cvat-values.yaml"
    rendered = subprocess.run(
        ["helm", "template", "probe", str(chart), "-f", str(values)],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    expected_resources = yaml.safe_load(values.read_text())["cvat"]["backend"]["server"][
        "resources"
    ]
    pods = [item for item in yaml.safe_load_all(rendered) if item]
    assert len(pods) == 6
    for pod in pods:
        spec = pod["spec"]
        volumes = {volume["name"]: volume for volume in spec["volumes"]}
        shared = pod["metadata"]["name"] in {"server", "worker-import"}
        assert ("ihv-data" in volumes) is shared
        for container in spec["containers"] + spec.get("initContainers", []):
            mounts = {mount["name"]: mount for mount in container["volumeMounts"]}
            assert set(mounts) <= set(volumes)
            assert ("ihv-data" in mounts) is shared
            if shared:
                assert mounts["ihv-data"]["readOnly"] is True
                assert volumes["ihv-data"]["persistentVolumeClaim"]["readOnly"] is True
        for initializer in spec.get("initContainers", []):
            assert initializer["resources"] == expected_resources
