"""Read a file and apply a manifest from a commit, never from the working tree."""

from __future__ import annotations

import ast
from collections.abc import Sequence
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from k8s.dev import apply_committed
from k8s.dev.apply_committed import NotCommitted, read_committed
from k8s.images.apply_image_pin import committed_documents
from tests.support.git_repository_support import isolated_git_repository

MODULE = Path(apply_committed.__file__)
FIRST = "kind: ConfigMap\nmetadata:\n  name: first\n"
SECOND = "kind: ConfigMap\nmetadata:\n  name: second\n"
OTHER = "kind: ConfigMap\nmetadata:\n  name: other\n"


def git(root: Path, *args: str) -> str:
    """Run Git in the test repository and return its standard output."""

    return subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, text=True, check=True
    ).stdout


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Return a repository with two commits of ``k8s/app.yaml``, and ``k8s/other.yaml``."""

    root = isolated_git_repository(monkeypatch)(
        tmp_path / "repo", {"k8s/app.yaml": FIRST, "k8s/other.yaml": OTHER}
    )
    git(root, "config", "user.name", "Test")
    git(root, "config", "user.email", "test@example.invalid")
    git(root, "commit", "-q", "-m", "first")
    git(root, "tag", "-a", "first", "-m", "first")
    (root / "k8s/app.yaml").write_text(SECOND)
    git(root, "commit", "-q", "-am", "second")
    return root


class Kubectl:
    """Answer kubectl with a status for each call, and run Git for real."""

    def __init__(self, statuses: Sequence[int] = ()) -> None:
        """Keep the exit status of each kubectl call in order. A missing one is 0."""

        self.statuses = list(statuses)
        self.calls: list[tuple[list[str], str | None]] = []

    def __call__(
        self, args: Sequence[str], stdin: str | None = None
    ) -> subprocess.CompletedProcess[str]:
        """Record a kubectl call, or run any other command."""

        if args[0] != "kubectl":
            return apply_committed.run_command(args, stdin)
        self.calls.append((list(args), stdin))
        status = self.statuses.pop(0) if self.statuses else 0
        return subprocess.CompletedProcess(list(args), status, "applied\n", "")


def test_show_prints_the_commit_and_warns_about_a_working_edit(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A working edit stays out of the output, and standard error names it."""

    (repo / "k8s/app.yaml").write_text("kind: Secret\n")

    assert apply_committed.main(["show", str(repo / "k8s/app.yaml")]) == 0

    out, err = capsys.readouterr()
    assert out == SECOND
    commit = git(repo, "rev-parse", "HEAD").strip()
    assert err == (
        f"Warning: the working file k8s/app.yaml differs from {commit[:12]}. "
        "We use the committed file.\n"
    )


