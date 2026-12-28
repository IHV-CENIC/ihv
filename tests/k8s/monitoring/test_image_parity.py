"""Compare the images of our live workloads with the images that our repos name."""

from __future__ import annotations

from datetime import date
import gzip
import json
from pathlib import Path
import subprocess
from typing import Any

import pytest

from k8s.monitoring import image_parity as parity

WEB = "registry.example/web@sha256:" + "a" * 64
WEB_NEW = "registry.example/web@sha256:" + "b" * 64
SIDECAR = "registry.example/sidecar:1.0"


def _workload(
    kind: str,
    name: str,
    images: dict[str, str],
    labels: dict[str, str] | None = None,
    annotations: dict[str, str] | None = None,
) -> dict[str, Any]:
    pod = {"containers": [{"name": key, "image": value} for key, value in images.items()]}
    spec: dict[str, Any] = {"template": {"spec": pod}}
    if kind == "CronJob":
        spec = {"jobTemplate": {"spec": spec}}
    metadata: dict[str, Any] = {"name": name, "namespace": "ihv-cenic"}
    if labels:
        metadata["labels"] = labels
    if annotations:
        metadata["annotations"] = annotations
    return {"kind": kind, "metadata": metadata, "spec": spec}


def _entry(kind: str, name: str, images: dict[str, str], file: str = "ihv:app.yaml"):
    return {
        "kind": kind,
        "namespace": "ihv-cenic",
        "name": name,
        "file": file,
        "images": images,
    }


def test_container_images_read_init_containers_and_cron_job_templates() -> None:
    """A CronJob keeps its Pod template under its Job template, and init containers count."""
    item = _workload("CronJob", "backup", {"backup": WEB})
    pod = item["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    pod["initContainers"] = [{"name": "wait", "image": SIDECAR}, {"name": "patch-only"}]
    assert parity.container_images(item) == {"wait": SIDECAR, "backup": WEB}


def test_a_live_image_that_differs_from_each_repo_manifest_is_a_finding() -> None:
    """The finding names the container, both images, and the closest repo file."""
    live = {
        ("Deployment", "ihv-cenic", "web"): _workload(
            "Deployment", "web", {"web": WEB, "sidecar": SIDECAR}
        )
    }
    index = [
        _entry("Deployment", "web", {"web": WEB_NEW, "sidecar": "other:2"}, "ihv:old.yaml"),
        _entry("Deployment", "web", {"web": WEB_NEW, "sidecar": SIDECAR}, "ihv:web.yaml"),
    ]
    findings, managed = parity.parity_findings(index, live)
    assert findings == [
        {
            "check": "image",
            "object": "Deployment ihv-cenic/web",
            "detail": f"web: live {WEB}, repo {WEB_NEW}",
            "file": "ihv:web.yaml",
        }
    ]
    assert managed == {}


def test_any_matching_manifest_patches_and_placeholders_give_no_finding() -> None:
    """A second manifest, an image-less patch, or an image filled in at apply time match."""
    live = {
        ("Deployment", "ihv-cenic", "web"): _workload("Deployment", "web", {"web": WEB}),
        ("CronJob", "ihv-cenic", "patched"): _workload("CronJob", "patched", {"run": WEB}),
        ("Deployment", "ihv-cenic", "comments"): _workload(
            "Deployment", "comments", {"comments": WEB, "web": WEB}
        ),
    }
    index = [
        _entry("Deployment", "web", {"web": WEB_NEW}, "ihv:old.yaml"),
        _entry("Deployment", "web", {"web": WEB}, "mcp:web.yaml"),
        _entry("CronJob", "patched", {}, "ihv:patch.yaml"),
        _entry("Deployment", "comments", {"comments": "__COMMENTS_IMAGE__", "web": WEB}),
    ]
    assert parity.parity_findings(index, live) == ([], {})


def test_a_live_workload_with_no_repo_manifest_is_a_finding_unless_a_manager_owns_it() -> None:
    """A Helm release and a Spilo cluster have their own source, so the report counts them."""
    helm = {"app.kubernetes.io/managed-by": "Helm"}
    live = {
        ("Deployment", "ihv-cenic", "proxy"): _workload("Deployment", "proxy", {"p": WEB}),
        ("Deployment", "ihv-cenic", "hub"): _workload(
            "Deployment",
            "hub",
            {"hub": WEB},
            labels=helm,
            annotations={"meta.helm.sh/release-name": "jhub"},
        ),
        ("StatefulSet", "ihv-cenic", "db"): _workload(
            "StatefulSet",
            "db",
            {"postgres": WEB},
            labels={"application": "spilo", "cluster-name": "db"},
        ),
        ("Deployment", "ihv-cenic", "runner"): _workload(
            "Deployment", "runner", {"r": WEB}, labels={"heritage": "Helm", "release": "ci"}
        ),
    }
    findings, managed = parity.parity_findings([], live)
    assert findings == [
        {
            "check": "unmanaged",
            "object": "Deployment ihv-cenic/proxy",
            "detail": "no repo manifest",
        }
    ]
    assert managed == {"Helm release ci": 1, "Helm release jhub": 1, "Spilo cluster db": 1}


def _git(root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(root), *args], check=True, capture_output=True, text=True
    )
    return result.stdout.strip()


