"""Apply a new image pin only to live objects whose diff shows nothing else.

A fake runner stands in for Git and kubectl. Git serves the committed manifests, and kubectl
answers each diff with the text that the test sets for that object name.
"""

from __future__ import annotations

from collections.abc import Sequence
import subprocess

import pytest
import yaml

from k8s.images import apply_image_pin


REPOSITORY = "registry.test/ihv/ihv-failure-runtime"
OLD = f"{REPOSITORY}@sha256:{'a' * 64}"
NEW = f"{REPOSITORY}@sha256:{'b' * 64}"


def _workload(name: str, kind: str = "CronJob", namespace: str | None = "ihv-cenic") -> dict:
    metadata: dict[str, str] = {"name": name}
    if namespace is not None:
        metadata["namespace"] = namespace
    container = {"name": "install-runtime-scripts", "image": NEW}
    return {"kind": kind, "metadata": metadata, "spec": {"initContainers": [container]}}


def _diff(*extra: str) -> str:
    """Return a kubectl diff of the image and the generation counter, plus extra lines."""

    return "\n".join(
        [
            "diff -u -N /tmp/LIVE-1/batch.v1.CronJob /tmp/MERGED-1/batch.v1.CronJob",
            "--- /tmp/LIVE-1/batch.v1.CronJob",
            "+++ /tmp/MERGED-1/batch.v1.CronJob",
            "@@ -5,7 +5,7 @@",
            "-  generation: 4",
            "+  generation: 5",
            f"-        image: {OLD}",
            f"+        image: {NEW}",
            *extra,
        ]
    )


class Runner:
    """Answer Git from a commit tree and kubectl from set diffs, and record each call."""

    def __init__(self, files: dict[str, list[dict]], diffs: dict[str, tuple[int, str]]):
        self.files = {path: yaml.safe_dump_all(docs) for path, docs in files.items()}
        self.diffs = diffs
        self.calls: list[list[str]] = []
        self.applied: list[str] = []
        self.apply_code = 0

    def __call__(
        self, args: Sequence[str], stdin: str | None = None
    ) -> subprocess.CompletedProcess[str]:
        args = list(args)
        self.calls.append(args)
        if args[0] == "git":
            if "grep" in args:
                rev = args[args.index("--") - 1]
                names = [path for path, text in self.files.items() if NEW in text]
                return _done(args, 0, "".join(f"{rev}:{path}\n" for path in names))
            path = args[-1].split(":", 1)[1]
            return _done(args, 0, self.files[path])
        name = yaml.safe_load(stdin or "")["metadata"]["name"]
        if args[1] == "diff":
            code, text = self.diffs.get(name, (1, _diff()))
            return _done(
                args, code, text, "error: the server is unreachable" if code > 1 else ""
            )
        self.applied.append(name)
        return _done(args, self.apply_code, f"cronjob.batch/{name} configured")


def _done(
    args: list[str], code: int, stdout: str, stderr: str = ""
) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(args, code, stdout, stderr)


def _main(runner: Runner, *args: str) -> int:
    return apply_image_pin.main([NEW, *args], run=runner)