def test_show_of_a_clean_file_has_no_warning(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A working file that matches the commit gives the file and nothing on standard error."""

    assert apply_committed.main(["show", str(repo / "k8s/app.yaml")]) == 0

    assert capsys.readouterr() == (SECOND, "")


def test_show_reads_the_revision_that_ref_names(repo: Path) -> None:
    """``--ref`` reads an older commit, and the newer working file counts as a difference."""

    found = read_committed(repo / "k8s/app.yaml", "first")

    assert (found.text, found.differs, found.path) == (FIRST, True, "k8s/app.yaml")
    assert found.commit == git(repo, "rev-parse", "first^{commit}").strip()
    assert found.repo == Path(git(repo, "rev-parse", "--show-toplevel").strip())


def test_a_deleted_working_file_still_reads_and_warns(repo: Path) -> None:
    """The commit gives the file even when its working file and folder are gone."""

    (repo / "k8s/app.yaml").unlink()
    (repo / "k8s/other.yaml").unlink()
    (repo / "k8s").rmdir()

    found = read_committed(repo / "k8s/app.yaml")

    assert (found.text, found.differs, found.path) == (SECOND, True, "k8s/app.yaml")


def test_a_relative_path_is_relative_to_the_current_folder(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """From a subfolder, ``app.yaml`` names ``k8s/app.yaml``."""

    monkeypatch.chdir(repo / "k8s")

    assert read_committed("app.yaml").path == "k8s/app.yaml"


def test_a_relative_path_with_repo_is_relative_to_the_repo(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A caller that names the repository reads a path from its top, from any folder."""

    monkeypatch.chdir(tmp_path)

    found = read_committed("k8s/app.yaml", repo=repo)

    assert (found.path, found.text) == ("k8s/app.yaml", SECOND)


def test_a_path_through_a_linked_folder_reads_the_same_file(
    repo: Path, tmp_path: Path
) -> None:
    """A link to the repository, as /tmp is on macOS, gives no ``..`` in the relative path."""

    link = tmp_path / "link"
    link.symlink_to(repo)

    assert read_committed(link / "k8s/app.yaml").path == "k8s/app.yaml"


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["show", "--ref", "nothing", "{repo}/k8s/app.yaml"], "nothing is not a commit in "),
        (["show", "{repo}/k8s/new.yaml"], "k8s/new.yaml is not in "),
        (["show", "{outside}/app.yaml"], "No repository holds "),
        (["apply", "{repo}/k8s/app.yaml", "{repo}/k8s/new.yaml"], "k8s/new.yaml is not in "),
    ],
)
def test_a_file_that_cannot_be_read_exits_2_and_applies_nothing(
    repo: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    args: list[str],
    message: str,
) -> None:
    """A bad revision, an uncommitted file, or no repository gives 2, and nothing goes live."""

    (repo / "k8s/new.yaml").write_text(FIRST)
    outside = tmp_path / "outside"
    outside.mkdir()
    kubectl = Kubectl()
    paths = [arg.format(repo=repo, outside=outside) for arg in args]

    assert apply_committed.main(paths, run=kubectl) == 2

    out, err = capsys.readouterr()
    assert (out, kubectl.calls) == ("", [])
    assert message in err


@pytest.mark.parametrize("path", ["{outside}/app.yaml", "{repo}", "../outside/app.yaml"])
def test_a_path_outside_the_named_repo_is_refused(
    repo: Path, tmp_path: Path, path: str
) -> None:
    """With ``repo``, a path elsewhere, its top folder, or a ``..`` path is refused."""

    outside = tmp_path / "outside"
    outside.mkdir()

    with pytest.raises(NotCommitted, match="is outside the repository"):
        read_committed(path.format(repo=repo, outside=outside), repo=repo)


