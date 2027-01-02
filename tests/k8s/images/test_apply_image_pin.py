"""Apply a new image pin only to live objects whose diff shows nothing else.

A fake runner stands in for Git and kubectl. Git serves the committed manifests, and kubectl
answers each diff with the text that the test sets for that object name.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
import json
from pathlib import Path
import subprocess

import pytest
import yaml

from common.io import cluster_access, kubectl
from k8s.images import apply_image_pin


REPOSITORY = "registry.test/ihv/ihv-failure-runtime"
OLD = f"{REPOSITORY}@sha256:{'a' * 64}"
NEW = f"{REPOSITORY}@sha256:{'b' * 64}"


@pytest.fixture(autouse=True)
def isolated_context(monkeypatch: pytest.MonkeyPatch) -> None:
    """Avoid leaking the fake rollout's pinned client to other tests."""

    monkeypatch.setattr(kubectl, "_pinned", False)


def _workload(name: str, kind: str = "CronJob", namespace: str | None = "ihv-cenic") -> dict:
    metadata: dict[str, str] = {"name": name}
    if namespace is not None:
        metadata["namespace"] = namespace
    quantities = {"cpu": "500m", "memory": "200Mi"}
    container = {
        "name": "install-runtime-scripts",
        "image": NEW,
        "resources": {"requests": quantities.copy(), "limits": quantities},
    }
    spec: dict = {"template": {"spec": {"containers": [container]}}}
    if kind == "CronJob":
        spec = {"schedule": "0 * * * *", "jobTemplate": {"spec": spec}}
    return {"kind": kind, "metadata": metadata, "spec": spec}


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
        # The live object of each name, and the last body that diff or apply sent.
        self.live: dict[str, dict] = {}
        self.bodies: dict[str, str] = {}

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
            if "cat-file" in args:
                return _done(args, 0 if path in self.files else 1, "")
            return _done(args, 0, self.files[path])
        if args[1] == "get":
            live = self.live.get(args[3])
            return _done(args, 0, json.dumps(live) if live else "")
        name = yaml.safe_load(stdin or "")["metadata"]["name"]
        self.bodies[name] = stdin or ""
        if "--dry-run=server" in args:
            return _done(args, 0, "preview")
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


def _with_lists(doc: dict, not_in: list[str], avoid: str) -> dict:
    """Give the Pod template of a workload a hostname list and an avoid list."""

    spec = doc["spec"]
    template = (spec["jobTemplate"]["spec"] if "jobTemplate" in spec else spec)["template"]
    expression = {"key": "kubernetes.io/hostname", "operator": "NotIn", "values": not_in}
    template["spec"]["affinity"] = {
        "nodeAffinity": {
            "requiredDuringSchedulingIgnoredDuringExecution": {
                "nodeSelectorTerms": [{"matchExpressions": [expression]}]
            }
        }
    }
    template["spec"]["containers"][0]["env"] = [{"name": "STEP_AVOID_NODES", "value": avoid}]
    return doc


