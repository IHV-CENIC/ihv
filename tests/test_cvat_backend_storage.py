"""Reject CVAT chart drift and preserve legacy storage when no claim is supplied."""

from pathlib import Path

import pytest

from yolo.cvat_backend_storage import patch_backend_storage


def chart_fixture(tmp_path: Path) -> Path:
    """Use the claim and storage expressions from the pinned 2.73.0 chart."""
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
        path.write_text('claimName: "{{ .Release.Name }}-backend-data"\n')
    (root / "storage.yml").write_text(
        "{{- if .Values.cvat.backend.defaultStorage.enabled }}\n"
        "metadata:\n  name: {{ .Release.Name }}-backend-data\n{{- end }}\n"
    )
    return tmp_path


def test_existing_claim_covers_every_consumer_and_preserves_legacy_default(
    tmp_path: Path,
) -> None:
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
    "drift", ["missing_mount", "extra_mount", "compensating_mounts", "storage_guard"]
)
def test_chart_drift_leaves_all_templates_unchanged(tmp_path: Path, drift: str) -> None:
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
    else:
        (root / "storage.yml").write_text("unexpected chart storage\n")
    before = {p: p.read_bytes() for p in root.rglob("*.yml")}
    with pytest.raises(RuntimeError):
        patch_backend_storage(chart)
    assert {p: p.read_bytes() for p in root.rglob("*.yml")} == before
