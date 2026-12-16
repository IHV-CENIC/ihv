"""Regression tests for shared Kubernetes image-build shell helpers."""

from __future__ import annotations

import os
import shlex
import stat
import subprocess
import tarfile
from pathlib import Path

from tests.support.shell_script_test_support import run_shell


REPO_ROOT = Path(__file__).resolve().parents[3]
COMMON_SH = REPO_ROOT / "k8s/images/k8s_image_build_common.sh"
SPLAT_IMAGE_BUILDER = REPO_ROOT / "splat" / "images" / "build_images_in_k8s.sh"
SPLAT_BUILD_CONTEXT = REPO_ROOT / "splat" / "images" / "splat_image_build_context.sh"
SPLAT_BUILD_MANIFEST = REPO_ROOT / "splat" / "images" / "splat_image_build_manifest.sh"


def test_explicit_native_build_identity_preserves_defaults_and_rejects_invalid_names():
    """Accept a valid CI identity without silently changing a supplied name."""
    proc = run_shell(
        "k8s_image_build_job_name default-name\n"
        "IHV_IMAGE_BUILD_JOB_NAME=ihv-review-6066-123 k8s_image_build_job_name default-name\n",
        sources=[COMMON_SH],
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.splitlines() == ["default-name", "ihv-review-6066-123"]
    for value in ("invalid.Name", "-bad", "bad-", "x" * 64):
        proc = run_shell(
            f"source '{COMMON_SH}'\n"
            f"IHV_IMAGE_BUILD_JOB_NAME='{value}' k8s_image_build_job_name default-name\n"
        )
        assert proc.returncode == 2


def test_k8s_image_build_common_sanitizes_tags_and_job_names() -> None:
    """Normalize registry tags and Kubernetes names through the shared helper."""

    proc = run_shell(
        "k8s_image_sanitize_tag 'feature/foo:bar @baz!'\n"
        "printf '\\n'\n"
        "k8s_image_sanitize_k8s_name 'Build_IHV.Map:Tag'\n",
        sources=[COMMON_SH],
    )

    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.splitlines() == [
        "feature-foo-bar--baz",
        "build-ihv-map-tag",
    ]


def test_k8s_image_build_common_bounds_long_job_names_without_collisions() -> None:
    """Keep generated Job names valid while retaining their timestamp suffix."""

    proc = run_shell(
        "k8s_image_sanitize_k8s_name "
        "'build-ihv-image-archive-publisher-20260819-token-reuse-v2-031326'\n"
        "k8s_image_sanitize_k8s_name "
        "'build-ihv-image-archive-publisher-20260819-token-reuse-v3-031326'\n",
        sources=[COMMON_SH],
    )

    assert proc.returncode == 0, proc.stderr
    names = proc.stdout.splitlines()
    assert len(names) == 2
    assert names[0] != names[1]
    assert all(len(name) <= 63 for name in names)
    assert all(name.endswith("-031326") for name in names)


def test_k8s_image_build_common_reports_missing_required_command() -> None:
    """Emit the shared missing-command error with the builder exit code."""

    proc = run_shell(
        "k8s_image_require_cmd definitely-missing-ihv-tool\n", sources=[COMMON_SH]
    )

    assert proc.returncode == 2
    assert "Missing required command: definitely-missing-ihv-tool" in proc.stderr


def test_k8s_image_build_common_reports_missing_required_environment() -> None:
    """Emit the same builder exit code when a required environment value is empty."""

    proc = run_shell(
        "unset IHV_REQUIRED_IMAGE_BUILD_VALUE\n"
        "k8s_image_require_env IHV_REQUIRED_IMAGE_BUILD_VALUE\n",
        sources=[COMMON_SH],
    )

    assert proc.returncode == 2
    assert "Missing required env var: IHV_REQUIRED_IMAGE_BUILD_VALUE" in proc.stderr


def test_splat_image_builder_composes_direct_build_owners() -> None:
    """Keep context policy and manifest rendering out of the public sequencing root."""

    source = SPLAT_IMAGE_BUILDER.read_text(encoding="utf-8")
    context_source = SPLAT_BUILD_CONTEXT.read_text(encoding="utf-8")
    manifest_source = SPLAT_BUILD_MANIFEST.read_text(encoding="utf-8")

    assert 'source "${image_build_common_sh}"' in source
    assert 'source "${k8s_runtime_images_sh}"' in source
    assert 'source "${build_context_sh}"' in source
    assert 'source "${build_manifest_sh}"' in source
    assert "k8s_image_require_env K8S_NAMESPACE" in source
    assert "k8s_image_require_env REGISTRY_REPO" in source
    assert "k8s_image_sanitize_tag" in source
    assert "k8s_image_sanitize_k8s_name" in source
    assert "configure_splat_image_build_context" in source
    assert "render_splat_image_build_job" in source
    assert 'BUILD_TRAIN_BASE="${BUILD_TRAIN_BASE:-${BUILD_TRAIN}}"' in source
    assert 'BUILD_TRAIN_FINAL="${BUILD_TRAIN_FINAL:-${BUILD_TRAIN}}"' in source
    assert 'load_yaml_env "${SPLAT_IMAGE_BUILD_CONFIG_PATH:-}"' in source
    assert 'load_yaml_env "${root}/configs/image_build.yaml"' in source
    assert source.count('WAIT_TIMEOUT="${WAIT_TIMEOUT}" "${wait_job_helper}"') == 3
    assert "\nconfigure_splat_image_build_context() {" in context_source
    assert "\nrender_splat_image_build_job() {" in manifest_source
    assert "\nconfigure_splat_image_build_context() {" not in source
    assert "\nrender_splat_image_build_job() {" not in source
    assert "\nrequire() {" not in source
    assert "\nsanitize_k8s_name() {" not in source
    assert "\nsanitize_tag() {" not in source


def test_splat_build_context_prefers_git_auth_and_normalizes_https_url() -> None:
    """Auto mode should keep Git priority and construct the HTTPS credential contract."""

    proc = run_shell(
        "BUILD_CONTEXT_SOURCE=auto\n"
        "GIT_CLONE_URL=git@gitlab.example:group/repo.git\n"
        "GIT_CLONE_REF=main\n"
        "GIT_CLONE_SECRET_NAME=git-auth\n"
        "GIT_CLONE_SSH_SECRET_NAME=\n"
        "GIT_CLONE_SSH_PORT=30622\n"
        "S3_CONTEXT_BUCKET=fallback-bucket\n"
        "S3_CONTEXT_KEY=fallback.tgz\n"
        "COLMAP_S3_CONTEXT_KEY=\n"
        "TRAIN_CONTEXT_SUBPATH=splat/images/splat-trainer\n"
        "configure_splat_image_build_context\n"
        'printf \'%s\\n\' "$build_context_source" "$GIT_CLONE_URL"\n'
        '[[ "$git_auth_env_block" == *GIT_USERNAME* ]]\n',
        sources=[SPLAT_BUILD_CONTEXT],
    )

    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.splitlines() == [
        "git",
        "https://gitlab.example/group/repo.git",
    ]


def test_splat_build_context_configures_s3_archive_roots() -> None:
    """S3 mode should disable Git and route trainer and COLMAP archive keys directly."""

    proc = run_shell(
        "BUILD_CONTEXT_SOURCE=s3\n"
        "GIT_CLONE_URL=git@example.invalid:group/repo.git\n"
        "GIT_CLONE_REF=main\n"
        "GIT_CLONE_SECRET_NAME=\n"
        "GIT_CLONE_SSH_SECRET_NAME=\n"
        "GIT_CLONE_SSH_PORT=30622\n"
        "S3_CONTEXT_BUCKET=context-bucket\n"
        "S3_CONTEXT_KEY=trainer.tgz\n"
        "COLMAP_S3_CONTEXT_KEY=colmap.tgz\n"
        "TRAIN_CONTEXT_SUBPATH=splat/images/splat-trainer\n"
        "configure_splat_image_build_context\n"
        'printf \'%s\\n\' "$build_context_source" "$GIT_CLONE_URL" '
        '"$GIT_CLONE_REF" "$TRAIN_CONTEXT_SUBPATH" '
        '"$active_s3_context_bucket" "$active_train_s3_context_key" '
        '"$active_colmap_s3_context_key"\n',
        sources=[SPLAT_BUILD_CONTEXT],
    )

    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.splitlines() == [
        "s3",
        "",
        "",
        "",
        "context-bucket",
        "trainer.tgz",
        "colmap.tgz",
    ]


def test_splat_build_manifest_passes_context_contract_to_template_owner() -> None:
    """The manifest owner should materialize workspace, S3, and template inputs."""

    proc = run_shell(
        "REGISTRY_SECRET_NAME=registry-auth\n"
        "GIT_CLONE_URL=\n"
        "GIT_CLONE_REF=\n"
        "git_auth_env_block=\n"
        "S3_SECRET_NAME=s3-auth\n"
        "active_s3_context_bucket=context-bucket\n"
        "KANIKO_REGISTRY_MIRROR=mirror.example\n"
        "KANIKO_IMAGE_DOWNLOAD_RETRY=3\n"
        "K8S_GIT_CLONE_IMAGE=git-clone:stable\n"
        "git_ssh_env_block=\n"
        "git_ssh_volume_block=\n"
        "git_ssh_volume_mount_block=\n"
        "constrain_scene_job_nodes() { cat; }\n"
        "render_kaniko_job_template() {\n"
        "  printf '%s\\n' \"$KANIKO_CONTEXT\" "
        '"$S3_CONTEXT_BUCKET" "$S3_CONTEXT_KEY" "$*"\n'
        "}\n"
        "render_splat_image_build_job template.yaml build-job image:tag Dockerfile "
        "trainer '            - --build-arg=DEMO=1' context.tgz\n",
        sources=[SPLAT_BUILD_MANIFEST],
    )

    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.splitlines() == [
        "/workspace/trainer",
        "context-bucket",
        "context.tgz",
        "template.yaml build-job image:tag Dockerfile",
    ]


def test_splat_image_builder_preserves_required_environment_failure() -> None:
    """Fail before build setup when the shared environment validator rejects an input."""

    env = os.environ.copy()
    env.pop("K8S_NAMESPACE", None)
    env.pop("REGISTRY_REPO", None)
    env.pop("SPLAT_IMAGE_BUILD_CONFIG_PATH", None)
    proc = subprocess.run(
        ["bash", str(SPLAT_IMAGE_BUILDER)],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert proc.returncode == 2
    assert "Missing required env var: K8S_NAMESPACE" in proc.stderr


def test_stage_source_file_keeps_literal_names_copy_modes_and_symlink_behavior(tmp_path):
    """Stage selected files with the same cp and umask contract as native recipes."""
    root = tmp_path / "repository with spaces"
    context = tmp_path / "build context"
    nested = root / "nested directory"
    nested.mkdir(parents=True)
    (root / "plain.txt").write_bytes(b"root payload")
    source = nested / "[literal]*.sh"
    source.write_bytes(b"executable payload")
    source.chmod(0o751)
    (nested / "alias.sh").symlink_to(source)
    proc = run_shell(
        "umask 027\n"
        + "".join(
            f"k8s_image_stage_source_file {shlex.quote(str(root))} "
            f"{shlex.quote(str(context))} {shlex.quote(path)}\n"
            for path in (
                "plain.txt",
                "nested directory/[literal]*.sh",
                "nested directory/alias.sh",
            )
        ),
        sources=[COMMON_SH],
    )
    assert proc.returncode == 0, proc.stderr
    assert (context / "plain.txt").read_bytes() == b"root payload"
    for name in ("[literal]*.sh", "alias.sh"):
        staged = context / "nested directory" / name
        assert staged.read_bytes() == b"executable payload"
        assert stat.S_IMODE(staged.stat().st_mode) == 0o750
        assert not staged.is_symlink()


def test_stage_source_file_preserves_existing_destination_mode(tmp_path):
    """A repeated selected source replaces bytes without resetting destination modes."""
    root, context = tmp_path / "repository", tmp_path / "context"
    root.mkdir()
    context.mkdir()
    (root / "payload").write_bytes(b"replacement")
    (root / "payload").chmod(0o755)
    staged = context / "payload"
    staged.write_bytes(b"previous")
    staged.chmod(0o600)
    proc = run_shell(
        f"k8s_image_stage_source_file {shlex.quote(str(root))} "
        f"{shlex.quote(str(context))} payload\n",
        sources=[COMMON_SH],
    )
    assert proc.returncode == 0, proc.stderr
    assert staged.read_bytes() == b"replacement"
    assert stat.S_IMODE(staged.stat().st_mode) == 0o600


def test_stage_source_file_propagates_missing_source_and_parent_failures(tmp_path):
    """Native recipes must stop rather than publish after a staging failure."""
    root = tmp_path / "repository"
    root.mkdir()
    blocked = tmp_path / "blocked-context"
    blocked.write_bytes(b"retained")
    (root / "payload").write_bytes(b"source")
    for context, relative in ((tmp_path / "context", "missing"), (blocked, "payload")):
        proc = run_shell(
            f"k8s_image_stage_source_file {shlex.quote(str(root))} "
            f"{shlex.quote(str(context))} {relative}\n"
            "printf unexpected-success\n",
            sources=[COMMON_SH],
        )
        assert proc.returncode != 0
        assert "unexpected-success" not in proc.stdout
    assert blocked.read_bytes() == b"retained"


def test_stage_source_list_stages_each_named_path_and_stops_at_the_first_failure(tmp_path):
    """A source list is the closure: every named path is staged, and a missing one fails.

    A path that ends in / stages its whole folder. A last line without a newline still counts,
    because a dropped entry would build an image that fails only at import time.
    """
    root, context = tmp_path / "repository", tmp_path / "context"
    (root / "pkg").mkdir(parents=True)
    (root / "pkg" / "one.py").write_bytes(b"one")
    (root / "two name.json").write_bytes(b"two")
    (root / "tree" / "sub").mkdir(parents=True)
    (root / "tree" / "sub" / "three.py").write_bytes(b"three")
    (root / "unlisted.py").write_bytes(b"not staged")
    listing = tmp_path / "sources.list"
    # The last line has no newline. It must still be staged.
    listing.write_text("pkg/one.py\ntree/\ntwo name.json", encoding="utf-8")
    proc = run_shell(
        f"k8s_image_stage_source_list {shlex.quote(str(root))} "
        f"{shlex.quote(str(context))} {shlex.quote(str(listing))}\n",
        sources=[COMMON_SH],
    )
    assert proc.returncode == 0, proc.stderr
    staged = sorted(
        path.relative_to(context).as_posix() for path in context.rglob("*") if path.is_file()
    )
    assert staged == ["pkg/one.py", "tree/sub/three.py", "two name.json"]

    listing.write_text("missing.py\npkg/one.py\n", encoding="utf-8")
    failed_context = tmp_path / "failed context"
    proc = run_shell(
        f"set -uo pipefail\nsource {shlex.quote(str(COMMON_SH))}\n"
        f"k8s_image_stage_source_list {shlex.quote(str(root))} "
        f"{shlex.quote(str(failed_context))} {shlex.quote(str(listing))}\n"
        'printf "status=%s" "$?"\n'
    )
    assert proc.stdout.endswith("status=1")
    assert not (failed_context / "pkg" / "one.py").exists()

    listing.write_text("absent/\npkg/one.py\n", encoding="utf-8")
    folder_context = tmp_path / "folder context"
    proc = run_shell(
        f"set -uo pipefail\nsource {shlex.quote(str(COMMON_SH))}\n"
        f"k8s_image_stage_source_list {shlex.quote(str(root))} "
        f"{shlex.quote(str(folder_context))} {shlex.quote(str(listing))}\n"
        'printf "status=%s" "$?"\n'
    )
    assert not proc.stdout.endswith("status=0")
    assert not (folder_context / "pkg" / "one.py").exists()


def _prepare_environment(tmp_path: Path, **values: str) -> dict[str, str]:
    """Return a clean shell environment whose kubectl, python3, and tar checks pass.

    Args:
        tmp_path: Test directory that holds the call log.
        **values: Build settings for this run.

    Returns:
        The environment, with the call log path in ``CALLS``.
    """

    return {"PATH": os.environ["PATH"], "CALLS": str(tmp_path / "calls.log"), **values}


PREPARE_SCRIPT = (
    'kubectl() { echo kubectl >>"$CALLS"; }\n'
    "write_context() {\n"
    '    printf "%s %s\\n" "${1#"$2"/}" "$(ls -A "$2" | wc -l | tr -d " ")" >>"$CALLS"\n'
    '    mkdir "$2/context"\n'
    '    printf "payload\\n" >"$2/context/file.txt"\n'
    '    k8s_image_pack_context "$2/context" "$1"\n'
    "}\n"
    "k8s_image_build_prepare demo-image write_context\n"
    'printf "%s\\n" "$TAG" "$destination_image" "$job_name"\n'
    'printf "%s\\n" "$s3_context_key" "$archive_path"\n'
    'printf "%s\\n" "$build_scratch" >>"$CALLS"\n'
)


def test_build_prepare_exports_the_context_before_any_cluster_command(tmp_path: Path) -> None:
    """Give the context function an empty scratch folder, export, and stop with status 0."""

    output = tmp_path / "exported.tgz"
    env = _prepare_environment(tmp_path, TAG="release/1:2", BUILD_CONTEXT_OUTPUT=str(output))

    proc = run_shell(PREPARE_SCRIPT, env, sources=[COMMON_SH])

    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == f"Build context: {output}\n"
    assert (tmp_path / "calls.log").read_text() == "context.tgz 0\n"
    with tarfile.open(output) as archive:
        member = archive.extractfile("./file.txt")
        assert member is not None and member.read() == b"payload\n"


def test_build_prepare_settles_identity_and_keeps_a_prepared_archive(tmp_path: Path) -> None:
    """Skip the context function for a prepared archive, and remove only the scratch folder."""

    prepared = tmp_path / "prepared.tgz"
    prepared.write_bytes(b"prepared context")
    env = _prepare_environment(
        tmp_path,
        TAG="release/1:2",
        BUILD_CONTEXT_INPUT=str(prepared),
        IHV_IMAGE_BUILD_JOB_NAME="build-fixture",
        REGISTRY_REPO="registry.invalid:5000/group",
    )

    proc = run_shell(PREPARE_SCRIPT, env, sources=[COMMON_SH])

    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.splitlines() == [
        "release-1-2",
        "registry.invalid:5000/group/demo-image:release-1-2",
        "build-fixture",
        "buildctx/demo-image-release-1-2.tgz",
        str(prepared),
    ]
    (scratch,) = (tmp_path / "calls.log").read_text().splitlines()
    assert not Path(scratch).exists()
    assert prepared.read_bytes() == b"prepared context"