def test_the_index_reads_the_tracked_manifests_of_each_checkout(tmp_path: Path) -> None:
    """Records, tests, archives, untracked files, templates, and other namespaces stay out."""
    root = tmp_path / "ihv"
    root.mkdir()
    _git(root, "init", "-q")
    manifest = (
        "kind: List\nitems:\n"
        "  - kind: Deployment\n    metadata: {name: web, namespace: ihv-cenic}\n"
        "    spec: {template: {spec: {containers: [{name: web, image: web:1}]}}}\n"
        "---\nkind: CronJob\nmetadata: {name: patch, namespace: nrp-thingsboard}\n"
        "spec: {jobTemplate: {spec: {template: {spec: {containers: [{name: run}]}}}}}\n"
        "---\nkind: Deployment\nmetadata: {name: other, namespace: elsewhere}\nspec: {}\n"
    )
    other = "kind: Deployment\nmetadata: {name: skip, namespace: ihv-cenic}\nspec: {}\n"
    files = {
        "k8s/app.yaml": manifest,
        "tmp/tasks/record.yaml": other,
        "tests/fixture.yaml": other,
        "k8s/archive/old.yaml": other,
        "chart/templates/web.yaml": "kind: {{ .Values.kind }}\n",
    }
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    _git(root, "add", ".")
    (root / "untracked.yaml").write_text(other)
    _git(root, "-c", "user.name=t", "-c", "user.email=t@example", "commit", "-qm", "init")
    index = parity.build_index([root])
    assert index["sources"] == {"ihv": _git(root, "rev-parse", "HEAD")}
    assert index["workloads"] == [
        {
            "kind": "CronJob",
            "namespace": "nrp-thingsboard",
            "name": "patch",
            "file": "ihv:k8s/app.yaml",
            "images": {},
        },
        {
            "kind": "Deployment",
            "namespace": "ihv-cenic",
            "name": "web",
            "file": "ihv:k8s/app.yaml",
            "images": {"web": "web:1"},
        },
    ]


