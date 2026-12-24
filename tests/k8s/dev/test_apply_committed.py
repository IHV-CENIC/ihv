"""Read a file and apply a manifest from a commit, never from the working tree."""

from __future__ import annotations

import ast
from collections.abc import Sequence
from pathlib import Path
import subprocess
import sys

import pytest

from k8s.dev import apply_committed
from k8s.dev.apply_committed import NotCommitted, read_committed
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
