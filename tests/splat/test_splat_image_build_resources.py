"""Freeze native resource defaults and exercise tenant choices through the renderer."""

import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest
import yaml

from k8s.dev.k8s_resource_ratio import find_ratio_violations
from tests.support.k8s_manifest_support import pod_spec_of


ROOT = Path(__file__).resolve().parents[2]
RENDERER = ROOT / "k8s/jobs/manifest_rendering.sh"
DEFAULTS = json.loads((ROOT / "tests/fixtures/splat-image-build-resources.json").read_text())
ROLES = {
    "fetch-context": "FETCH_CONTEXT",
    "extract-context": "EXTRACT_CONTEXT",
    "git-clone": "GIT_CLONE",
    "stage-context": "STAGE_CONTEXT",
    "prepare-image-tar": "PREPARE_IMAGE_TAR",
    "image-publish": "PUBLISH",
}


def _render(template, overrides=None, renderer=RENDERER, after=""):
    env = {k: v for k, v in os.environ.items() if not k.startswith("IMAGE_BUILD_RESOURCE_")}
    env.update(overrides or {})
    return subprocess.run(
        [
            "bash",
            "-c",
            'set -euo pipefail\nsource "$1"\n'
            'render_kaniko_job_template "$2" resource-proof result:tag Dockerfile\n' + after,
            "render",
            str(renderer),
            str(template),
        ],
        env=env,
        text=True,
        capture_output=True,
        timeout=10,
    )


@pytest.mark.parametrize("kind", ["colmap", "train"])
@pytest.mark.parametrize("tenant", [None, "alpha", "beta"])
def test_native_resource_defaults_and_tenant_choices(tmp_path, kind, tenant):
    """Preserve every default and keep all role bindings independent across two tenants."""
    overrides = {}
    if tenant:
        for index, role in enumerate([*ROLES.values(), "COLMAP_KANIKO", "TRAIN_KANIKO"], 1):
            index += 10 if tenant == "beta" else 0
            overrides[f"IMAGE_BUILD_RESOURCE_{role}_CPU"] = f"{index * 100}m"
            overrides[f"IMAGE_BUILD_RESOURCE_{role}_MEMORY"] = f"{index * 256}Mi"
    result = _render(ROOT / f"splat/k8s/jobs/build-{kind}-image.job.yaml", overrides)
    assert result.returncode == 0, result.stderr
    spec = pod_spec_of(yaml.safe_load(result.stdout))
    for group, containers in DEFAULTS[kind].items():
        actual = {c["name"]: c["resources"] for c in spec[group]}
        expected = containers
        if tenant:
            expected = {}
            for name in containers:
                role = f"{kind.upper()}_KANIKO" if name == "kaniko-build" else ROLES[name]
                quantities = {
                    metric: overrides[f"IMAGE_BUILD_RESOURCE_{role}_{metric.upper()}"]
                    for metric in ["cpu", "memory"]
                }
                expected[name] = {"requests": quantities, "limits": quantities}
        assert actual == expected
    manifest = tmp_path / "rendered.yaml"
    manifest.write_text(result.stdout)
    assert find_ratio_violations(tmp_path, 1, [], [manifest.name]) == []


def test_renderer_resource_defaults_do_not_leak_between_calls(tmp_path):
    """Keep lazy defaults local to each render, including calls after a directory change."""
    template = ROOT / "splat/k8s/jobs/build-train-image.job.yaml"
    after = (
        'test -z "${IMAGE_BUILD_RESOURCE_PUBLISH_CPU+x}"\n'
        "export IMAGE_BUILD_RESOURCE_PUBLISH_CPU=700m\n"
        'cd /\nprintf "\\n---\\n"\n'
        'render_kaniko_job_template "$2" resource-proof result:tag Dockerfile\n'
    )
    result = _render(template, after=after)
    assert result.returncode == 0, result.stderr
    documents = list(yaml.safe_load_all(result.stdout))
    publishers = [
        pod_spec_of(doc)["containers"][0]["resources"]["requests"]["cpu"]
        for doc in documents
        if doc and "spec" in doc
    ]
    assert publishers == ["2", "700m"]


@pytest.mark.parametrize("uses_resources", [False, True])
def test_renderer_requires_policy_only_for_resource_templates(tmp_path, uses_resources):
    """A copied legacy renderer stays usable without the optional resource owner."""
    renderer = tmp_path / "k8s/jobs/manifest_rendering.sh"
    renderer.parent.mkdir(parents=True)
    shutil.copyfile(RENDERER, renderer)
    template = tmp_path / "template.yaml"
    token = "__IMAGE_BUILD_RESOURCE_PUBLISH_CPU__" if uses_resources else "100m"
    template.write_text(f'cpu: "{token}"\n')
    result = _render(template, renderer=renderer)
    if uses_resources:
        assert result.returncode == 2
        assert not result.stdout
        assert "Missing image build resource defaults" in result.stderr
    else:
        assert result.returncode == 0, result.stderr
        assert result.stdout == 'cpu: "100m"\n'
