"""Test content selection, publication failures, and the native context contract."""

import io
import json
import os
from pathlib import Path
import subprocess
import tarfile
import urllib.error

import pytest
import yaml

from k8s.images import image_push_pipeline as pipeline
from tests.support.gitlab_runner_support import load_runner
from tests.support.image_pin_support import OUR_REGISTRY, assert_pinned
from tests.support.k8s_manifest_support import manifest_documents, pod_spec_of
from tests.support.shell_script_test_support import write_executable


ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def colmap_prepare_commands(tmp_path, monkeypatch):
    """Fail if context preparation tries to contact Kubernetes or object storage."""
    commands = tmp_path / "bin"
    commands.mkdir()
    for name in ("kubectl", "aws"):
        write_executable(commands / name, "#!/bin/sh\nexit 91\n")
    monkeypatch.setenv("PATH", f"{commands}:{os.environ['PATH']}")
    return commands


@pytest.mark.usefixtures("colmap_prepare_commands")
def test_colmap_plan_archives_the_reviewed_geometry_worker(tmp_path, monkeypatch):
    """Prepare the COLMAP image with the real builder and no cluster access."""
    monkeypatch.setenv("COLMAP_DOCKERFILE", "overridden.Dockerfile")
    monkeypatch.setenv("BUILD_TRAIN_FINAL", "1")
    report = tmp_path / "context.tgz"
    image = pipeline.IMAGES["colmap-runner"]
    prepared = pipeline.prepare(ROOT, image, report)
    assert prepared.image.name == "colmap-runner"
    with tarfile.open(report) as bundle:
        source = bundle.extractfile("ingestion/workflows/splat_geometry.py")
        dockerfile = bundle.extractfile("splat/images/colmap-runner/Dockerfile")
        assert source is not None and dockerfile is not None
        assert source.read() == (ROOT / "ingestion/workflows/splat_geometry.py").read_bytes()
        assert b"ingestion.workflows.splat_geometry --help" in dockerfile.read()