def test_apply_pipes_each_committed_file_in_order(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Each file goes to ``kubectl apply -f -`` in the namespace, as the commit holds it."""

    (repo / "k8s/other.yaml").write_text("kind: Secret\n")
    kubectl = Kubectl()

    status = apply_committed.main(
        ["apply", "-n", "demo", str(repo / "k8s/app.yaml"), str(repo / "k8s/other.yaml")],
        run=kubectl,
    )

    assert status == 0
    command = ["kubectl", "-n", "demo", "apply", "-f", "-"]
    assert kubectl.calls == [(command, SECOND), (command, OTHER)]
    out, err = capsys.readouterr()
    assert out == "applied\napplied\n"
    assert err.startswith("Warning: the working file k8s/other.yaml differs from ")


def test_apply_without_a_namespace_leaves_it_to_the_manifest(repo: Path) -> None:
    """No ``-n`` gives no namespace option, and ``--ref`` picks the commit."""

    kubectl = Kubectl()

    assert (
        apply_committed.main(
            ["apply", "--ref", "first", str(repo / "k8s/app.yaml")], run=kubectl
        )
        == 0
    )

    assert kubectl.calls == [(["kubectl", "apply", "-f", "-"], FIRST)]


def test_apply_stops_at_the_first_failure(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A failed apply gives 1, and the later files are not applied."""

    kubectl = Kubectl([1])

    status = apply_committed.main(
        ["apply", str(repo / "k8s/app.yaml"), str(repo / "k8s/other.yaml")], run=kubectl
    )

    assert status == 1
    assert [stdin for _, stdin in kubectl.calls] == [SECOND]
    assert "kubectl apply of k8s/app.yaml failed. Later files were not applied." in (
        capsys.readouterr().err
    )


def test_a_script_runs_the_file_by_its_path_from_any_folder(
    repo: Path, tmp_path: Path
) -> None:
    """The module needs only the standard library, so ``python3 FILE`` works in isolation."""

    shown = subprocess.run(
        [sys.executable, "-I", str(MODULE), "show", str(repo / "k8s/app.yaml")],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )

    assert (shown.returncode, shown.stdout, shown.stderr) == (0, SECOND, "")


def test_the_module_has_no_type_union_that_runs_on_import() -> None:
    """Python 3.9 runs the file from scripts, so ``X | None`` stays inside annotations.

    With ``from __future__ import annotations``, an annotation is a string, but a type alias or
    a default value runs on import.
    """

    tree = ast.parse(MODULE.read_text())
    annotations = {
        id(child)
        for node in ast.walk(tree)
        for field in ("annotation", "returns")
        if isinstance(getattr(node, field, None), ast.AST)
        for child in ast.walk(getattr(node, field))
    }
    unions = [
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.BinOp)
        and isinstance(node.op, ast.BitOr)
        and id(node) not in annotations
    ]

    assert unions == []


KUSTOMIZATION = """apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
resources: [cronjob.yaml]
configMapGenerator:
  - name: job-scripts
    files: [scripts/run.sh]
"""
CRONJOB = """apiVersion: batch/v1
kind: CronJob
metadata:
  name: job
spec:
  schedule: "0 2 * * *"
  jobTemplate:
    spec:
      template:
        spec:
          restartPolicy: Never
          containers:
            - name: run
              image: busybox
              command: ["sh", "/job-scripts/run.sh"]
              volumeMounts: [{name: job-scripts, mountPath: /job-scripts}]
          volumes:
            - name: job-scripts
              configMap: {name: job-scripts}
"""


class Kustomize(Kubectl):
    """Run ``kubectl kustomize`` for real, and record each other kubectl call."""

    def __call__(
        self, args: Sequence[str], stdin: str | None = None
    ) -> subprocess.CompletedProcess[str]:
        """Render for real, or record the call."""

        if list(args[:2]) == ["kubectl", "kustomize"]:
            return apply_committed.run_command(args, stdin)
        return super().__call__(args, stdin)


@pytest.fixture
def folder(repo: Path) -> Path:
    """Commit the kustomize folder ``k8s/job`` with one generated script, and return it."""

    assert shutil.which("kubectl"), "kubectl must be installed to render kustomize folders"
    files = {
        "kustomization.yaml": KUSTOMIZATION,
        "cronjob.yaml": CRONJOB,
        "scripts/run.sh": "#!/bin/sh\necho committed\n",
    }
    for name, text in files.items():
        (repo / "k8s/job" / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / "k8s/job" / name).write_text(text)
    git(repo, "add", "k8s/job")
    git(repo, "commit", "-q", "-m", "job")
    return repo / "k8s/job"


def _configmap_names(rendered: str) -> set[str]:
    """Return each hashed ConfigMap name that a render gives or that a volume names."""

    return {
        line.split(":", 1)[1].strip()
        for line in rendered.splitlines()
        if line.strip().startswith("name: job-scripts-")
    }


