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
import sys
import tarfile
import tempfile
import time
import urllib.error

from dev.images.image_build_lifecycle import NativeBuild, reconcile
from k8s.images import gitlab_registry
from k8s.images.native_image_catalog import load_native_image_catalog


@dataclass(frozen=True)
class Image:
    """Bind an image name to its canonical context and publication owner."""

    name: str
    builder: str
    environment: tuple[tuple[str, str], ...] = ()
    reuse_verifier: str | None = None


@dataclass(frozen=True)
class PreparedImage:
    """Bind one native image to its exported context and input digest.

    The caller owns the archive and keeps it unchanged until publication returns.
    """

    image: Image
    archive: Path
    inputs_sha256: str


_NATIVE_IMAGES = load_native_image_catalog()
# Waits after a registry request fails before any HTTP status, such as a DNS failure.
_REGISTRY_RETRY_SECONDS = (5, 10, 20)
_NATIVE_BUILDERS = {
    "runtime": ("k8s/images/build_runtime_image_in_k8s.sh", "FIELD_CAPTURE_COMPONENT"),
    "cvat": ("yolo/scripts/build_cvat_runtime_image_in_k8s.sh", "CVAT_COMPONENT"),
}
_COLMAP_BUILDER = "splat/images/build_images_in_k8s.sh"
_COLMAP_CASPAR_BASE = (
    "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/colmap-runner@sha256:"
    "472bfc27e343105da8d3aa8fa9a527464c1e23c15e19aff34aca7e431761249c"
)
_BUILD_TEMPLATES = {
    "k8s/images/build_support_image_in_k8s.sh": "k8s/jobs/build-support-image.job.yaml",
    _COLMAP_BUILDER: "splat/k8s/jobs/build-colmap-image.job.yaml",
}
IMAGES = {
    entry.review_key: Image(
        entry.name,
        _NATIVE_BUILDERS[entry.family][0],
        ((_NATIVE_BUILDERS[entry.family][1], entry.component),),
    )
    for entry in _NATIVE_IMAGES
    if entry.family == "runtime" and entry.review_key is not None
}
IMAGES.update(
    dagster=Image(
        "ihv-map-dagster",
        "ingestion/dagster/build_dagster_image_in_k8s.sh",
        reuse_verifier="ingestion/dagster/verify_dagster_image_in_k8s.sh",
    ),
    frontend=Image("ihv-map-frontend", "map/scripts/build_frontend_image_in_k8s.sh"),
)


def _colmap_image(name: str, *, base_image: str = "") -> Image:
    """Use the maintained COLMAP context with a fixed image name and base."""
    return Image(
        name,
        _COLMAP_BUILDER,
        (
            ("BUILD_COLMAP", "1"),
            ("BUILD_TRAIN_BASE", "0"),
            ("BUILD_TRAIN_FINAL", "0"),
            ("COLMAP_IMAGE_NAME", name),
            ("COLMAP_DOCKERFILE", "Dockerfile"),
            ("COLMAP_CONTEXT_SUBPATH", "colmap-buildctx"),
            ("COLMAP_BASE_IMAGE", base_image),
            ("COLMAP_GPU_ARTIFACT_DIR", ""),
            ("SPLAT_IMAGE_BUILD_CONFIG_PATH", ""),
        ),
    )


IMAGES["colmap-runner"] = _colmap_image("colmap-runner")
IMAGES["colmap-runner-caspar"] = _colmap_image(
    "colmap-runner-caspar", base_image=_COLMAP_CASPAR_BASE
)
for key, dockerfile, name in (
    ("sorter", "ingestion/sorter/k8s/Dockerfile.sort-unsorted", "ihv-sort-unsorted"),
    (
        "publisher",
        "k8s/images/Dockerfile.image-archive-publisher",
        "ihv-image-archive-publisher",
    ),
):
    IMAGES[key] = Image(
        name, "k8s/images/build_support_image_in_k8s.sh", (("DOCKERFILE", dockerfile),)
    )