@pytest.mark.parametrize(
    "key, rebased", [("colmap-runner", False), ("colmap-runner-caspar", True)]
)
def test_colmap_builder_uploads_the_ci_archive_and_uses_the_review_job_name(
    tmp_path, colmap_prepare_commands, monkeypatch, key, rebased
):
    """Run the publish-side builder with the same archive and a single captured Job.

    The Caspar image builds on a pinned COLMAP runner, and the plain image on its own default.
    """
    path = tmp_path / "prepared.tgz"
    monkeypatch.setenv("COLMAP_BASE_IMAGE", "unreviewed:latest")
    image = pipeline.IMAGES[key]
    base = dict(image.environment)["COLMAP_BASE_IMAGE"]
    if rebased:
        assert_pinned(base, OUR_REGISTRY + "colmap-runner")
    else:
        assert base == ""
    prepared = pipeline.prepare(ROOT, image, path)
    commands = colmap_prepare_commands
    write_executable(
        commands / "aws",
        "#!/usr/bin/env bash\nset -euo pipefail\n"
        'cp "${@: -2:1}" "$CAPTURE_ARCHIVE"\n'
        'printf "%s\\n" "${@: -1}" > "$CAPTURE_DESTINATION"\n',
    )
    write_executable(
        commands / "kubectl",
        "#!/usr/bin/env bash\nset -euo pipefail\n"
        '[[ "$3" == apply && "$4" == -f && ! -e "$CAPTURE_JOB" ]]\n'
        'cp "$5" "$CAPTURE_JOB"\n',
    )
    uploaded = tmp_path / "uploaded.tgz"
    destination = tmp_path / "destination.txt"
    manifest = tmp_path / "job.yaml"
    tag = f"inputs-{prepared.inputs_sha256}"
    job_name = "ihv-review-6066-417"
    environment = {
        **pipeline.builder_environment(image),
        "BUILD_CONTEXT_INPUT": str(prepared.archive),
        "IHV_IMAGE_BUILD_JOB_NAME": job_name,
        "WAIT_FOR_COMPLETION": "0",
        "KUBECTL_VALIDATE": "true",
        "K8S_NAMESPACE": "ihv-cenic",
        "S3_CONTEXT_BUCKET": "test-contexts",
        "S3_CONTEXT_KEY_PREFIX": "buildctx",
        "COLMAP_S3_CONTEXT_KEY": "another-archive.tgz",
        "TAG": tag,
        "AWS_ACCESS_KEY_ID": "test-key",
        "AWS_SECRET_ACCESS_KEY": "test-secret",
        "S3_ENDPOINT_URL": "https://s3.example.test",
        "CAPTURE_ARCHIVE": str(uploaded),
        "CAPTURE_DESTINATION": str(destination),
        "CAPTURE_JOB": str(manifest),
    }
    run = subprocess.run(
        ["bash", image.builder],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert run.returncode == 0, run.stderr
    assert uploaded.read_bytes() == prepared.archive.read_bytes()
    context_key = f"buildctx/{key}-{tag}.tgz"
    assert destination.read_text().strip() == f"s3://test-contexts/{context_key}"
    job = yaml.safe_load(manifest.read_text())
    assert job["metadata"]["name"] == job_name
    pod = pod_spec_of(job)
    init = {entry["name"]: entry for entry in pod["initContainers"]}
    context = {item["name"]: item.get("value") for item in init["fetch-context"]["env"]}
    assert context["S3_CONTEXT_KEY"] == context_key
    clone = {item["name"]: item.get("value") for item in init["git-clone"]["env"]}
    assert clone["GIT_CLONE_URL"] == ""
    (kaniko,) = pod["containers"]
    args = kaniko["args"]
    assert "--dockerfile=Dockerfile" in args
    assert f"--destination={environment['REGISTRY_REPO']}/{key}:{tag}" in args
    assert [arg for arg in args if arg.startswith("--build-arg=COLMAP_BASE_IMAGE=")] == (
        [f"--build-arg=COLMAP_BASE_IMAGE={base}"] if base else []
    )


def archive(path, rows):
    """Write controlled tar metadata and file bytes."""
    with tarfile.open(path, "w:gz") as bundle:
        for name, content, mode, mtime in rows:
            member = tarfile.TarInfo(name)
            member.size = len(content)
            member.mode = mode
            member.mtime = mtime
            bundle.addfile(member, io.BytesIO(content))
    return path


def test_hash_ignores_order_and_time_but_tracks_all_build_payload_changes(tmp_path):
    """Ignore member order and times, but change the digest on any file, byte, or mode edit."""
    original = [("./a", b"a", 0o644, 1), ("./b", b"b", 0o755, 1)]
    expected = pipeline.context_digest(archive(tmp_path / "a.tgz", original))
    reordered = [("b", b"b", 0o755, 99), ("a", b"a", 0o644, 20)]
    assert pipeline.context_digest(archive(tmp_path / "b.tgz", reordered)) == expected
    for changed in (
        original[:1],
        [("./a", b"new", 0o644, 1), original[1]],
        [("./renamed", b"a", 0o644, 1), original[1]],
        [("./a", b"a", 0o755, 1), original[1]],
    ):
        assert pipeline.context_digest(archive(tmp_path / "c.tgz", changed)) != expected


@pytest.mark.parametrize("name", ["../escape", "/absolute", "./a"])
def test_hash_rejects_unsafe_or_duplicate_paths(tmp_path, name):
    """Reject a context archive with a parent, absolute, or duplicate member path."""
    with pytest.raises(ValueError):
        pipeline.context_digest(
            archive(tmp_path / "bad.tgz", [("a", b"a", 0o644, 1), (name, b"b", 0o644, 1)])
        )


def test_hash_tracks_symlink_target_and_rejects_devices(tmp_path):
    """Hash a symlink by its target and reject device members in the context archive."""
    digests = []
    for target in ("a", "b"):
        path = tmp_path / "link.tgz"
        with tarfile.open(path, "w") as bundle:
            member = tarfile.TarInfo("link")
            member.type = tarfile.SYMTYPE
            member.linkname = target
            bundle.addfile(member)
        digests.append(pipeline.context_digest(path))
    assert digests[0] != digests[1]
    with tarfile.open(path, "w") as bundle:
        member.type = tarfile.CHRTYPE
        bundle.addfile(member)
    with pytest.raises(ValueError, match="Unsupported"):
        pipeline.context_digest(path)


def test_recipe_and_builder_override_changes_change_the_input_tag(tmp_path, monkeypatch):
    """Change the input tag when a build recipe, the catalog, or a builder override changes."""
    image = pipeline.IMAGES["api"]
    paths = [
        image.builder,
        "splat/k8s/jobs/build-train-image.job.yaml",
        "k8s/jobs/manifest_rendering.sh",
        "k8s/images/k8s_runtime_images.sh",
        "k8s/images/k8s_image_build_common.sh",
        "k8s/images/native-image-catalog.tsv",
    ]
    for name in paths:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("recipe")

    def stage(*args, **kwargs):
        assert "BUILD_CONTEXT_INPUT" not in kwargs["env"]
        archive(Path(kwargs["env"]["BUILD_CONTEXT_OUTPUT"]), [("a", b"a", 0o644, 1)])

    monkeypatch.setattr(pipeline.subprocess, "run", stage)
    monkeypatch.setenv("BUILD_CONTEXT_INPUT", "must-not-leak")
    output = tmp_path / "context.tgz"
    original = pipeline.prepare(tmp_path, image, output).inputs_sha256
    (tmp_path / paths[1]).write_text("new native build option")
    changed = pipeline.prepare(tmp_path, image, output).inputs_sha256
    assert changed != original
    (tmp_path / "k8s/images/native-image-catalog.tsv").write_text(
        "changed native image identity"
    )
    catalog_changed = pipeline.prepare(tmp_path, image, output).inputs_sha256
    assert catalog_changed != changed
    changed = catalog_changed
    monkeypatch.setenv("KANIKO_IMAGE", "executor@sha256:" + "a" * 64)
    assert pipeline.prepare(tmp_path, image, output).inputs_sha256 != changed


@pytest.mark.parametrize("image_key", ["api", "sorter"])
def test_resource_inputs_only_affect_templates_that_consume_them(
    tmp_path, monkeypatch, image_key
):
    """Hash the shared policy and consumed overrides without changing legacy templates."""
    image = pipeline.IMAGES[image_key]
    template = (
        "k8s/jobs/build-support-image.job.yaml"
        if image_key == "sorter"
        else "splat/k8s/jobs/build-train-image.job.yaml"
    )
    for name in [
        image.builder,
        template,
        "k8s/jobs/manifest_rendering.sh",
        "k8s/images/k8s_runtime_images.sh",
        "k8s/images/k8s_image_build_common.sh",
        "k8s/images/native-image-catalog.tsv",
        "k8s/images/k8s_image_build_resources.sh",
    ]:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("recipe")
    if image_key != "sorter":
        (tmp_path / template).write_text(
            "__IMAGE_BUILD_RESOURCE_TRAIN_KANIKO_MEMORY__ "
            "__K8S_AWS_CLI_IMAGE__ __K8S_BUILD_TOOLS_IMAGE__"
        )

    def stage(*args, **kwargs):
        archive(Path(kwargs["env"]["BUILD_CONTEXT_OUTPUT"]), [("a", b"a", 0o644, 1)])

    monkeypatch.setattr(pipeline.subprocess, "run", stage)
    output = tmp_path / "context.tgz"
    original = pipeline.prepare(tmp_path, image, output).inputs_sha256
    policy = tmp_path / "k8s/images/k8s_image_build_resources.sh"
    policy.write_text("changed resource defaults")
    changed = pipeline.prepare(tmp_path, image, output).inputs_sha256
    assert (changed != original) == (image_key != "sorter")
    monkeypatch.setenv("IMAGE_BUILD_RESOURCE_TRAIN_KANIKO_MEMORY", "40Gi")
    selected = pipeline.prepare(tmp_path, image, output).inputs_sha256
    assert (selected != changed) == (image_key != "sorter")
    monkeypatch.setenv("IMAGE_BUILD_RESOURCE_UNUSED_MEMORY", "20Gi")
    assert pipeline.prepare(tmp_path, image, output).inputs_sha256 == selected
    for key in ("K8S_AWS_CLI_IMAGE", "K8S_BUILD_TOOLS_IMAGE"):
        monkeypatch.setenv(key, "registry.example/tenant/helper:custom")
        changed_helper = pipeline.prepare(tmp_path, image, output).inputs_sha256
        assert (changed_helper != selected) == (image_key != "sorter")
        assert pipeline.builder_environment(image)[key] == (
            "registry.example/tenant/helper:custom"
        )
        selected = changed_helper
    assert pipeline.builder_environment(image)["IMAGE_BUILD_RESOURCE_TRAIN_KANIKO_MEMORY"] == (
        "40Gi"
    )
    if image_key == "sorter":
        policy.unlink()
        assert pipeline.prepare(tmp_path, image, output).inputs_sha256 == selected


@pytest.mark.parametrize("key", pipeline.IMAGES)
def test_canonical_context_is_available_without_cluster_calls(tmp_path, monkeypatch, key):
    """Prepare each image context with a stable digest, no cluster call, and no bytecode."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    kubectl = bin_dir / "kubectl"
    write_executable(kubectl, "#!/bin/sh\necho 'Unexpected cluster call' >&2\nexit 99\n")
    monkeypatch.setenv("PATH", str(bin_dir) + os.pathsep + os.environ["PATH"])
    prepared = pipeline.prepare(ROOT, pipeline.IMAGES[key], tmp_path / "context.tgz")
    assert prepared.image == pipeline.IMAGES[key]
    assert prepared.archive == tmp_path / "context.tgz"
    digest = prepared.inputs_sha256
    assert len(digest) == 64
    assert (
        digest
        == pipeline.prepare(ROOT, pipeline.IMAGES[key], tmp_path / "again.tgz").inputs_sha256
    )
    with tarfile.open(tmp_path / "context.tgz") as bundle:
        assert not any("__pycache__" in member.name for member in bundle)


def test_published_content_tag_skips_builder(tmp_path, monkeypatch):
    """Reuse an image whose input tag is already published and never run the builder."""
    monkeypatch.setattr(pipeline, "registry_digest", lambda reference: "sha256:" + "a" * 64)
    monkeypatch.setattr(pipeline.subprocess, "run", lambda *a, **k: pytest.fail("Rebuild"))
    result = pipeline.publish(
        ROOT,
        pipeline.PreparedImage(pipeline.IMAGES["api"], tmp_path / "context.tgz", "b" * 64),
        tmp_path / "r.json",
    )
    assert result["status"] == "reused"
    assert result["image"].endswith(":inputs-" + "b" * 64)
    assert result["immutable_image"].endswith("@sha256:" + "a" * 64)


@pytest.mark.parametrize("passes", [True, False])
def test_reused_dagster_image_requires_native_import_check(tmp_path, monkeypatch, passes):
    """Record a reused Dagster image only after its native import check passes."""
    digest = "sha256:" + "a" * 64
    image = pipeline.IMAGES["dagster"]
    prepared = pipeline.PreparedImage(image, tmp_path / "context.tgz", "b" * 64)
    report = tmp_path / "r.json"
    immutable = f"registry.example/tenant/{image.name}@{digest}"
    script = "ingestion/deploy/dagster/verify_dagster_image_in_k8s.sh"
    monkeypatch.setenv("REGISTRY_REPO", "registry.example/tenant")
    monkeypatch.setattr(pipeline, "registry_digest", lambda reference: digest)
    verified = []

    def verify(command, *, cwd, check):
        assert command == ["bash", script, immutable]
        assert cwd == ROOT and check
        saved = json.loads(report.read_text())
        assert saved["status"] == "pending"
        assert "immutable_image" not in saved
        verified.append(command[-1])
        if not passes:
            raise subprocess.CalledProcessError(1, command)

    monkeypatch.setattr(pipeline.subprocess, "run", verify)

    if passes:
        result = pipeline.publish(ROOT, prepared, report)
        assert result["status"] == "reused"
        assert result["immutable_image"] == immutable
        assert json.loads(report.read_text()) == result
    else:
        with pytest.raises(subprocess.CalledProcessError):
            pipeline.publish(ROOT, prepared, report)
        saved = json.loads(report.read_text())
        assert saved["status"] == "pending"
        assert "immutable_image" not in saved
    assert verified == [immutable]


def test_absent_content_tag_builds_and_requires_readback(tmp_path, monkeypatch):
    """Build an absent input tag from the local context, wait, and read back its digest."""
    responses = iter([None, "sha256:" + "a" * 64])
    monkeypatch.setattr(pipeline, "registry_digest", lambda reference: next(responses))
    calls = []
    monkeypatch.setattr(pipeline.subprocess, "run", lambda *a, **k: calls.append((a, k)))
    monkeypatch.setenv("BUILD_CONTEXT_OUTPUT", "must-not-leak")
    monkeypatch.setenv("BUILD_CONTEXT_INPUT", "must-not-leak")
    monkeypatch.setenv("WAIT_FOR_COMPLETION", "0")
    result = pipeline.publish(
        ROOT,
        pipeline.PreparedImage(pipeline.IMAGES["sorter"], tmp_path / "context.tgz", "b" * 64),
        tmp_path / "r.json",
    )
    assert result["status"] == "published"
    assert calls[0][0][0] == ["bash", "k8s/images/build_support_image_in_k8s.sh"]
    env = calls[0][1]["env"]
    assert env["TAG"] == "inputs-" + "b" * 64
    assert env["WAIT_FOR_COMPLETION"] == "1"
    assert env["BUILD_CONTEXT_UPLOAD_MODE"] == "local"
    assert env["DOCKERFILE"] == "ingestion/deploy/sorter/k8s/Dockerfile.sort-unsorted"
    assert "BUILD_CONTEXT_OUTPUT" not in env
    assert env["BUILD_CONTEXT_INPUT"] == str(tmp_path / "context.tgz")


@pytest.mark.parametrize("failure", ["probe", "build", "readback"])
def test_failures_do_not_claim_publication(tmp_path, monkeypatch, failure):
    """Leave the receipt pending when the probe, build, or digest readback fails."""

    def probe(reference):
        if failure == "probe":
            raise RuntimeError("Authentication failure")
        return None

    def build(*args, **kwargs):
        if failure == "build":
            raise subprocess.CalledProcessError(1, "builder")

    monkeypatch.setattr(pipeline, "registry_digest", probe)
    monkeypatch.setattr(pipeline.subprocess, "run", build)
    report = tmp_path / "r.json"
    with pytest.raises((RuntimeError, subprocess.CalledProcessError)):
        pipeline.publish(
            ROOT,
            pipeline.PreparedImage(pipeline.IMAGES["api"], tmp_path / "context.tgz", "b" * 64),
            report,
        )
    assert json.loads(report.read_text())["status"] == "pending"


def _registry_calls(monkeypatch, token_errors, manifest_errors):
    """Fail each registry call with its listed errors, then return a digest."""
    from k8s.images import gitlab_registry as registry

    calls = {"token": 0, "manifest": 0, "sleep": [], "secret": 0}

    def credentials(*args, **kwargs):
        calls["secret"] += 1
        return ("u", "p")

    monkeypatch.setattr(registry, "registry_credentials", credentials)

    def answer(name, errors, value):
        calls[name] += 1
        if errors:
            raise errors.pop(0)
        return value

    token = ("t", "c")
    monkeypatch.setattr(
        registry, "fetch_registry_token", lambda *args: answer("token", token_errors, token)
    )
    manifest = ({}, {}, "d")
    monkeypatch.setattr(
        registry, "fetch_manifest", lambda *args: answer("manifest", manifest_errors, manifest)
    )
    monkeypatch.setattr(registry.time, "sleep", calls["sleep"].append)
    return calls


def dns_error():
    return urllib.error.URLError(OSError(-3, "Try again"))


def test_registry_lookup_retries_network_errors_before_any_http_status(monkeypatch):
    """Retry registry network errors with backoff, and read the credential Secret once."""
    network = [ConnectionResetError(), TimeoutError()]
    calls = _registry_calls(monkeypatch, [dns_error()], network)

    assert pipeline.registry_digest("registry.test/group/image:tag") == "d"
    assert calls["token"] == 4 and calls["manifest"] == 3
    assert calls["sleep"] == [5, 10, 20]
    # The Secret is read once, so a retry does not depend on the Kubernetes API.
    assert calls["secret"] == 1


def test_registry_lookup_raises_the_last_network_error_after_four_attempts(monkeypatch):
    """Raise the last network error after four registry attempts and three backoff waits."""
    calls = _registry_calls(monkeypatch, [], [dns_error() for _ in range(4)])

    with pytest.raises(urllib.error.URLError):
        pipeline.registry_digest("registry.test/group/image:tag")
    assert calls["manifest"] == 4 and calls["sleep"] == [5, 10, 20]


@pytest.mark.parametrize("code", [401, 403, 404, 429, 500])
def test_registry_only_treats_authenticated_manifest_404_as_absent(monkeypatch, code):
    """Treat only a manifest 404 as absent, and raise other HTTP statuses with no retry."""
    error = urllib.error.HTTPError("https://example.test", code, "error", {}, None)
    calls = _registry_calls(monkeypatch, [], [error])

    if code == 404:
        assert pipeline.registry_digest("registry.test/group/image:tag") is None
    else:
        with pytest.raises(urllib.error.HTTPError):
            pipeline.registry_digest("registry.test/group/image:tag")
    # An HTTP status is an answer from the registry, so the lookup does not repeat.
    assert calls["manifest"] == 1 and calls["sleep"] == []


def test_pipeline_covers_catalog_and_publishes_on_request_from_the_default_branch():
    """Publish catalog images from the default branch only when a pipeline asks for them."""
    config = yaml.safe_load((ROOT / ".gitlab-ci.yml").read_text())
    job = config["publish-review-image"]
    assert set(job["parallel"]["matrix"][0]["REVIEW_IMAGE"]) == set(pipeline.IMAGES)
    assert config["workflow"]["rules"][0] == {
        "if": "$CI_PIPELINE_SOURCE =~ /^(push|web|api)$/"
        " && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH"
    }
    assert config["workflow"]["rules"][-1] == {"when": "never"}
    assert job["resource_group"] == "review-image-builds"
    assert job["tags"] == ["ihv-review-images"]
    assert job["variables"]["BUILD_CONTEXT_UPLOAD_MODE"] == "local"
    assert job["variables"]["RUNNER_SCRIPT_TIMEOUT"] == "2h50m"
    assert job["variables"]["RUNNER_AFTER_SCRIPT_TIMEOUT"] == "2m"
    assert job["before_script"] == [
        "source k8s/runtime/kubectl_runtime.sh",
        "ensure_kubectl_incluster_config",
    ]
    assert job["after_script"][:2] == job["before_script"]
    assert "--reconcile" in job["after_script"][-1]
    assert job["rules"] == [
        {"if": '$CI_PIPELINE_SOURCE == "schedule"', "when": "never"},
        {
            "if": '$CI_PIPELINE_SOURCE == "push"'
            ' && ($REVIEW_IMAGE_FILTER == null || $REVIEW_IMAGE_FILTER == "")',
            "when": "never",
        },
        {
            "if": "$REVIEW_IMAGE_FILTER && $REVIEW_IMAGE != $REVIEW_IMAGE_FILTER",
            "when": "never",
        },
        {"when": "on_success"},
    ]
    assert job["needs"] == []
    assert "--publish" in job["script"][-1]
    assert config["stages"] == ["check", "publish"]


def test_a_newer_pipeline_cancels_old_checks_but_never_an_image_publish():
    """Let a later push stop the checks of an older commit but never its image publish.

    A publish job waits for the review-image-builds lock, and GitLab counts a waiting job as
    not started. In the default auto-cancel mode a later push on main then canceled the whole
    older pipeline, its requested publish too (December 22).
    """
    config = yaml.safe_load((ROOT / ".gitlab-ci.yml").read_text())
    assert config["workflow"]["auto_cancel"] == {"on_new_commit": "interruptible"}

    def interruptible(name: str) -> bool:
        job = config[name]
        return job.get(
            "interruptible", config.get(job.get("extends", ""), {}).get("interruptible", False)
        )

    for name in ("lint", "build", "test", "titiler-cases"):
        assert interruptible(name) is True, name
    # The weekly audit and the image publish run to the end once a pipeline asks for them.
    assert interruptible("dependency-audit") is False
    assert interruptible("publish-review-image") is False


def test_project_runner_keeps_management_and_publication_permissions_separate():
    """Split runner and builder accounts, scope both to the namespace, and lock the runner."""
    values, runner = load_runner()
    kubernetes = runner["kubernetes"]
    assert runner["limit"] == values["concurrent"] == 4
    assert runner["request_concurrency"] <= values["concurrent"]
    assert values["rbac"] == {"create": False, "clusterWideAccess": False}
    assert values["serviceAccount"]["name"] == "ihv-image-runner"
    assert kubernetes["service_account"] == "ihv-image-builder"
    assert kubernetes["namespace"] == "ihv-cenic"
    assert kubernetes["namespace_overwrite_allowed"] == ""
    assert kubernetes["service_account_overwrite_allowed"] == "^ihv-check-jobs$"
    assert kubernetes["bearer_token_overwrite_allowed"] is False
    assert kubernetes["privileged"] is False
    assert kubernetes["image"] in kubernetes["allowed_images"]
    resources = manifest_documents(ROOT / "k8s/ci/runner-rbac.yaml")
    assert {row["kind"] for row in resources} <= {"ServiceAccount", "Role", "RoleBinding"}
    assert all(row["metadata"]["namespace"] == "ihv-cenic" for row in resources)
    roles = {row["metadata"]["name"]: row for row in resources if row["kind"] == "Role"}
    for role in roles.values():
        for rule in role["rules"]:
            assert "*" not in rule["resources"]
            assert "*" not in rule["verbs"]
            assert not {"deployments", "persistentvolumeclaims", "nodes", "namespaces"} & set(
                rule["resources"]
            )
    build_rules = roles["ihv-image-builder"]["rules"]
    secret_rule = next(rule for rule in build_rules if rule["resources"] == ["secrets"])
    assert secret_rule["verbs"] == ["get"]
    assert set(secret_rule["resourceNames"]) == {"gitlab-registry-push", "s3-credentials"}
    registration = json.loads((ROOT / "k8s/ci/runner-registration.json").read_text())
    assert registration["runner_type"] == "project_type"
    assert registration["project_id"] == 6066
    assert registration["locked"] is True
    assert registration["paused"] is True
    assert registration["run_untagged"] is False
    assert registration["access_level"] == "ref_protected"
    assert registration["tag_list"] == ["ihv-review-images"]


def test_plan_cli_writes_receipt_without_publication(tmp_path, monkeypatch):
    """Write a planned receipt in plan mode and never publish."""
    monkeypatch.setattr(
        pipeline,
        "prepare",
        lambda root, image, archive: pipeline.PreparedImage(image, archive, "a" * 64),
    )
    monkeypatch.setattr(pipeline, "publish", lambda *args: pytest.fail("Publication"))
    report = tmp_path / "out" / "r.json"
    assert pipeline.main(["--image", "api", "--report", str(report)]) == 0
    assert json.loads(report.read_text())["status"] == "planned"
