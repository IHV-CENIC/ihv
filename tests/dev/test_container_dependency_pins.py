"""Rules for the package, tool, and chart versions in our builds, manifests, and scripts.

Each version lives in one owner file, so these rules check its form, not its value. Every pip
install names a version, the build arguments for versions, commits, and checksums have full
values, and the copies of the kubectl version agree. Image references follow the rules in
tests/dev/test_image_pins.py.
"""

from __future__ import annotations

from pathlib import Path
import re
import subprocess

from packaging.requirements import Requirement
import pytest

from tests.support.python_pin_support import pip_requirements

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
_INSTALL_FILE = re.compile(r"(?:^|/)Dockerfile[^/]*$|\.(?:ya?ml|sh|py)$")
# Tests and task records quote installs as data. The SAM3 trial Jobs stay as we ran them.
_NOT_OURS = ("tests/", "tmp/", "vision/k8s/sam3-i360-p-")
_ARG_PIN = re.compile(
    r"^ARG (?P<name>\w+_(?P<kind>VERSION|GIT_REF|COMMIT|SHA256))(?:=(?P<value>\S*))?$", re.M
)
_ARG_VALUE = {
    "VERSION": r"\d+(?:\.\d+)+(?:\+\w+)?",
    "GIT_REF": r"[0-9a-f]{40}",
    "COMMIT": r"[0-9a-f]{40}",
    "SHA256": r"[0-9a-f]{64}",
}


def _tracked(pattern: re.Pattern[str]) -> list[str]:
    """Return our tracked files whose path matches a pattern."""
    listed = subprocess.run(
        ["git", "ls-files"], cwd=REPOSITORY_ROOT, check=True, capture_output=True, text=True
    ).stdout.splitlines()
    return [path for path in listed if pattern.search(path) and not path.startswith(_NOT_OURS)]


def _read(relative_path: str) -> str:
    """Return the text of one of our files."""
    return (REPOSITORY_ROOT / relative_path).read_text(encoding="utf-8")


def test_each_pip_install_names_a_version() -> None:
    """Each package that an image, Job, or script installs names ==, >=, or a file pin."""
    unversioned = [
        f"{path}: {requirement}"
        for path in _tracked(_INSTALL_FILE)
        for requirement in pip_requirements(path)
        if not {spec.operator for spec in Requirement(requirement).specifier}
        & {"==", "===", ">="}
    ]

    assert unversioned == []


def test_build_arguments_give_full_versions_commits_and_checksums() -> None:
    """A version is numeric, a commit has 40 hex digits, and a SHA-256 has 64."""
    arguments = [
        (path, match)
        for path in _tracked(re.compile(r"(?:^|/)Dockerfile[^/]*$"))
        for match in _ARG_PIN.finditer(_read(path))
    ]

    assert {match["kind"] for _, match in arguments} == set(_ARG_VALUE)
    for path, match in arguments:
        value = match["value"] or ""
        assert re.fullmatch(_ARG_VALUE[match["kind"]], value), f"{path}: {match[0]}"


def test_kubectl_installs_use_the_runtime_version() -> None:
    """An image that installs kubectl uses the default of k8s/runtime/kubectl_runtime.sh."""
    runtime = _read("k8s/runtime/kubectl_runtime.sh")
    default = re.search(r'kubectl_version="\$\{KUBECTL_VERSION:-(v\d+\.\d+\.\d+)\}"', runtime)
    assert default is not None
    copies = [
        version
        for path in _tracked(re.compile(r"(?:^|/)Dockerfile[^/]*$"))
        for version in re.findall(r'kubectl_version="(v[^"]*)"', _read(path))
    ]

    assert copies
    assert set(copies) == {default[1]}


def test_chart_and_model_versions_are_exact() -> None:
    """The JupyterHub chart names a release, and the SAM3 mirror names a model commit."""
    deploy = _read("notebooks/scripts/deploy_jupyterhub.sh")
    mirror = _read("vision/k8s/sam3-mirror-job.yaml")

    assert re.search(r'^CHART_VERSION="\d+\.\d+\.\d+"$', deploy, re.M)
    assert deploy.count('--version "${CHART_VERSION}"') == 2
    # Pin facebook/sam3 to a commit, not to main.
    assert re.search(r"- name: MODEL_REVISION\n\s+value: [0-9a-f]{40}\n", mirror)