def test_an_image_only_diff_is_ready_and_then_applied(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Report a ready object without --apply, and apply it with --apply."""

    runner = Runner({"a.yaml": [_workload("one")]}, {})

    assert _main(runner) == 0
    assert runner.applied == []
    assert "READY a.yaml: CronJob ihv-cenic/one" in capsys.readouterr().out

    assert _main(runner, "--apply") == 0
    assert runner.applied == ["one"]
    out = capsys.readouterr().out
    assert "APPLIED a.yaml: CronJob ihv-cenic/one: cronjob.batch/one configured" in out
    assert out.rstrip().endswith("1 applied, 0 ready, 0 same, 0 held, 0 skipped")


def test_manifests_come_from_the_named_commit_and_repository() -> None:
    """Find and read the files in the commit with Git, never from the working tree."""

    runner = Runner({"a.yaml": [_workload("one")], "b.yaml": [{"kind": "ConfigMap"}]}, {})

    _main(runner, "--commit", "abc123", "--repo", "/repo/mcp")

    git = [call for call in runner.calls if call[0] == "git"]
    assert git[0][:4] == ["git", "-C", "/repo/mcp", "grep"]
    assert git[0][-4:] == ["abc123", "--", "*.yaml", "*.yml"]
    assert git[1:] == [["git", "-C", "/repo/mcp", "show", "abc123:a.yaml"]]


def test_named_paths_replace_the_search() -> None:
    """Read only the paths that the command names."""

    runner = Runner({"a.yaml": [_workload("one")], "b.yaml": [_workload("two")]}, {})

    _main(runner, "--apply", "b.yaml")

    assert runner.applied == ["two"]
    assert not any("grep" in call for call in runner.calls)


def test_another_changed_line_holds_the_object(capsys: pytest.CaptureFixture[str]) -> None:
    """Hold an object whose diff changes more than the image, and show those lines."""

    diffs = {"one": (1, _diff("-  schedule: 0 1 * * *", "+  schedule: 0 2 * * *"))}
    runner = Runner({"a.yaml": [_workload("one"), _workload("two")]}, diffs)

    assert _main(runner, "--apply") == 1

    assert runner.applied == ["two"]
    out = capsys.readouterr().out
    assert "HOLD a.yaml: CronJob ihv-cenic/one: 2 other changed lines" in out
    assert "    +  schedule: 0 2 * * *" in out


def test_an_allowed_pattern_and_the_last_writer_annotation_do_not_hold() -> None:
    """Allow lines that match --allow, and the nrp.ai/username annotation by default."""

    diffs = {
        "one": (1, _diff("-    value: '[IHV][old]'", "+    value: '[IHV][new]'")),
        "two": (
            1,
            _diff(
                "-    nrp.ai/username: system:serviceaccount:ihv-cenic:restart",
                "+    nrp.ai/username: http://cilogon.org/serverE/users/1",
            ),
        ),
    }
    runner = Runner({"a.yaml": [_workload("one"), _workload("two")]}, diffs)

    assert _main(runner, "--apply", "--allow", r"value: '\[IHV\]") == 0
    assert runner.applied == ["one", "two"]


def test_one_off_template_and_stateful_objects_are_not_applied(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Skip Jobs and templates, and hold a StatefulSet without a diff, for review."""

    docs = [
        _workload("once", kind="Job"),
        _workload("__CRONJOB_NAME__"),
        _workload("no-namespace", namespace=None),
        _workload("db", kind="StatefulSet"),
        {"kind": "ConfigMap", "metadata": {"name": "other"}},
    ]
    runner = Runner({"a.yaml": docs}, {})

    assert _main(runner, "--apply") == 1

    assert runner.applied == []
    assert not any(call[:2] == ["kubectl", "diff"] for call in runner.calls)
    out = capsys.readouterr().out
    assert "SKIP one-off a.yaml: Job ihv-cenic/once" in out
    assert "SKIP template a.yaml: CronJob ihv-cenic/__CRONJOB_NAME__" in out
    assert "SKIP template a.yaml: CronJob None/no-namespace" in out
    assert "HOLD stateful a.yaml: StatefulSet ihv-cenic/db" in out
    assert "other" not in out
    assert out.rstrip().endswith("0 applied, 0 ready, 0 same, 1 held, 3 skipped")


def test_an_unchanged_object_is_same_and_a_diff_error_holds(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Leave an object with no diff alone, and hold one whose diff failed."""

    diffs = {"one": (0, ""), "two": (2, "")}
    runner = Runner({"a.yaml": [_workload("one"), _workload("two")]}, diffs)

    assert _main(runner, "--apply") == 1

    assert runner.applied == []
    out = capsys.readouterr().out
    assert "SAME a.yaml: CronJob ihv-cenic/one" in out
    assert (
        "HOLD diff error a.yaml: CronJob ihv-cenic/two: error: the server is unreachable"
        in out
    )


def test_a_failed_apply_fails_the_run(capsys: pytest.CaptureFixture[str]) -> None:
    """Report an apply that kubectl refused, and exit 1."""

    runner = Runner({"a.yaml": [_workload("one")]}, {})
    runner.apply_code = 1

    assert _main(runner, "--apply") == 1
    assert "APPLY FAILED a.yaml: CronJob ihv-cenic/one" in capsys.readouterr().out


def test_a_reference_without_a_digest_is_refused() -> None:
    """Accept only a full digest reference, as image_pins update does."""

    with pytest.raises(SystemExit) as exit_info:
        apply_image_pin.main([f"{REPOSITORY}:latest"], run=Runner({}, {}))
    assert exit_info.value.code == 2


def test_a_failed_git_show_names_the_reason() -> None:
    """A path that the commit cannot give stops the run with the error of git."""

    runner = Runner({"a.yaml": [_workload("one")]}, {})

    def fail_show(
        args: Sequence[str], stdin: str | None = None
    ) -> subprocess.CompletedProcess:
        """Fail each git show, and answer the other calls as the runner does."""

        if args[0] == "git" and "show" in args:
            return _done(
                list(args), 128, "", "fatal: path 'a.yaml' does not exist in 'abc123'"
            )
        return runner(args, stdin)

    with pytest.raises(SystemExit, match="does not exist in 'abc123'"):
        apply_image_pin.main([NEW, "--commit", "abc123", "a.yaml"], run=fail_show)