def test_a_folder_renders_the_committed_script_under_a_hashed_name(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The render holds the committed script, and the CronJob names its hashed ConfigMap."""

    (folder / "scripts/run.sh").write_text("#!/bin/sh\necho working\n")

    assert apply_committed.main(["show", str(folder)], run=Kustomize()) == 0

    out, err = capsys.readouterr()
    assert "echo committed" in out
    assert "echo working" not in out
    (name,) = _configmap_names(out)
    assert name.startswith("job-scripts-")
    assert err.startswith("Warning: the working file k8s/job differs from ")


def test_a_script_change_changes_the_hash(folder: Path) -> None:
    """A new commit of the script gives the ConfigMap, and so the CronJob, a new name."""

    before = read_committed(folder, run=Kustomize())
    (folder / "scripts/run.sh").write_text("#!/bin/sh\necho changed\n")
    git(folder, "commit", "-q", "-am", "change")
    after = read_committed(folder, run=Kustomize())

    assert not before.differs
    assert _configmap_names(before.text).isdisjoint(_configmap_names(after.text))


def test_apply_of_a_folder_applies_its_render(folder: Path) -> None:
    """``apply`` sends the render, with the ConfigMap, to ``kubectl apply -f -``."""

    kubectl = Kustomize()

    assert apply_committed.main(["apply", "-n", "demo", str(folder)], run=kubectl) == 0

    ((command, text),) = kubectl.calls
    assert command == ["kubectl", "-n", "demo", "apply", "-f", "-"]
    assert "kind: ConfigMap" in text
    assert "echo committed" in text


def test_a_new_working_file_in_the_folder_warns(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A working file that the commit lacks does not go live, so the command warns."""

    (folder / "scripts/new.sh").write_text("#!/bin/sh\n")

    assert apply_committed.main(["show", str(folder)], run=Kustomize()) == 0

    assert "differs from" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("path", "message"),
    [
        ("k8s/job/cronjob.yaml", "is part of the kustomize folder k8s/job"),
        ("k8s", "is a folder without kustomization.yaml"),
    ],
)
def test_a_file_of_a_folder_or_a_plain_folder_is_refused(
    folder: Path, path: str, message: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """Alone, a file of a kustomize folder names a ConfigMap without its hash."""

    kubectl = Kustomize()
    repo = folder.parent.parent

    assert apply_committed.main(["apply", str(repo / path)], run=kubectl) == 2

    assert kubectl.calls == []
    assert message in capsys.readouterr().err


def test_a_folder_that_reaches_outside_itself_fails_to_render(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Only the folder is rendered, so a resource outside it fails, and nothing is applied."""

    (folder / "kustomization.yaml").write_text(
        KUSTOMIZATION.replace("[cronjob.yaml]", "[cronjob.yaml, ../app.yaml]")
    )
    git(folder, "commit", "-q", "-am", "outside")
    kubectl = Kustomize()

    assert apply_committed.main(["apply", str(folder)], run=kubectl) == 2

    assert kubectl.calls == []
    assert "kubectl kustomize of k8s/job failed" in capsys.readouterr().err


def test_a_tool_that_picks_one_object_reads_the_render_of_its_folder(folder: Path) -> None:
    """``read_workloads`` renders the folder of a file in it, and reads any other file."""

    rendered = apply_committed.read_workloads(folder / "cronjob.yaml", run=Kustomize())
    plain = apply_committed.read_workloads(folder.parent / "app.yaml", run=Kustomize())

    assert rendered.path == "k8s/job"
    assert len(_configmap_names(rendered.text)) == 1
    assert plain.text == SECOND


def test_image_pin_documents_name_the_hashed_configmap(folder: Path) -> None:
    """The rollout tools diff the workload as the folder apply makes it."""

    commit = git(folder, "rev-parse", "HEAD").strip()
    repo = str(folder.parent.parent)

    documents = committed_documents(Kustomize(), repo, commit, "k8s/job/cronjob.yaml")

    kinds = sorted(document["kind"] for document in documents)
    assert kinds == ["ConfigMap", "CronJob"]
    (cronjob,) = (document for document in documents if document["kind"] == "CronJob")
    (volume,) = cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]["volumes"]
    assert volume["configMap"]["name"].startswith("job-scripts-")