def test_the_report_command_reads_live_files_and_exits_1_on_an_open_finding(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """An acknowledgement covers a known difference, such as a rollout that waits for us."""
    index = {
        "sources": {"ihv": "abc"},
        "workloads": [_entry("Deployment", "web", {"web": WEB})],
    }
    with gzip.open(tmp_path / "index.json.gz", "wt") as handle:
        json.dump(index, handle)
    live = {"items": [_workload("Deployment", "web", {"web": WEB_NEW})]}
    (tmp_path / "live.json").write_text(json.dumps(live))
    finding = {
        "check": "image",
        "object": "Deployment ihv-cenic/web",
        "detail": f"web: live {WEB_NEW}, repo {WEB}",
    }
    review = date.today().isoformat()
    acknowledged = {"acknowledged": [finding | {"reason": "rollout waits", "review": review}]}
    (tmp_path / "config.json").write_text("{}")
    (tmp_path / "ack.json").write_text(json.dumps(acknowledged))
    argv = ["report", "--index", str(tmp_path / "index.json.gz")]
    argv += ["--live", str(tmp_path / "live.json")]
    assert parity.main([*argv, "--config", str(tmp_path / "config.json")]) == 1
    printed = json.loads(capsys.readouterr().out)
    assert printed["open"] == [finding | {"file": "ihv:app.yaml"}]
    assert printed["checked"] == {"live": 1, "index": 1}
    assert printed["sources"] == {"ihv": "abc"}
    assert parity.main([*argv, "--config", str(tmp_path / "ack.json")]) == 0


def test_the_report_reads_each_workload_kind_once_per_namespace() -> None:
    """A failed read is an error of the report, and its workloads give no finding."""
    calls = []

    def list_items(kind: str, namespace: str) -> list[dict[str, Any]]:
        calls.append((kind, namespace))
        if kind == "CronJob":
            raise OSError("timed out")
        return []

    index = [_entry("CronJob", "gone", {"run": WEB})]
    result = parity.report({}, {"workloads": index}, list_items, date(2026, 12, 22))
    assert sorted(calls) == sorted(
        (kind, namespace)
        for kind in ("CronJob", "Deployment", "StatefulSet")
        for namespace in ("ihv-cenic", "nrp-thingsboard")
    )
    assert result["open"] == []
    assert result["errors"] == [
        "CronJob ihv-cenic: OSError: timed out",
        "CronJob nrp-thingsboard: OSError: timed out",
    ]


def test_the_report_compares_api_list_items_that_carry_no_kind() -> None:
    """The items of an API list carry no kind, so the report takes the kind that it listed."""

    def list_items(kind: str, namespace: str) -> list[dict[str, Any]]:
        if (kind, namespace) != ("CronJob", "ihv-cenic"):
            return []
        item = _workload("CronJob", "backup", {"backup": WEB})
        del item["kind"]
        return [item]

    index = [_entry("CronJob", "backup", {"backup": WEB})]
    result = parity.report({}, {"workloads": index}, list_items, date(2026, 12, 28))
    assert result["open"] == []
    assert result["checked"] == {"live": 1, "index": 1}


def test_the_report_clones_each_repo_and_reports_a_failed_clone(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The clone reads the newest commit, and a clone that fails is an error of the run."""
    source = tmp_path / "web.git"
    (source / "k8s").mkdir(parents=True)
    _git(source, "init", "-q")
    _git(source, "config", "uploadpack.allowFilter", "true")
    (source / "k8s/web.yaml").write_text(
        "kind: Deployment\nmetadata: {name: web, namespace: ihv-cenic}\n"
        f"spec: {{template: {{spec: {{containers: [{{name: web, image: '{WEB}'}}]}}}}}}\n"
    )
    (source / "README.md").write_text("not a manifest\n")
    _git(source, "add", ".")
    _git(source, "-c", "user.name=t", "-c", "user.email=t@example", "commit", "-qm", "init")
    live = {"items": [_workload("Deployment", "web", {"web": WEB})]}
    (tmp_path / "live.json").write_text(json.dumps(live))
    (tmp_path / "config.json").write_text("{}")
    argv = ["report", "--config", str(tmp_path / "config.json")]
    argv += ["--live", str(tmp_path / "live.json")]
    assert parity.main([*argv, "--clone", source.as_uri()]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["sources"] == {"web": _git(source, "rev-parse", "HEAD")}
    assert printed["checked"] == {"live": 1, "index": 1}
    missing = (tmp_path / "missing.git").as_uri()
    assert parity.main([*argv, "--clone", missing]) == 1
    assert json.loads(capsys.readouterr().out)["errors"][0].startswith("git: ")


def _manifest_objects() -> dict[tuple[str, str], dict[str, Any]]:
    """Return each object of the watch manifest by kind and name."""
    import yaml

    from k8s.monitoring.admin_change_watch import MANIFEST

    return {
        (document["kind"], document["metadata"]["name"]): document
        for document in yaml.safe_load_all(MANIFEST.read_text())
        if document
    }


def _pod(cron_job: dict[str, Any]) -> dict[str, Any]:
    return cron_job["spec"]["jobTemplate"]["spec"]["template"]["spec"]


def test_the_weekly_cron_job_clones_both_repos_into_its_only_writable_folder() -> None:
    """The root stays read-only, so git gets HOME and an emptyDir at /tmp.

    The report and the admin change watch run one operations image.
    """
    objects = _manifest_objects()
    pod = _pod(objects[("CronJob", "ihv-image-parity")])
    (container,) = pod["containers"]
    command = container["command"]
    assert command[3:7] == [
        "k8s.monitoring.image_parity",
        "report",
        "--config",
        "/config/parity.json",
    ]
    clones = [command[number + 1] for number, arg in enumerate(command) if arg == "--clone"]
    assert clones == [
        "https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv.git",
        "https://gitlab.nrp-nautilus.io/ihv-cenic1/mcp.git",
    ]
    assert {"name": "HOME", "value": "/tmp"} in container["env"]
    assert {"name": "tmp", "mountPath": "/tmp"} in container["volumeMounts"]
    assert container["securityContext"]["readOnlyRootFilesystem"] is True
    assert "emptyDir" in {volume["name"]: volume for volume in pod["volumes"]}["tmp"]
    watch = _pod(objects[("CronJob", "ihv-admin-change-watch")])
    assert container["image"] == watch["containers"][0]["image"]


def test_each_parity_acknowledgement_has_a_reason_and_a_review_date() -> None:
    """An acknowledgement covers one finding of the report until its ISO review date."""
    data = _manifest_objects()[("ConfigMap", "ihv-admin-change-watch")]["data"]
    acknowledged = json.loads(data["parity.json"])["acknowledged"]
    assert acknowledged
    for entry in acknowledged:
        assert entry["check"] in {"image", "unmanaged"}, entry
        assert entry["reason"], entry
        date.fromisoformat(entry["review"])
        assert {"object", "detail"} <= set(entry), entry


def test_a_marked_patch_file_is_the_repo_source_of_its_workload(tmp_path: Path) -> None:
    """A patch has no kind or name, so its ``parity-source`` comment names the workload."""
    root = tmp_path / "ihv"
    (root / "k8s").mkdir(parents=True)
    _git(root, "init", "-q")
    (root / "k8s/proxy.patch.yaml").write_text(
        "# parity-source: Deployment nrp-thingsboard/proxy\n"
        "spec: {template: {spec: {containers: [{name: nginx, image: nginx:1}]}}}\n"
    )
    (root / "k8s/plain.patch.yaml").write_text("spec: {replicas: 2}\n")
    _git(root, "add", ".")
    _git(root, "-c", "user.name=t", "-c", "user.email=t@example", "commit", "-qm", "init")
    assert parity.index_entries(root) == [
        {
            "kind": "Deployment",
            "namespace": "nrp-thingsboard",
            "name": "proxy",
            "file": "ihv:k8s/proxy.patch.yaml",
            "images": {"nginx": "nginx:1"},
        }
    ]


def test_a_workload_that_a_script_renders_counts_under_its_script() -> None:
    """The config names the script, so the report gives no ``unmanaged`` finding for it."""
    live = {
        ("CronJob", "ihv-cenic", "sort"): _workload("CronJob", "sort", {"sort": WEB}),
        ("CronJob", "ihv-cenic", "other"): _workload("CronJob", "other", {"run": WEB}),
    }
    rendered = [
        {"object": "CronJob ihv-cenic/sort", "source": "ihv:install.sh", "reason": "r"}
    ]
    findings, managed = parity.parity_findings([], live, rendered)
    assert [finding["object"] for finding in findings] == ["CronJob ihv-cenic/other"]
    assert managed == {"Rendered by ihv:install.sh": 1}


def test_each_rendered_workload_names_a_script_and_a_reason() -> None:
    """A script of this repo must exist. A script of another repo names that repo."""
    data = _manifest_objects()[("ConfigMap", "ihv-admin-change-watch")]["data"]
    rendered = json.loads(data["parity.json"])["rendered"]
    assert rendered
    for entry in rendered:
        repo, _, path = entry["source"].partition(":")
        assert repo in {"ihv", "mcp"} and path and entry["reason"], entry
        if repo == "ihv":
            assert (parity.ROOT / path).is_file(), entry