def _lists(body: str) -> tuple[list[str], str]:
    """Return the hostname list and the avoid list of a sent CronJob body."""

    spec = yaml.safe_load(body)["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    terms = spec["affinity"]["nodeAffinity"]["requiredDuringSchedulingIgnoredDuringExecution"]
    values = terms["nodeSelectorTerms"][0]["matchExpressions"][0]["values"]
    return values, spec["containers"][0]["env"][0]["value"]


def test_a_hostname_list_with_the_hosts_of_its_manifest_keeps_its_live_order() -> None:
    """Send the live order of each list that holds the same hosts, as the WAL-G pin needed.

    A list order changes no scheduling. The live list sync and the manifest sync add new hosts
    in other orders, so on December 29 the WAL-G pin held 24 objects on the place of one host.
    """

    manifest = ["x.example", "a.example", "c.example", "b.example"]
    live = ["x.example", "a.example", "b.example", "c.example"]
    doc = _with_lists(_workload("one"), manifest, ",".join(manifest))
    runner = Runner({"a.yaml": [doc]}, {})
    runner.live["one"] = _with_lists(
        _workload("one"), live, "b.example,c.example,x.example,a.example"
    )

    assert _main(runner, "--apply") == 0
    assert runner.applied == ["one"]
    assert _lists(runner.bodies["one"]) == (live, "b.example,c.example,x.example,a.example")


def test_a_hostname_list_with_other_hosts_keeps_the_list_of_its_manifest() -> None:
    """Send the manifest list when the live list lacks a host, so the diff shows the change."""

    doc = _with_lists(_workload("one"), ["a.example", "b.example"], "a.example,b.example")
    runner = Runner({"a.yaml": [doc]}, {})
    runner.live["one"] = _with_lists(_workload("one"), ["b.example"], "b.example")

    assert _main(runner) == 0
    assert _lists(runner.bodies["one"]) == (["a.example", "b.example"], "a.example,b.example")


def test_a_new_object_is_sent_as_its_manifest() -> None:
    """Send the manifest unchanged when no live object exists yet."""

    doc = _with_lists(_workload("one"), ["b.example", "a.example"], "b.example,a.example")
    runner = Runner({"a.yaml": [doc]}, {})

    assert _main(runner) == 0
    assert _lists(runner.bodies["one"]) == (["b.example", "a.example"], "b.example,a.example")


def test_manifests_come_from_the_named_commit_and_repository() -> None:
    """Find and read the files in the commit with Git, never from the working tree."""

    runner = Runner({"a.yaml": [_workload("one")], "b.yaml": [{"kind": "ConfigMap"}]}, {})

    _main(runner, "--commit", "abc123", "--repo", "/repo/mcp")

    git = [call for call in runner.calls if call[0] == "git"]
    assert git[0][:4] == ["git", "-C", "/repo/mcp", "grep"]
    assert git[0][-4:] == ["abc123", "--", "*.yaml", "*.yml"]
    assert git[1:] == [
        ["git", "-C", "/repo/mcp", "cat-file", "-e", "abc123:kustomization.yaml"],
        ["git", "-C", "/repo/mcp", "show", "abc123:a.yaml"],
    ]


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


def test_the_old_tag_of_the_same_repository_is_an_image_line() -> None:
    """Pass the old tag of a third-party image, but hold a repository with a longer name."""

    new = f"rclone/rclone:1.76.1@sha256:{'b' * 64}"
    other = f"-        image: rclone/rclone-extra:1.75.0@sha256:{'a' * 64}"
    diff = "\n".join(
        [
            f"-        image: rclone/rclone:1.75.0@sha256:{'a' * 64}",
            f"+        image: {new}",
            other,
        ]
    )

    assert apply_image_pin.other_lines(diff, reference=new, allowed=[]) == [other]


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


def test_only_applies_the_stage_and_skips_the_rest_as_later(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Apply the --only objects, skip each other rolling or stateful object without a diff."""

    docs = [
        _workload("one"),
        _workload("two"),
        _workload("web", kind="Deployment"),
        _workload("db", kind="StatefulSet"),
        _workload("once", kind="Job"),
    ]
    runner = Runner({"a.yaml": docs}, {})

    assert _main(runner, "--apply", "--only", "ihv-cenic/two") == 0

    assert runner.applied == ["two"]
    assert [c for c in runner.calls if c[:2] == ["kubectl", "diff"]] == [
        ["kubectl", "diff", "-f", "-"]
    ]
    out = capsys.readouterr().out
    assert "SKIP later a.yaml: CronJob ihv-cenic/one" in out
    assert "SKIP later a.yaml: Deployment ihv-cenic/web" in out
    assert "SKIP later a.yaml: StatefulSet ihv-cenic/db" in out
    assert "SKIP one-off a.yaml: Job ihv-cenic/once" in out
    assert out.rstrip().endswith("1 applied, 0 ready, 0 same, 0 held, 4 skipped")


def test_only_still_holds_a_staged_stateful_object(capsys: pytest.CaptureFixture[str]) -> None:
    """A StatefulSet in the stage needs our approval, as without --only."""

    runner = Runner({"a.yaml": [_workload("db", kind="StatefulSet")]}, {})

    assert _main(runner, "--apply", "--only", "ihv-cenic/db") == 1
    assert "HOLD stateful a.yaml: StatefulSet ihv-cenic/db" in capsys.readouterr().out


def test_an_only_object_that_the_pin_does_not_name_is_missing(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A wrong --only entry holds the run, so a typo does not pass as an empty stage."""

    runner = Runner({"a.yaml": [_workload("one")]}, {})

    assert _main(runner, "--apply", "--only", "ihv-cenic/one", "--only", "other/one") == 1

    assert runner.applied == ["one"]
    out = capsys.readouterr().out
    assert "MISSING other/one: the pin names no such object" in out
    assert out.rstrip().endswith("1 applied, 0 ready, 0 same, 1 held, 0 skipped")


@pytest.mark.parametrize("text", ["one", "/one", "ihv-cenic/", "a/b/c", "ihv-cenic/Bad"])
def test_an_only_option_without_one_namespace_and_name_is_refused(text: str) -> None:
    """Accept --only as NAMESPACE/NAME, each a DNS label, as a Kubernetes name is."""

    with pytest.raises(SystemExit) as exit_info:
        _main(Runner({}, {}), "--only", text)
    assert exit_info.value.code == 2


@pytest.mark.parametrize("text", ["", "x*", "^$", "("])
def test_an_allow_pattern_that_matches_each_line_or_does_not_compile_is_refused(
    text: str,
) -> None:
    """Refuse an --allow pattern that matches an empty line, as it would allow each line."""

    with pytest.raises(SystemExit) as exit_info:
        _main(Runner({}, {}), "--allow", text)
    assert exit_info.value.code == 2


def test_applied_lists_each_applied_object_with_the_time_before_its_apply(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Write applied objects only: not a held, same, or failed one."""

    docs = [_workload("one"), _workload("web", kind="Deployment"), _workload("same")]
    runner = Runner({"a.yaml": docs[:2], "b.yaml": docs[2:]}, {"same": (0, "")})
    applied = tmp_path / "stage-1.json"
    context = {
        "current-context": "approved",
        "contexts": [{"context": {"cluster": "cluster", "user": "caller"}}],
        "clusters": [{"cluster": {"server": "https://cluster.invalid"}}],
    }

    def query(args: list[str], body: str | None = None) -> dict:
        return context if "config" in args else {"status": {"allowed": True}}

    def send(args: Sequence[str], body: str | None) -> subprocess.CompletedProcess[str]:
        if args[0] == "kubectl":
            assert args[1:3] == ["--context", "approved"]
            args = ["kubectl", *args[3:]]
        return runner(args, body)

    monkeypatch.setattr(cluster_access, "access_query", query)
    monkeypatch.setattr(apply_image_pin, "run_command", send)
    before = datetime.now(UTC).replace(microsecond=0)

    cluster_access.operator_access.cache_clear()
    try:
        assert apply_image_pin.main([NEW, "--apply", "--applied", str(applied)]) == 0
        context_id = cluster_access.operator_access().context_id
    finally:
        cluster_access.operator_access.cache_clear()

    after = datetime.now(UTC)
    assert runner.applied == ["one", "web"]
    commands = [
        "preview" if "--dry-run=server" in args else args[1]
        for args in runner.calls
        if args[0] == "kubectl"
    ]
    assert commands == ["get", "preview", "diff", "preview", "apply"] * 2 + [
        "get",
        "preview",
        "diff",
    ]
    rows = json.loads(applied.read_text())
    assert [(r["kind"], r["namespace"], r["name"], r["path"]) for r in rows] == [
        ("CronJob", "ihv-cenic", "one", "a.yaml"),
        ("Deployment", "ihv-cenic", "web", "a.yaml"),
    ]
    for row in rows:
        assert before <= datetime.fromisoformat(row["applied_at"]) <= after
        assert row["image"] == NEW
        assert row["context_id"] == context_id


def test_applied_takes_the_time_before_the_apply(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A run that the apply starts must not be older than the recorded apply time."""

    class Ticks:
        """A clock that moves one second at each read."""

        reads = 0

        @classmethod
        def now(cls, tz: object = None) -> datetime:
            """Return the next second."""

            cls.reads += 1
            return datetime(2026, 12, 23, 10, 0, cls.reads, tzinfo=UTC)

    monkeypatch.setattr(apply_image_pin, "datetime", Ticks)
    runner = Runner({"a.yaml": [_workload("one")]}, {})
    seen: list[datetime] = []

    def record(args: Sequence[str], stdin: str | None = None) -> subprocess.CompletedProcess:
        """Note the time of the kubectl apply, then answer as the runner does."""

        if list(args[:2]) == ["kubectl", "apply"]:
            seen.append(Ticks.now())
        return runner(args, stdin)

    applied = tmp_path / "stage.json"
    assert apply_image_pin.main([NEW, "--apply", "--applied", str(applied)], run=record) == 0

    (row,) = json.loads(applied.read_text())
    assert datetime.fromisoformat(row["applied_at"]) < seen[0]


def test_applied_is_empty_after_a_failed_apply(tmp_path: Path) -> None:
    """A refused apply is not in the file, so the watch does not wait for its run."""

    runner = Runner({"a.yaml": [_workload("one")]}, {})
    runner.apply_code = 1
    applied = tmp_path / "stage.json"

    assert _main(runner, "--apply", "--applied", str(applied)) == 1
    assert json.loads(applied.read_text()) == []


def test_applied_needs_apply_and_a_new_file(tmp_path: Path) -> None:
    """Refuse --applied without --apply, and refuse a file that holds an earlier stage."""

    with pytest.raises(SystemExit) as exit_info:
        _main(Runner({}, {}), "--applied", str(tmp_path / "new.json"))
    assert exit_info.value.code == 2

    old = tmp_path / "old.json"
    old.write_text("[]\n")
    with pytest.raises(SystemExit) as exit_info:
        _main(Runner({}, {}), "--apply", "--applied", str(old))
    assert exit_info.value.code == 2
    assert old.read_text() == "[]\n"


def test_an_early_stop_keeps_the_record_of_each_earlier_apply(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A failed git show after an apply still writes the file, and prints the apply."""

    runner = Runner({"a.yaml": [_workload("one")], "b.yaml": [_workload("two")]}, {})

    def fail_second_show(
        args: Sequence[str], stdin: str | None = None
    ) -> subprocess.CompletedProcess:
        """Fail the git show of b.yaml, and answer the other calls as the runner does."""

        if args[0] == "git" and "show" in args and args[-1].endswith(":b.yaml"):
            return _done(list(args), 128, "", "fatal: bad object")
        return runner(args, stdin)

    applied = tmp_path / "stage.json"
    with pytest.raises(SystemExit):
        apply_image_pin.main(
            [NEW, "--apply", "--applied", str(applied), "a.yaml", "b.yaml"],
            run=fail_second_show,
        )

    assert [row["name"] for row in json.loads(applied.read_text())] == ["one"]
    out = capsys.readouterr().out
    assert "APPLIED a.yaml: CronJob ihv-cenic/one" in out
    assert "Stopped early: 1 applied, 0 ready, 0 same, 0 held, 0 skipped" in out


def test_applied_needs_an_existing_folder(tmp_path: Path) -> None:
    """Refuse a file in a missing folder before any apply, so no apply time is lost later."""

    runner = Runner({"a.yaml": [_workload("one")]}, {})

    with pytest.raises(SystemExit) as exit_info:
        _main(runner, "--apply", "--applied", str(tmp_path / "missing" / "stage.json"))

    assert exit_info.value.code == 2
    assert runner.applied == []


@pytest.mark.parametrize("verb", ["apply", "diff"])
@pytest.mark.parametrize("decision", ["allowed", "denied"])
def test_rollout_checks_the_exact_object_before_kubectl(verb, decision, monkeypatch):
    """Check reads and patches on the named object before a rollout diff."""

    calls = []
    checks = []

    class Client:
        prefix = ["--context", "initial"]

        def check(self, req):
            checks.append(req)
            return "allowed" if req.verb == "get" else decision

    def capture(args, body):
        calls.append((args, body))
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(apply_image_pin, "operator_access", Client)
    monkeypatch.setattr(apply_image_pin, "run_command", capture)
    doc = yaml.safe_dump(_workload("demo", "Deployment", "ns"))
    arg = ["kubectl", verb, "-f", "-"]
    result = apply_image_pin.run_pinned(arg, doc)
    assert checks == [
        apply_image_pin.AccessRequest(verb, "deployments", "ns", "apps", "demo")
        for verb in ("get", "patch")
    ]
    if decision == "denied":
        assert result.returncode == 2 and not calls
    else:
        assert result.returncode == 0
        prefix = ["kubectl", "--context", "initial"]
        assert calls == [
            ([*prefix, "apply", "--dry-run=server", "--warnings-as-errors", "-f", "-"], doc),
            ([*prefix, *arg[1:]], doc),
        ]


def test_a_read_of_the_live_object_sends_no_object(monkeypatch) -> None:
    """Run the read with the access prefix, without a preflight or a server dry run."""

    calls = []

    class Client:
        prefix = ["--context", "initial"]

    def capture(args, body):
        calls.append((args, body))
        return subprocess.CompletedProcess(args, 0, "{}", "")

    monkeypatch.setattr(apply_image_pin, "operator_access", Client)
    monkeypatch.setattr(apply_image_pin, "run_command", capture)
    read = ["kubectl", "get", "cronjob", "one", "-n", "ns", "--ignore-not-found", "-o", "json"]

    assert apply_image_pin.run_pinned(read, None).stdout == "{}"
    assert calls == [(["kubectl", "--context", "initial", *read[1:]], None)]


def test_a_kustomize_render_runs_offline_without_a_preflight(monkeypatch) -> None:
    """Render a committed folder locally, as the diff of a kustomize file needs."""

    calls = []

    def capture(args, body):
        calls.append((args, body))
        return subprocess.CompletedProcess(args, 0, "kind: Job\n", "")

    def no_access():
        raise AssertionError("a local render needs no cluster access")

    monkeypatch.setattr(apply_image_pin, "operator_access", no_access)
    monkeypatch.setattr(apply_image_pin, "run_command", capture)
    render = ["kubectl", "kustomize", "/scratch/notebooks/k8s/folder"]

    assert apply_image_pin.run_pinned(render, None).stdout == "kind: Job\n"
    assert calls == [(render, None)]


@pytest.mark.parametrize(
    ("verb", "code", "failure"), [("diff", 1, False), ("diff", 2, True), ("apply", 1, True)]
)
def test_rollout_learns_only_from_failed_commands(verb, code, failure, monkeypatch):
    """The transport must learn a real denial even after an allowed self review."""

    learned = []

    class Client:
        prefix = ["--context", "initial"]

        def check(self, req):
            return "allowed"

        def learn(self, requests, stderr):
            learned.append((list(requests), stderr))

    monkeypatch.setattr(apply_image_pin, "operator_access", Client)
    monkeypatch.setattr(
        apply_image_pin,
        "run_command",
        lambda args, body: _done(
            args, 0 if "--dry-run=server" in args else code, "", "denial"
        ),
    )
    doc = yaml.safe_dump(_workload("alpha", "CronJob", "ns"))
    result = apply_image_pin.run_pinned(["kubectl", verb, "-f", "-"], doc)
    assert result.returncode == (2 if failure else code)
    expected = [
        apply_image_pin.AccessRequest(action, "cronjobs", "ns", "batch", "alpha")
        for action in ("get", "patch")
    ]
    assert learned == ([(expected, "denial")] if failure else [])


def test_preflight_precedes_access_and_cannot_be_bypassed(monkeypatch):
    """Hold invalid payloads without touching the cluster or printing input values."""

    def unexpected():
        pytest.fail("access checked before policy")

    monkeypatch.setattr(apply_image_pin, "operator_access", unexpected)
    doc = yaml.safe_dump(_workload("alpha", "Deployment", "ns")).replace("500m", "private")
    result = apply_image_pin.run_pinned(["kubectl", "apply", "-f", "-"], doc)
    assert result.returncode == 2 and "requests.cpu" in result.stderr
    assert "private" not in result.stderr


@pytest.mark.parametrize("verb", ["diff", "apply"])
def test_server_dry_run_failure_holds_the_rollout(monkeypatch, capsys, verb):
    """A denied preview must never become a diff with changes or reach apply."""

    learned = []
    calls = []

    class Client:
        prefix = ["--context", "initial"]

        def check(self, req):
            return "allowed"

        def learn(self, requests, stderr):
            learned.append((list(requests), stderr))

    def reject(args, body):
        calls.append((args, body))
        return _done(args, 1, "private", "Error from server (Forbidden): private")

    monkeypatch.setattr(apply_image_pin, "operator_access", Client)
    monkeypatch.setattr(apply_image_pin, "run_command", reject)
    doc = _workload("alpha", "Deployment", "ns")
    doc["spec"]["template"]["spec"]["tolerations"] = [{"key": "nautilus.io/reservation"}]
    body = yaml.safe_dump(doc)
    result = apply_image_pin.run_pinned(["kubectl", verb, "-f", "-"], body)
    assert result.returncode == 2 and "dry-run" in result.stderr
    assert "private" not in result.stdout + result.stderr
    assert len(calls) == 1 and "--dry-run=server" in calls[0][0] and calls[0][1] == body
    assert "reservation" in capsys.readouterr().err
    assert learned == [
        (
            [
                apply_image_pin.AccessRequest(action, "deployments", "ns", "apps", "alpha")
                for action in ("get", "patch")
            ],
            "Error from server (Forbidden): private",
        )
    ]
