"""Verify the shared Kubernetes manifest readers that tests use."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.support import k8s_manifest_support
from tests.support.k8s_manifest_support import (
    manifest_documents,
    manifest_resource,
    pod_spec_of,
)


def test_manifest_documents_skip_empty_documents_in_file_order(tmp_path: Path) -> None:
    """Return each non-empty document in order, so ``---`` separators add no entries."""

    manifest = tmp_path / "pair.yaml"
    manifest.write_text(
        "---\nkind: ConfigMap\nmetadata: {name: first}\n---\n---\n"
        "kind: Secret\nmetadata: {name: second}\n---\n",
        encoding="utf-8",
    )

    assert manifest_documents(manifest) == [
        {"kind": "ConfigMap", "metadata": {"name": "first"}},
        {"kind": "Secret", "metadata": {"name": "second"}},
    ]


def test_manifest_documents_read_a_relative_path_from_the_repository_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Read a relative path from the repository root, not from the working directory."""

    root = tmp_path / "repo"
    elsewhere = tmp_path / "elsewhere"
    for base, kind in ((root, "Service"), (elsewhere, "Secret")):
        (base / "k8s").mkdir(parents=True)
        (base / "k8s/app.yaml").write_text(
            f"kind: {kind}\nmetadata: {{name: app}}\n", encoding="utf-8"
        )
    monkeypatch.setattr(k8s_manifest_support, "REPO_ROOT", root)
    monkeypatch.chdir(elsewhere)

    assert manifest_documents("k8s/app.yaml") == [
        {"kind": "Service", "metadata": {"name": "app"}}
    ]


def test_manifest_resource_returns_the_one_match_itself() -> None:
    """Select by kind, or by kind and name, and return the caller's own object."""

    documents = [
        {"kind": "Service", "metadata": {"name": "web"}},
        {"kind": "Deployment", "metadata": {"name": "web"}},
        {"kind": "Deployment", "metadata": {"name": "worker"}},
    ]

    assert manifest_resource(documents, "Service") is documents[0]
    assert manifest_resource(documents, "Deployment", "worker") is documents[2]


@pytest.mark.parametrize(
    ("kind", "name", "found"),
    [("Deployment", None, 2), ("Job", None, 0), ("Deployment", "api", 0)],
)
def test_manifest_resource_rejects_a_missing_or_ambiguous_match(
    kind: str, name: str | None, found: int
) -> None:
    """Fail with every document's kind and name when the selection is not exactly one."""

    documents = [
        {"kind": "Deployment", "metadata": {"name": "web"}},
        {"kind": "Deployment", "metadata": {"name": "worker"}},
    ]

    with pytest.raises(AssertionError) as raised:
        manifest_resource(documents, kind, name)

    message = str(raised.value)
    assert f"found {found} in: Deployment/web, Deployment/worker" in message
    assert message.startswith(f"Expected one {kind if name is None else f'{kind}/{name}'},")


def test_manifest_resource_reads_a_manifest_path(tmp_path: Path) -> None:
    """Load the documents when the source is a path."""

    manifest = tmp_path / "jobs.yaml"
    manifest.write_text(
        "kind: CronJob\nmetadata: {name: west}\n---\nkind: CronJob\nmetadata: {name: east}\n",
        encoding="utf-8",
    )

    assert manifest_resource(manifest, "CronJob", "east") == {
        "kind": "CronJob",
        "metadata": {"name": "east"},
    }


def test_pod_spec_of_finds_the_pod_spec_of_each_workload_shape() -> None:
    """Return the Pod spec object of a CronJob, a Deployment, and a bare job template."""

    cron_pod: dict[str, object] = {"containers": ["cron"]}
    deployment_pod: dict[str, object] = {"containers": ["web"]}
    template_pod: dict[str, object] = {"containers": ["job"]}
    cronjob = {
        "kind": "CronJob",
        "spec": {"jobTemplate": {"spec": {"template": {"spec": cron_pod}}}},
    }
    deployment = {"kind": "Deployment", "spec": {"template": {"spec": deployment_pod}}}
    job_template = {"spec": {"template": {"spec": template_pod}}}

    assert pod_spec_of(cronjob) is cron_pod
    assert pod_spec_of(deployment) is deployment_pod
    assert pod_spec_of(job_template) is template_pod


def test_pod_spec_of_rejects_a_resource_without_a_pod_template() -> None:
    """Raise ``KeyError`` for a resource that has no Pod template."""

    with pytest.raises(KeyError):
        pod_spec_of({"kind": "Service", "spec": {"ports": []}})
