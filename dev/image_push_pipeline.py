"""Publish review images through the repository's native Kubernetes builders."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import json
import os
import re
from pathlib import Path, PurePosixPath
import subprocess
import tarfile
import tempfile
import urllib.error

from dev.image_build_lifecycle import NativeBuild, reconcile


@dataclass(frozen=True)
class Image:
    """Bind an image name to its canonical context and publication owner."""

    name: str
    builder: str
    environment: tuple[tuple[str, str], ...] = ()


RUNTIME_IMAGES = {
    "api": "ihv-map-field-capture",
    "stt": "ihv-map-field-capture-stt",
    "auth": "ihv-map-better-auth",
    "sensor": "ihv-map-sensor-ingestion",
    "sensor-notebook": "ihv-sensor-jupyterhub",
    "collectors": "ihv-environmental-collectors",
    "operations": "ihv-operations",
    "alert-audit-backup": "ihv-alert-audit-backup",
    "failure-runtime": "ihv-failure-runtime",
    "s3-mirror": "ihv-s3-mirror",
    "influx-runtime": "ihv-influx-runtime",
    "influx-restore": "ihv-influx-restore",
    "postgres-tls": "ihv-map-postgres-tls",
    "cvat-postgres": "ihv-cvat-postgres",
    "sensor-reconciliation": "ihv-sensor-store-reconciliation",
}
IMAGES = {
    key: Image(name, "k8s/build_runtime_image_in_k8s.sh", (("FIELD_CAPTURE_COMPONENT", key),))
    for key, name in RUNTIME_IMAGES.items()
}
IMAGES.update(
    dagster=Image("ihv-map-dagster", "ingestion/dagster/build_dagster_image_in_k8s.sh"),
    frontend=Image("ihv-map-frontend", "map/scripts/build_frontend_image_in_k8s.sh"),
)
for key, dockerfile, name in (
    ("mcp", "mcp/Dockerfile", "ihv-mcp"),
    ("mcp-gpu", "mcp/Dockerfile.gpu", "ihv-mcp-gpu"),
    ("mcp-combined", "mcp/Dockerfile.combined", "ihv-mcp-combined"),
    ("sorter", "mcp/Dockerfile.sort-unsorted", "ihv-sort-unsorted"),
    (
        "publisher",
        "k8s/images/Dockerfile.image-archive-publisher",
        "ihv-image-archive-publisher",
    ),
):
    IMAGES[key] = Image(
        name, "mcp/scripts/build_mcp_image_in_k8s.sh", (("DOCKERFILE", dockerfile),)
    )
for key, name in (
    ("server", "cvat-server-ihv"),
    ("sam3", "cvat-sam3-shim"),
    ("yolo26", "cvat-yolo26-shim"),
    ("gateway", "cvat-serverless-gateway"),
    ("semantic-launcher", "cvat-semantic-launcher"),
):
    IMAGES[f"cvat-{key}"] = Image(
        name, "yolo/scripts/build_cvat_runtime_image_in_k8s.sh", (("CVAT_COMPONENT", key),)
    )


def context_digest(archive: Path) -> str:
    """Hash paths, content, modes, and links, independent of tar order and timestamps."""
    entries = {}
    with tarfile.open(archive) as bundle:
        for member in bundle:
            name = str(PurePosixPath(member.name))
            if name == ".":
                continue
            if name.startswith("/") or ".." in PurePosixPath(name).parts or name in entries:
                raise ValueError(f"Invalid or duplicate context path: {name}")
            if member.isfile():
                source = bundle.extractfile(member)
                assert source is not None
                with source:
                    content_hash = hashlib.sha256()
                    for chunk in iter(lambda: source.read(1024 * 1024), b""):
                        content_hash.update(chunk)
                    content = content_hash.hexdigest()
            elif member.isdir() or member.issym() or member.islnk():
                content = member.linkname
            else:
                raise ValueError(f"Unsupported context entry: {name}")
            entries[name] = [member.type.decode(), member.mode, content]
    return hashlib.sha256(json.dumps(entries, sort_keys=True).encode()).hexdigest()


def prepare(root: Path, image: Image, archive: Path) -> str:
    """Export and hash the canonical context without a cluster operation."""
    subprocess.run(
        ["bash", image.builder],
        cwd=root,
        env={**builder_environment(image), "BUILD_CONTEXT_OUTPUT": str(archive)},
        check=True,
    )
    template = (
        "mcp/k8s/build-mcp-image.kaniko.job.yaml"
        if image.builder.startswith("mcp/")
        else "splat/k8s/jobs/build-train-image.job.yaml"
    )
    recipes = [
        image.builder,
        template,
        "splat/scripts/manifest_rendering.sh",
        "k8s/k8s_runtime_images.sh",
        "k8s/k8s_image_build_common.sh",
    ]
    override_keys: tuple[str, ...] = (
        "KANIKO_IMAGE",
        "KANIKO_REGISTRY_MIRROR",
        "KANIKO_IMAGE_DOWNLOAD_RETRY",
        "IMAGE_ARCHIVE_PUBLISHER_IMAGE",
        "K8S_GIT_CLONE_IMAGE",
    )
    template_source = (root / template).read_text()
    resource_keys = sorted(
        set(re.findall(r"__(IMAGE_BUILD_RESOURCE_[A-Z0-9_]+)__", template_source))
    )
    if resource_keys:
        recipes.append("k8s/k8s_image_build_resources.sh")
        override_keys += tuple(resource_keys)
    override_keys += tuple(
        sorted(set(re.findall(r"__(K8S_(?:AWS_CLI|BUILD_TOOLS)_IMAGE)__", template_source)))
    )
    inputs = {
        "version": 1,
        "context": context_digest(archive),
        "image": image.name,
        "environment": image.environment,
        "recipes": {
            path: hashlib.sha256((root / path).read_bytes()).hexdigest() for path in recipes
        },
        "overrides": {key: os.environ[key] for key in override_keys if key in os.environ},
    }
    return hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()


def builder_environment(image: Image) -> dict[str, str]:
    """Fix build options so inherited operator settings cannot change CI inputs."""
    env = dict(os.environ)
    for key in (
        "BUILD_CONTEXT_OUTPUT",
        "IHV_IMAGE_BUILD_SNAPSHOT",
        "IHV_IMAGE_BUILD_ROOT",
        "DOCKERFILE",
        "FIELD_CAPTURE_COMPONENT",
        "CVAT_COMPONENT",
        "IMAGE_NAME",
        "TAG",
        "SKIP_CONTEXT_UPLOAD",
        "WAIT_FOR_COMPLETION",
        "IHV_IMAGE_BUILD_JOB_NAME",
    ):
        env.pop(key, None)
    return {
        **env,
        **dict(image.environment),
        "IMAGE_NAME": image.name,
        "SKIP_CONTEXT_UPLOAD": "0",
        "WAIT_FOR_COMPLETION": "1",
        "BUILD_CONTEXT_UPLOAD_MODE": "local",
    }


def registry_digest(reference: str) -> str | None:
    """Return an authenticated digest. Only a manifest 404 means an absent image."""
    from ihv.subprocess_helpers import run_text_command
    from k8s.dev.gitlab_registry_v2_probe import fetch_manifest, fetch_registry_token
    from k8s.dev.gitlab_registry_v2_probe_helpers import build_manifest_url
    from k8s.dev.registry_secret_helpers import extract_registry_credentials, load_secret

    repository, tag = reference.rsplit(":", 1)
    host, path = repository.split("/", 1)
    secret = load_secret(
        run_text_command,
        os.environ.get("K8S_NAMESPACE", "ihv-cenic"),
        os.environ.get("REGISTRY_SECRET_NAME", "gitlab-registry-push"),
    )
    username, password = extract_registry_credentials(secret, host)
    url = build_manifest_url(host, path, tag)
    token, _ = fetch_registry_token(url, username, password)
    try:
        return fetch_manifest(url, token)[2]
    except urllib.error.HTTPError as exc:
        with exc:
            if exc.code != 404:
                raise
            return None


def publish(root: Path, image: Image, digest: str, report: Path) -> dict[str, object]:
    """Reuse a published content tag or build it, then record its registry digest."""
    tag = f"inputs-{digest}"
    repository = os.environ.get(
        "REGISTRY_REPO", "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv"
    ).rstrip("/")
    reference = f"{repository}/{image.name}:{tag}"
    receipt: dict[str, object] = {
        "image": reference,
        "inputs_sha256": digest,
        "status": "pending",
        "commit": os.environ.get("CI_COMMIT_SHA", ""),
    }
    report.write_text(json.dumps(receipt, indent=2) + "\n")
    existing = registry_digest(reference)
    if existing is None:
        build = NativeBuild.from_environment()
        environment = builder_environment(image)
        if build is not None:
            build.require_idle()
            receipt["native_job"] = build.identity()
            report.write_text(json.dumps(receipt, indent=2) + "\n")
            environment["IHV_IMAGE_BUILD_JOB_NAME"] = build.name
        subprocess.run(
            ["bash", image.builder],
            cwd=root,
            env={**environment, "TAG": tag},
            check=True,
        )
        existing = registry_digest(reference)
        if existing is None:
            raise RuntimeError(f"Published manifest is absent: {reference}")
        receipt["status"] = "published"
    else:
        receipt["status"] = "reused"
    receipt["immutable_image"] = f"{reference.rsplit(':', 1)[0]}@{existing}"
    report.write_text(json.dumps(receipt, indent=2) + "\n")
    return receipt


def main(argv: list[str] | None = None) -> int:
    """Prepare one image and optionally publish it for review."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", choices=IMAGES)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--publish", action="store_true")
    mode.add_argument("--reconcile", action="store_true")
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.reconcile:
        reconcile(args.report)
        return 0
    if args.image is None:
        parser.error("--image is required for planning or publication")
    root = Path(__file__).resolve().parents[1]
    args.report.parent.mkdir(parents=True, exist_ok=True)
    image = IMAGES[args.image]
    with tempfile.TemporaryDirectory() as temporary:
        digest = prepare(root, image, Path(temporary) / "context.tgz")
        if args.publish:
            receipt = publish(root, image, digest, args.report)
        else:
            receipt = {"image": image.name, "inputs_sha256": digest, "status": "planned"}
            args.report.write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