# A launcher fills these build placeholders from k8s/images/k8s_runtime_images.sh.
@pytest.mark.parametrize(
    ("relative_path", "expected_fragments"),
    [
        ("k8s/jobs/build-support-image.job.yaml", ("__KANIKO_IMAGE__",)),
        (
            "k8s/images/build_support_image_in_k8s.sh",
            ('source "${root}/k8s/images/k8s_runtime_images.sh"',),
        ),
        (
            "splat/k8s/jobs/build-colmap-image.job.yaml",
            ("__K8S_GIT_CLONE_IMAGE__", "__KANIKO_IMAGE__"),
        ),
        (
            "splat/k8s/jobs/build-train-image.job.yaml",
            ("__K8S_GIT_CLONE_IMAGE__", "__KANIKO_IMAGE__"),
        ),
        (
            "splat/k8s/jobs/build-runtime-image.job.yaml",
            ("__K8S_GIT_CLONE_IMAGE__", "__K8S_BUILD_TOOLS_IMAGE__", "__CRANE_IMAGE__"),
        ),
    ],
)
def test_build_jobs_use_the_shared_image_placeholders(
    relative_path: str,
    expected_fragments: tuple[str, ...],
) -> None:
    """Keep the build Job images in one place, where the launcher fills them."""
    source = _read(relative_path)

    for fragment in expected_fragments:
        assert fragment in source


def test_python_dependency_roots_keep_floors_and_upstream_holds() -> None:
    """Development roots name a floor, Dagster roots are exact, and each hold is explained."""
    development = _read("requirements-dev.txt")
    dagster = _read("requirements-dagster.txt")

    for text, operators in ((development, {">=", "=="}), (dagster, {"=="})):
        for line in text.splitlines():
            if line and not line.startswith("#"):
                specifiers = Requirement(line).specifier
                assert {spec.operator for spec in specifiers} & operators, line
    for hold in (
        r"coloredlogs <=\d+",
        r"grpcio-health-checking !=\d",
        r"Protobuf <\d",
        r"kubernetes <\d",
    ):
        assert re.search(hold, dagster), hold


def test_superseded_helper_image_versions_are_absent() -> None:
    """Prevent reviewed build and storage helpers from drifting back to stale tags."""

    superseded_versions = (
        "skopeo/stable:v1." + "21.0",
        "skopeo/stable:v1." + "14.0",
        "executor:v1." + "23.2-slim",
        "alpine:3." + "19",
        "alpine:3." + "20",
        "aws-cli:" + "2.15.57",
        "aws-cli:" + "2.17.16",
        "rclone/rclone:" + "1.69",
        "ihv-k8s-" + "restart-tools",
        "python:3.12-" + "alpine",
        "python:3.12.13-" + "alpine3.24",
        "opendronemap/odm:3." + "5.6",
        "opendronemap/odm:" + "gpu",
        "jrottenberg/ffmpeg:7." + "1-alpine",
        "kubernetesui/dashboard:v2." + "7.0",
        "node:22-" + "alpine",
        "python:3.12-" + "slim",
        "python:3.13-" + "slim",
        "python:3.11-" + "slim",
        "nvidia/cuda:12.3.2-" + "cudnn9-runtime-ubuntu22.04",
        "moby/" + "build" + "kit:" + "rootless",
        "httpx2>=2." + "10.0",
        "httpx2>=2." + "11.0",
        "mypy>=1." + "20.2",
        "curlimages/curl:8." + "10.1",
        "alpine/git:2." + "52.0",
        "ubuntu:22." + "04",
        "nginx-unprivileged:1." + "29.4",
        "NPM_VERSION=11." + "17.0",
        "actions/checkout@" + "v4",
        "docker/" + "setup-" + "build" + "x-action@" + "v3",
        "docker/login-action@" + "v3",
        "docker/" + "build-push-action@" + "v5",
        "CHART_VERSION:-0." + "22.6",
        "node:24." + "19.0-alpine3.24",
        "python:3.12." + "14-alpine3.24",
        "python:3.12." + "14-slim-trixie",
        "pypgstac[psycopg]==0." + "9.11",
    )

    result = subprocess.run(
        [
            "git",
            "grep",
            "-n",
            "-F",
            *(argument for version in superseded_versions for argument in ("-e", version)),
            "--",
            ".",
            ":(exclude)CHANGELOG.md",
            ":(exclude)CHANGELOG.md.bak",
        ],
        cwd=REPOSITORY_ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1, result.stdout