IMAGES.update(
    {
        entry.review_key: Image(
            entry.name,
            _NATIVE_BUILDERS[entry.family][0],
            ((_NATIVE_BUILDERS[entry.family][1], entry.component),),
        )
        for entry in _NATIVE_IMAGES
        if entry.family == "cvat" and entry.review_key is not None
    }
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


def prepare(root: Path, image: Image, archive: Path) -> PreparedImage:
    """Export and hash the canonical context without a cluster operation."""
    subprocess.run(
        ["bash", image.builder],
        cwd=root,
        env={**builder_environment(image), "BUILD_CONTEXT_OUTPUT": str(archive)},
        check=True,
    )
    template = _BUILD_TEMPLATES.get(image.builder, "splat/k8s/jobs/build-train-image.job.yaml")
    recipes = [
        image.builder,
        template,
        "splat/scripts/manifest_rendering.sh",
        "k8s/images/k8s_runtime_images.sh",
        "k8s/images/k8s_image_build_common.sh",
    ]
    if image.builder in {builder for builder, _ in _NATIVE_BUILDERS.values()}:
        recipes.append("k8s/images/native-image-catalog.tsv")
    if image.builder == _COLMAP_BUILDER:
        recipes.extend(
            (
                "splat/configs/image_build.yaml",
                "splat/images/splat_image_build_context.sh",
                "splat/images/splat_image_build_manifest.sh",
                "splat/scripts/scene_node_policy.sh",
                "k8s/nodes/cluster_node_exclusions.py",
                "k8s/config/cluster-node-exclusions.json",
            )
        )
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
        recipes.append("k8s/images/k8s_image_build_resources.sh")
        override_keys += tuple(resource_keys)
    override_keys += tuple(
        sorted(set(re.findall(r"__(K8S_(?:AWS_CLI|BUILD_TOOLS)_IMAGE)__", template_source)))
    )
    if image.builder == _COLMAP_BUILDER:
        override_keys += ("BUILD_ELIGIBLE_NODES", "BUILD_AVOID_NODES", "IMAGE_TAR_PVC_NAME")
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
    digest = hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()
    return PreparedImage(image, archive, digest)


def builder_environment(image: Image) -> dict[str, str]:
    """Fix build options so inherited operator settings cannot change CI inputs."""
    env = dict(os.environ)
    for key in (
        "BUILD_CONTEXT_OUTPUT",
        "BUILD_CONTEXT_INPUT",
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
    if image.builder == _COLMAP_BUILDER:
        env.setdefault("K8S_NAMESPACE", "ihv-cenic")
        env.setdefault("REGISTRY_REPO", "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv")
    return {
        **env,
        **dict(image.environment),
        "IMAGE_NAME": image.name,
        "SKIP_CONTEXT_UPLOAD": "0",
        "WAIT_FOR_COMPLETION": "1",
        "BUILD_CONTEXT_UPLOAD_MODE": "local",
    }


def registry_digest(reference: str) -> str | None:
    """Return the authenticated manifest digest of one tagged image.

    ``K8S_NAMESPACE`` and ``REGISTRY_SECRET_NAME`` select the credential Secret, which is read
    once. A lost request repeats after each wait in ``_REGISTRY_RETRY_SECONDS``.

    Args:
        reference: Tagged image reference, ``host/repository/path:tag``.

    Returns:
        The ``sha256:`` digest, or ``None`` when the manifest request returns 404. Only
        that 404 means an absent image.

    Raises:
        urllib.error.HTTPError: For any other HTTP status. The lookup does not repeat it.
        urllib.error.URLError: If the last attempt gets no answer. ``ConnectionError`` and
            ``TimeoutError`` escape the same way.
    """
    namespace = os.environ.get("K8S_NAMESPACE", gitlab_registry.DEFAULT_SECRET_NAMESPACE)
    secret_name = os.environ.get("REGISTRY_SECRET_NAME", gitlab_registry.DEFAULT_SECRET_NAME)
    credentials = gitlab_registry.registry_credentials(
        gitlab_registry.split_reference(reference)[0],
        namespace=namespace,
        secret_name=secret_name,
    )
    waits = iter(_REGISTRY_RETRY_SECONDS)
    while True:
        try:
            return gitlab_registry.manifest_digest(reference, credentials)
        except (urllib.error.URLError, ConnectionError, TimeoutError) as exc:
            # An HTTP status is an answer from the registry, so only a lost request repeats.
            wait = next(waits, None)
            if isinstance(exc, urllib.error.HTTPError) or wait is None:
                raise
            print(f"Registry lookup failed: {exc!r}. Retrying in {wait} s.", file=sys.stderr)
            time.sleep(wait)


def publish(root: Path, prepared: PreparedImage, report: Path) -> dict[str, object]:
    """Reuse a published content tag or build it, then record its registry digest."""
    image = prepared.image
    digest = prepared.inputs_sha256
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
    reused = existing is not None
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
            env={
                **environment,
                "TAG": tag,
                "BUILD_CONTEXT_INPUT": str(prepared.archive),
            },
            check=True,
        )
        existing = registry_digest(reference)
        if existing is None:
            raise RuntimeError(f"Published manifest is absent: {reference}")
    immutable_image = f"{reference.rsplit(':', 1)[0]}@{existing}"
    if reused and image.reuse_verifier is not None:
        subprocess.run(["bash", image.reuse_verifier, immutable_image], cwd=root, check=True)
    receipt["status"] = "reused" if reused else "published"
    receipt["immutable_image"] = immutable_image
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
    root = Path(__file__).resolve().parents[2]
    args.report.parent.mkdir(parents=True, exist_ok=True)
    image = IMAGES[args.image]
    with tempfile.TemporaryDirectory() as temporary:
        prepared = prepare(root, image, Path(temporary) / "context.tgz")
        if args.publish:
            receipt = publish(root, prepared, args.report)
        else:
            receipt = {
                "image": image.name,
                "inputs_sha256": prepared.inputs_sha256,
                "status": "planned",
            }
            args.report.write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
