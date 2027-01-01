"""Tests of the one-off Job that ``k8s.jobs.derived_job`` makes from a committed workload."""

from __future__ import annotations

import argparse
import inspect
import json
from pathlib import Path
import subprocess
from typing import Any

import pytest
import yaml

from common.io import kubectl
from common.io.kubectl import KubectlError
from k8s.dev.apply_committed import Committed
from k8s.jobs import derived_job
from k8s.jobs.derived_job import QUIET_ENV, Changes, Source
from tests.support.k8s_manifest_support import pod_spec_of

RUN = inspect.signature(kubectl.run)
WEBHOOK = (
    'Error from server: error when creating "STDIN": admission webhook "job.nrp-nautilus.io" '
    "denied the request: Your pods resources utilization is too low"
)


def pod_spec() -> dict[str, Any]:
    """Return a Pod spec with one init container and two containers."""

    return {
        "initContainers": [
            {"name": "prep", "image": "prep:1", "command": ["prep"], "readinessProbe": {}}
        ],
        "containers": [
            {
                "name": "main",
                "image": "main:1",
                "command": ["serve"],
                "args": ["--port=1"],
                "env": [{"name": "A", "value": "1"}, {"name": "B", "value": "2"}],
                "livenessProbe": {},
                "startupProbe": {},
            },
            {"name": "side", "image": "side:1"},
        ],
        "volumes": [{"name": "data", "persistentVolumeClaim": {"claimName": "data"}}],
    }


def workload(kind: str, name: str = "work") -> dict[str, Any]:
    """Return a workload of a kind, with a Pod template."""

    template = {"metadata": {"labels": {"app": "work"}}, "spec": pod_spec()}
    metadata = {"name": name, "namespace": "ihv-cenic", "labels": {"team": "ihv"}}
    if kind == "CronJob":
        spec: dict[str, Any] = {
            "schedule": "1 2 3 * *",
            "jobTemplate": {
                "metadata": {"labels": {"job": "nightly"}},
                "spec": {
                    "backoffLimit": 1,
                    "activeDeadlineSeconds": 900,
                    "template": template,
                },
            },
        }
    elif kind == "Job":
        spec = {"selector": {"matchLabels": {}}, "manualSelector": True, "template": template}
    else:
        spec = {
            "replicas": 1,
            "selector": {"matchLabels": {"app": "work"}},
            "template": template,
        }
    return {"apiVersion": "v1", "kind": kind, "metadata": metadata, "spec": spec}


def source(kind: str = "CronJob", **changes: Any) -> Source:
    """Return a source of a kind, with changed workload fields."""

    body = workload(kind)
    body.update(changes)
    return Source("k8s/x.yaml", "HEAD", "c0ffee", kind, "work", body)


def containers(job: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Return the containers of a Job by name, init containers too."""

    pod = job["spec"]["template"]["spec"]
    return {c["name"]: c for c in [*pod["initContainers"], *pod["containers"]]}


def test_a_cronjob_gives_its_job_template_with_our_labels_and_source() -> None:
    """The Job keeps the template, adds the manager label, and names the source commit."""

    job = derived_job.derive_job(source(), "one", Changes())

    assert job["metadata"] == {
        "name": "one",
        "namespace": "ihv-cenic",
        "labels": {"job": "nightly", derived_job.MANAGER_LABEL: derived_job.MANAGER},
        "annotations": {
            derived_job.FROM_ANNOTATION: "cronjob/work",
            derived_job.SOURCE_ANNOTATION: "k8s/x.yaml@c0ffee",
        },
    }
    expected = workload("CronJob")["spec"]["jobTemplate"]["spec"]
    expected["template"]["spec"]["activeDeadlineSeconds"] = 840
    assert job["spec"] == expected


def test_a_job_drops_its_selector_and_keeps_its_labels() -> None:
    """The API server sets the selector of a new Job, so the copy has none."""

    job = derived_job.derive_job(source("Job"), "one", Changes())

    assert "selector" not in job["spec"]
    assert "manualSelector" not in job["spec"]
    assert job["metadata"]["labels"]["team"] == "ihv"
    assert job["spec"]["template"]["metadata"] == {"labels": {"app": "work"}}


def test_a_deployment_runs_once_with_new_pod_labels_no_probes_and_a_deadline() -> None:
    """No Service or network policy of the Deployment selects the Job, and it ends."""

    job = derived_job.derive_job(source("Deployment"), "one", Changes())
    spec = job["spec"]
    pod = spec["template"]["spec"]

    assert spec["template"]["metadata"] == {
        "labels": {
            derived_job.MANAGER_LABEL: derived_job.MANAGER,
            derived_job.DERIVED_LABEL: "one",
        }
    }
    assert spec["backoffLimit"] == 0
    assert "replicas" not in spec
    assert "selector" not in spec
    assert pod["restartPolicy"] == "Never"
    assert (spec["activeDeadlineSeconds"], pod["activeDeadlineSeconds"]) == (3600, 3540)
    for container in containers(job).values():
        assert not set(derived_job.PROBES) & set(container)
    assert job["metadata"]["labels"] == {derived_job.MANAGER_LABEL: derived_job.MANAGER}


def test_the_source_workload_stays_unchanged() -> None:
    """Each change goes to a copy, so one source can give several Jobs."""

    each = source("Deployment")
    before = json.dumps(each.workload, sort_keys=True)

    derived_job.derive_job(
        each,
        "one",
        Changes(commands={"main": ["x"]}, env={"main": {"A": "9"}}, quiet=True, deadline=600),
    )

    assert json.dumps(each.workload, sort_keys=True) == before


def test_a_statefulset_is_refused() -> None:
    """A Job cannot carry volume claim templates."""

    with pytest.raises(ValueError, match="StatefulSet cannot give a Job"):
        derived_job.derive_job(source("StatefulSet"), "one", Changes())


def test_a_source_without_a_namespace_is_refused() -> None:
    """The Job goes to the namespace of its source, so the source must name one."""

    with pytest.raises(ValueError, match="names no namespace"):
        derived_job.derive_job(source(metadata={"name": "work"}), "one", Changes())


def test_a_command_replaces_the_command_and_drops_the_arguments() -> None:
    """The new command runs alone, and the other containers keep theirs."""

    job = derived_job.derive_job(source(), "one", Changes(commands={"main": ["cat", "/x"]}))
    found = containers(job)

    assert found["main"]["command"] == ["cat", "/x"]
    assert "args" not in found["main"]
    assert found["prep"]["command"] == ["prep"]


@pytest.mark.parametrize(
    ("name", "field", "value"),
    [
        ("main", "args", ["--port=1", "--a", "--b"]),
        ("prep", "command", ["prep", "--a", "--b"]),
        ("side", "args", ["--a", "--b"]),
    ],
)
def test_an_appended_argument_goes_to_the_arguments_else_to_the_command(
    name: str, field: str, value: list[str]
) -> None:
    """With no arguments, an argument ends the command. With neither, it starts the args."""

    job = derived_job.derive_job(source(), "one", Changes(appended={name: ["--a", "--b"]}))

    assert containers(job)[name][field] == value


def test_an_image_and_variables_change_and_the_other_variables_keep_their_order() -> None:
    """A set variable moves to the end with its new value, and the others stay."""

    job = derived_job.derive_job(
        source(),
        "one",
        Changes(images={"side": "side:2"}, env={"main": {"A": "9", "C": "3"}}),
    )
    found = containers(job)

    assert found["side"]["image"] == "side:2"
    assert found["main"]["env"] == [
        {"name": "B", "value": "2"},
        {"name": "A", "value": "9"},
        {"name": "C", "value": "3"},
    ]


def test_quiet_blanks_each_sender_in_each_container() -> None:
    """Init containers and containers both get QUIET_ENV, so nothing sends a message."""

    job = derived_job.derive_job(source(), "one", Changes(quiet=True))

    for container in containers(job).values():
        values = {row["name"]: row["value"] for row in container["env"]}
        assert QUIET_ENV.items() <= values.items()
    assert containers(job)["main"]["env"][:2] == [
        {"name": "A", "value": "1"},
        {"name": "B", "value": "2"},
    ]


def test_quiet_blanks_a_sender_that_the_source_sets_from_a_secret() -> None:
    """A sender with a value from a Secret becomes blank, so the copy sends no message."""

    body = workload("CronJob")
    main = pod_spec_of(body)["containers"][0]
    secret = {"secretKeyRef": {"name": "alerts", "key": "slack"}}
    main["env"].append({"name": "SLACK_WEBHOOK_URL", "valueFrom": secret})
    work = Source("k8s/x.yaml", "HEAD", "c0ffee", "CronJob", "work", body)

    job = derived_job.derive_job(work, "one", Changes(quiet=True))

    rows = [
        row for row in containers(job)["main"]["env"] if row["name"] == "SLACK_WEBHOOK_URL"
    ]
    assert rows == [{"name": "SLACK_WEBHOOK_URL", "value": ""}]


def test_a_repo_image_replaces_each_image_of_its_repository() -> None:
    """Init containers and containers of the repository get the image, others keep theirs."""

    body = workload("CronJob")
    pod = pod_spec_of(body)
    pod["initContainers"][0]["image"] = "registry.test:5000/ihv/runtime@sha256:" + "a" * 64
    pod["containers"][1]["image"] = "registry.test:5000/ihv/runtime:old"
    work = Source("k8s/x.yaml", "HEAD", "c0ffee", "CronJob", "work", body)
    new = "registry.test:5000/ihv/runtime@sha256:" + "b" * 64

    job = derived_job.derive_job(work, "one", Changes(repo_image=new))

    images = {name: c["image"] for name, c in containers(job).items()}
    assert images == {"prep": new, "main": "main:1", "side": new}


def test_a_repo_image_that_no_container_has_is_refused() -> None:
    """A wrong repository must fail, not give a Job of the old image."""

    with pytest.raises(ValueError, match="No container of the Pod has an image of other/x"):
        derived_job.derive_job(source(), "one", Changes(repo_image="other/x:1"))


@pytest.mark.parametrize(
    ("image", "name"),
    [
        ("main:1", "main"),
        ("registry.test:5000/ihv/runtime", "registry.test:5000/ihv/runtime"),
        (
            "registry.test:5000/ihv/runtime:2@sha256:" + "c" * 64,
            "registry.test:5000/ihv/runtime",
        ),
    ],
)
def test_the_repository_drops_the_tag_and_digest_but_not_a_port(image: str, name: str) -> None:
    """A registry port has a colon too, so only a colon after the last slash starts a tag."""

    assert derived_job.repository(image) == name


def test_a_node_replaces_the_node_affinity_and_keeps_the_rest() -> None:
    """The Job requires the node, so a source rule that excludes it no longer applies."""

    body = workload("CronJob")
    pod = pod_spec_of(body)
    pod["affinity"] = {"nodeAffinity": {"excluded": True}, "podAntiAffinity": {"kept": True}}
    work = Source("k8s/x.yaml", "HEAD", "c0ffee", "CronJob", "work", body)

    job = derived_job.derive_job(work, "one", Changes(node="held.example"))

    affinity = job["spec"]["template"]["spec"]["affinity"]
    assert affinity["podAntiAffinity"] == {"kept": True}
    assert affinity["nodeAffinity"] == derived_job.node_affinity("held.example")
    (term,) = affinity["nodeAffinity"]["requiredDuringSchedulingIgnoredDuringExecution"][
        "nodeSelectorTerms"
    ]
    assert term == {
        "matchExpressions": [
            {"key": "kubernetes.io/hostname", "operator": "In", "values": ["held.example"]}
        ]
    }


def test_resources_set_cpu_and_memory_and_keep_the_other_resources() -> None:
    """A short check of a large source requests less, and keeps its other resources."""

    body = workload("CronJob")
    main = pod_spec_of(body)["containers"][0]
    main["resources"] = {
        "requests": {"cpu": "4", "memory": "16Gi", "ephemeral-storage": "1Gi"},
        "limits": {"cpu": "4", "memory": "16Gi", "nvidia.com/gpu": "1"},
    }
    work = Source("k8s/x.yaml", "HEAD", "c0ffee", "CronJob", "work", body)

    job = derived_job.derive_job(
        work, "one", Changes(resources={"main": ("100m", "256Mi"), "side": ("50m", "64Mi")})
    )

    found = containers(job)
    assert found["main"]["resources"] == {
        "requests": {"cpu": "100m", "memory": "256Mi", "ephemeral-storage": "1Gi"},
        "limits": {"cpu": "100m", "memory": "256Mi", "nvidia.com/gpu": "1"},
    }
    assert found["side"]["resources"] == {
        "requests": {"cpu": "50m", "memory": "64Mi"},
        "limits": {"cpu": "50m", "memory": "64Mi"},
    }
    assert "resources" not in found["prep"]


def test_resources_for_a_container_that_is_not_there_are_refused() -> None:
    """A wrong name must fail, not give a Job with the large requests."""

    with pytest.raises(ValueError, match="no container named typo"):
        derived_job.derive_job(source(), "one", Changes(resources={"typo": ("1", "1Gi")}))


@pytest.mark.parametrize(
    ("text", "value"),
    [("c=100m,256Mi", ("c", ("100m", "256Mi"))), ("c=0.5,1G", ("c", ("0.5", "1G")))],
)
def test_a_resources_pair_gives_cpu_and_memory(text: str, value: Any) -> None:
    """CPU takes cores or millicores, and memory takes bytes with or without a unit."""

    assert derived_job.resources_pair(text) == value


@pytest.mark.parametrize(
    "text", ["c=100m", "c=100m,", "c=,256Mi", "c=1x,1Gi", "c=1,1Xi", "100m,1Gi"]
)
def test_a_bad_resources_pair_is_refused(text: str) -> None:
    """Each quantity needs its form, so a typo fails before the Job exists."""

    with pytest.raises(argparse.ArgumentTypeError):
        derived_job.resources_pair(text)


def test_a_change_to_a_container_that_is_not_there_is_refused() -> None:
    """A wrong name must fail, not make a Job without the change."""

    with pytest.raises(ValueError, match="no container named nope, typo"):
        derived_job.derive_job(
            source(), "one", Changes(commands={"nope": ["x"]}, images={"typo": "y"})
        )


@pytest.mark.parametrize(("value", "refused"), [("abc", True), ("", False)])
def test_a_secret_like_variable_takes_only_an_empty_value(value: str, refused: bool) -> None:
    """job.json keeps each value, so a secret comes from the source. Blanking one is fine."""

    changes = Changes(env={"main": {"API_TOKEN": value, "PLAIN": "x"}})
    if refused:
        with pytest.raises(ValueError, match="API_TOKEN can only be empty"):
            derived_job.derive_job(source(), "one", changes)
    else:
        found = containers(derived_job.derive_job(source(), "one", changes))["main"]["env"]
        assert {"name": "API_TOKEN", "value": ""} in found


@pytest.mark.parametrize(("deadline", "pod"), [(121, 61), (7200, 7140)])
def test_a_deadline_sets_the_job_and_a_pod_deadline_60_seconds_earlier(
    deadline: int, pod: int
) -> None:
    """The Pod ends first, so the Job can still save the log of a stalled run."""

    job = derived_job.derive_job(source(), "one", Changes(deadline=deadline))

    assert job["spec"]["activeDeadlineSeconds"] == deadline
    assert job["spec"]["template"]["spec"]["activeDeadlineSeconds"] == pod


def test_a_deadline_of_120_seconds_or_less_is_refused() -> None:
    """The Pod deadline must stay above 60 seconds."""

    with pytest.raises(ValueError, match="more than 120 s"):
        derived_job.derive_job(source(), "one", Changes(deadline=120))


def test_a_source_job_deadline_without_a_pod_deadline_gets_one() -> None:
    """The rule of December 20 holds without --deadline: the Pod ends 60 s first."""

    job = derived_job.derive_job(source(), "one", Changes())

    assert job["spec"]["activeDeadlineSeconds"] == 900
    assert job["spec"]["template"]["spec"]["activeDeadlineSeconds"] == 840


@pytest.mark.parametrize("seconds", [60, 120])
def test_a_short_source_deadline_stays_without_a_pod_deadline(seconds: int) -> None:
    """A source deadline of 120 s or less is the choice of the source, so the Job keeps it."""

    short = source()
    short.workload["spec"]["jobTemplate"]["spec"]["activeDeadlineSeconds"] = seconds

    job = derived_job.derive_job(short, "one", Changes())

    assert job["spec"]["activeDeadlineSeconds"] == seconds
    assert "activeDeadlineSeconds" not in job["spec"]["template"]["spec"]


def test_a_source_pod_deadline_stays_and_no_deadline_stays_none() -> None:
    """A Pod deadline of the source is kept, and a source with no deadline gets none."""

    kept = source()
    kept.workload["spec"]["jobTemplate"]["spec"]["template"]["spec"][
        "activeDeadlineSeconds"
    ] = 30
    none = source("Job")

    assert (
        derived_job.derive_job(kept, "one", Changes())["spec"]["template"]["spec"][
            "activeDeadlineSeconds"
        ]
        == 30
    )
    assert (
        "activeDeadlineSeconds" not in derived_job.derive_job(none, "one", Changes())["spec"]
    )


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        (Changes(commands={"main": ["run", "--token=abc"]}), "looks like a secret option"),
        (Changes(appended={"main": ["--PASSWORD", "x"]}), "looks like a secret option"),
        (Changes(appended={"side": ["-access-key=k"]}), "looks like a secret option"),
        (Changes(commands={"main": ["sh", "-c", "a\nb"]}), "Ship code in an image"),
        (Changes(appended={"main": ["x" * 201]}), "201 characters"),
    ],
)
def test_a_new_command_word_with_a_secret_option_or_code_is_refused(
    changes: Changes, message: str
) -> None:
    """job.json keeps each word, and a manifest takes only a short fixed command."""

    with pytest.raises(ValueError, match=message) as refused:
        derived_job.derive_job(source(), "one", changes)
    assert "abc" not in str(refused.value)


def test_a_short_plain_command_word_passes() -> None:
    """A word of 200 characters, a path, and a plain option are fine."""

    changes = Changes(commands={"main": ["cat", "x" * 200, "--check-file=/work/check"]})

    assert containers(derived_job.derive_job(source(), "one", changes))["main"]["command"][
        1:2
    ] == ["x" * 200]


def fake_reader(
    monkeypatch: pytest.MonkeyPatch, text: str, *, differs: bool = False
) -> list[tuple[Any, ...]]:
    """Answer the commit reader with one commit and one manifest, and return the calls."""

    calls: list[tuple[Any, ...]] = []

    def read(path: str, ref: str = "HEAD", *, repo: Path | None = None) -> Committed:
        """Give the manifest at commit ``c0ffee``, as the shared reader gives it."""

        calls.append((path, ref, repo))
        top = derived_job.REPOSITORY_ROOT if repo is None else Path(repo)
        return Committed(path, top, "c0ffee", text, differs)

    monkeypatch.setattr(derived_job, "read_workloads", read)
    return calls


def test_the_source_comes_from_the_commit_not_the_working_tree(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The shared reader reads the path at the revision from our repository."""

    text = yaml.safe_dump_all([workload("Deployment"), None, workload("CronJob")])
    calls = fake_reader(monkeypatch, text)

    found = derived_job.read_source("k8s/x.yaml", "main", "CronJob", "work")

    assert calls == [("k8s/x.yaml", "main", derived_job.REPOSITORY_ROOT)]
    assert (found.path, found.commit, found.ref, found.kind) == (
        "k8s/x.yaml",
        "c0ffee",
        "main",
        "CronJob",
    )
    assert found.workload == workload("CronJob")
    assert capsys.readouterr().err == ""


def test_a_working_edit_of_the_source_gets_a_warning(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A working file that differs from the commit is named on standard error."""

    fake_reader(monkeypatch, yaml.safe_dump(workload("Job")), differs=True)

    derived_job.read_source("k8s/x.yaml", "HEAD", "Job", "work")

    assert capsys.readouterr().err == (
        "Warning: the working file k8s/x.yaml differs from c0ffee. "
        "We use the committed file.\n"
    )


@pytest.mark.parametrize("count", [0, 2])
def test_a_manifest_without_exactly_one_match_is_refused(
    monkeypatch: pytest.MonkeyPatch, count: int
) -> None:
    """Zero or two workloads of the kind and name give a LookupError."""

    fake_reader(
        monkeypatch, yaml.safe_dump_all([workload("CronJob")] * count + [workload("Job")])
    )

    with pytest.raises(LookupError, match=f"holds {count} CronJob named work"):
        derived_job.read_source("k8s/x.yaml", "HEAD", "CronJob", "work")


def test_a_repo_reads_the_source_from_that_checkout_and_params_name_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """``--repo ../mcp`` reads the manifest in the mcp checkout, and params.json names it."""

    calls = fake_reader(monkeypatch, yaml.safe_dump(workload("CronJob")))

    status = derived_job.main(
        [
            "render",
            "--repo",
            "../mcp",
            "--manifest",
            "k8s/x.yaml",
            "--kind",
            "CronJob",
            "--name",
            "work",
            "--job-name",
            "one",
            "--out",
            str(tmp_path / "out"),
        ]
    )

    assert status == 0
    assert calls == [("k8s/x.yaml", "HEAD", Path("../mcp"))]
    params = json.loads((tmp_path / "out/params.json").read_text())
    assert params["source"]["repo"] == "../mcp"


def test_a_check_that_refuses_stops_the_render_before_any_write(tmp_path: Path) -> None:
    """The check reads the Job first, so a refused Job leaves no file."""

    seen: list[dict[str, Any]] = []

    def check(job: dict[str, Any]) -> None:
        """Record the Job, and refuse it."""

        seen.append(job)
        raise ValueError("no")

    with pytest.raises(ValueError, match="no"):
        derived_job.render(source(), "one", Changes(), tmp_path / "out", check=check)
    assert seen == [derived_job.derive_job(source(), "one", Changes())]
    assert not (tmp_path / "out").exists()


def test_render_writes_the_exact_job_and_its_parameters(tmp_path: Path) -> None:
    """job.json holds the bytes that run sends, and params.json names the source."""

    changes = Changes(
        commands={"main": ["x"]},
        env={"main": {"SLACK_WEBHOOK_URL": ""}},
        repo_image="main:2",
        node="held.example",
        resources={"main": ("100m", "256Mi")},
    )

    text = derived_job.render(source(), "one", changes, tmp_path / "out")

    assert (tmp_path / "out/job.json").read_text() == text
    assert json.loads(text) == derived_job.derive_job(source(), "one", changes)
    params = json.loads((tmp_path / "out/params.json").read_text())
    assert params["source"] == {
        "path": "k8s/x.yaml",
        "ref": "HEAD",
        "commit": "c0ffee",
        "kind": "CronJob",
        "name": "work",
        "repo": None,
    }
    assert params["job_name"] == "one"
    assert params["changes"]["commands"] == {"main": ["x"]}
    assert (params["changes"]["repo_image"], params["changes"]["node"]) == (
        "main:2",
        "held.example",
    )
    assert params["changes"]["resources"] == {"main": ["100m", "256Mi"]}


class FakeKubectl:
    """A kubectl stand-in that answers one create.

    Attributes:
        error: An error that the create raises, else ``None``.
        calls: Arguments and options of each call.
    """

    def __init__(self, error: BaseException | None = None, reply: str | None = None) -> None:
        self.error = error
        self.reply = reply
        self.calls: list[tuple[tuple[str, ...], dict[str, Any]]] = []

    def run(self, *args: str, **options: Any) -> str:
        """Answer a create with the Job and a UID."""

        RUN.bind(*args, **options)
        self.calls.append((args, options))
        if self.error is not None:
            raise self.error
        if self.reply is not None:
            return self.reply
        job = json.loads(options["input_text"])
        job["metadata"]["uid"] = "uid-1"
        return json.dumps(job)


@pytest.fixture
def followed(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Replace the follow, and return the followers that it got."""

    seen: list[dict[str, Any]] = []

    def follow(follower: Any, *, timeout: float, poll_seconds: float) -> str:
        """Record the follower, and end as a success."""

        seen.append({**vars(follower), "timeout": timeout, "poll_seconds": poll_seconds})
        return "succeeded"

    monkeypatch.setattr(derived_job, "follow", follow)
    return seen


def start(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fake: FakeKubectl, **options: Any
) -> int:
    """Render a Job, then run it against the fake."""

    monkeypatch.setattr(kubectl, "run", fake.run)
    text = derived_job.render(source(), "one", Changes(), tmp_path)
    return derived_job.run(text, tmp_path, **options)


def test_run_sends_the_rendered_bytes_and_follows_the_job_by_uid(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, followed: list[dict[str, Any]]
) -> None:
    """The create sends job.json, saves the reply, and the follow keeps the UID."""

    fake = FakeKubectl()

    assert start(monkeypatch, tmp_path, fake, timeout=60) == 0
    ((args, options),) = fake.calls
    assert args == ("create", "-f", "-", "-o", "json")
    assert options["namespace"] == "ihv-cenic"
    assert options["input_text"] == (tmp_path / "job.json").read_text()
    assert json.loads((tmp_path / "created.json").read_text())["metadata"]["uid"] == "uid-1"
    ((follower,),) = [followed]
    assert (follower["namespace"], follower["name"], follower["uid"]) == (
        "ihv-cenic",
        "one",
        "uid-1",
    )
    assert follower["evidence"].folder == tmp_path / "follow"
    assert follower["delete_on_success"] is False
    assert follower["timeout"] == 60


def test_a_dry_run_sends_the_job_with_a_server_dry_run_and_follows_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, followed: list[dict[str, Any]]
) -> None:
    """The server checks the Job and makes nothing, so there is nothing to follow."""

    fake = FakeKubectl()

    assert start(monkeypatch, tmp_path, fake, dry_run=True) == 0
    assert fake.calls[0][0][:2] == ("create", "--dry-run=server")
    assert (tmp_path / "dry-run.json").exists()
    assert not (tmp_path / "created.json").exists()
    assert followed == []


@pytest.mark.parametrize(
    ("error", "dry_run", "status", "can_exist"),
    [
        (KubectlError(1, ["kubectl"], "", WEBHOOK), False, 2, False),
        (
            KubectlError(1, ["kubectl"], "", 'jobs.batch "one" (AlreadyExists)'),
            False,
            2,
            False,
        ),
        (subprocess.TimeoutExpired(["kubectl"], 60), False, 4, True),
        (KubectlError(1, ["kubectl"], "", "connection refused"), True, 4, False),
    ],
)
def test_a_refused_create_exits_2_and_another_failure_exits_4(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    followed: list[dict[str, Any]],
    error: BaseException,
    dry_run: bool,
    status: int,
    can_exist: bool,
) -> None:
    """A refusal made nothing. After another failure a real create can have made the Job."""

    assert start(monkeypatch, tmp_path, FakeKubectl(error), dry_run=dry_run) == status
    message = capsys.readouterr().err
    assert "the create failed" in message
    assert ("can exist" in message) is can_exist
    assert followed == []


@pytest.mark.parametrize(
    ("reply", "dry_run", "status"),
    [
        ("not json", False, 4),
        ("[]", False, 4),
        ("[1]", True, 4),
        ('{"metadata": {}}', False, 4),
        ('{"metadata": {}}', True, 0),
    ],
)
def test_a_create_reply_without_a_job_ends_as_unread(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    followed: list[dict[str, Any]],
    reply: str,
    dry_run: bool,
    status: int,
) -> None:
    """The create can have made a Job that the reply does not show, so nothing is followed.

    A server dry run makes nothing, so its reply needs no UID.
    """

    assert start(monkeypatch, tmp_path, FakeKubectl(reply=reply), dry_run=dry_run) == status
    assert ("The Job can exist" in capsys.readouterr().err) is (status == 4)
    assert followed == []


def test_main_redacts_a_source_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """An error can quote a path or a command, so it goes through the redaction."""

    fake_reader(monkeypatch, yaml.safe_dump(workload("Job")))
    argv = ["render", "--manifest=k8s/token=abc.yaml", "--kind=CronJob", "--name=work"]

    assert derived_job.main([*argv, "--job-name=one", f"--out={tmp_path / 'out'}"]) == 2
    error = capsys.readouterr().err
    assert "holds 0 CronJob" in error
    assert "abc" not in error


def test_main_renders_from_the_command_line(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Each option reaches the Job, and render sends nothing."""

    fake_reader(monkeypatch, yaml.safe_dump(workload("CronJob")))
    monkeypatch.setattr(kubectl, "run", FakeKubectl(AssertionError("no create")).run)
    argv = [
        "render",
        "--manifest=k8s/x.yaml",
        "--kind=CronJob",
        "--name=work",
        "--job-name=one",
        f"--out={tmp_path / 'out'}",
        '--command=main=["cat", "/a=b"]',
        "--append-arg=prep=--x=1",
        "--append-arg=prep=--y",
        "--env=main=A=b=c",
        "--image=side=side:2",
        "--image-repo=main:2",
        "--node=held.example",
        "--resources=main=100m,256Mi",
        "--quiet",
        "--deadline=600",
    ]

    assert derived_job.main(argv) == 0
    found = containers(json.loads((tmp_path / "out/job.json").read_text()))
    assert found["main"]["command"] == ["cat", "/a=b"]
    assert found["prep"]["command"] == ["prep", "--x=1", "--y"]
    assert {"name": "A", "value": "b=c"} in found["main"]["env"]
    assert found["side"]["image"] == "side:2"
    assert found["main"]["image"] == "main:2"
    assert found["main"]["resources"]["limits"] == {"cpu": "100m", "memory": "256Mi"}
    assert {"name": "SEND_FAILURE_ALERTS", "value": "0"} in found["side"]["env"]
    pod = json.loads((tmp_path / "out/job.json").read_text())["spec"]["template"]["spec"]
    assert pod["affinity"]["nodeAffinity"] == derived_job.node_affinity("held.example")


def test_main_exits_2_for_a_source_that_is_not_there(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A missing workload stops the command before it writes anything."""

    fake_reader(monkeypatch, yaml.safe_dump(workload("Job")))
    argv = ["render", "--manifest=k8s/x.yaml", "--kind=CronJob", "--name=work"]

    assert derived_job.main([*argv, "--job-name=one", f"--out={tmp_path / 'out'}"]) == 2
    assert "holds 0 CronJob" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize(
    "option",
    [
        "--dry-run",
        "--command=main=x",
        '--command=main={"a": 1}',
        "--command=main=[1]",
        "--command=main",
        "--env=main=A",
        "--env=main==1",
        "--env==A=1",
        "--job-name=Bad_Name",
        "--kind=StatefulSet",
    ],
)
def test_a_bad_option_is_a_usage_error(tmp_path: Path, option: str) -> None:
    """Each malformed option stops the parser with status 2."""

    argv = ["render", "--manifest=m", "--kind=Job", "--name=w", "--job-name=one"]
    argv += [f"--out={tmp_path / 'out'}", option]

    with pytest.raises(SystemExit) as stop:
        derived_job.parse_args(argv)
    assert stop.value.code == 2


@pytest.mark.parametrize(
    ("parse", "text", "value"),
    [
        (derived_job.pair, "c=a=b", ("c", "a=b")),
        (derived_job.pair, "c=", ("c", "")),
        (derived_job.command_pair, 'c=["a"]', ("c", ["a"])),
        (derived_job.env_pair, "c=N=", ("c", ("N", ""))),
    ],
)
def test_a_pair_splits_at_its_first_equals_sign(parse: Any, text: str, value: Any) -> None:
    """A value can hold an equals sign, and an empty value is a value."""

    assert parse(text) == value


@pytest.mark.parametrize("text", ["c=[]", "c=true", 'c=["a", 1]', 'c={"a": "b"}'])
def test_a_command_must_be_a_list_of_one_or_more_strings(text: str) -> None:
    """An empty command would run the entrypoint of the image, the work of the source."""

    with pytest.raises(argparse.ArgumentTypeError):
        derived_job.command_pair(text)


@pytest.mark.parametrize("text", ["c", "=v"])
def test_a_pair_without_a_container_or_an_equals_sign_is_refused(text: str) -> None:
    """The container and the equals sign are both required."""

    with pytest.raises(argparse.ArgumentTypeError):
        derived_job.pair(text)


def test_derived_follows_share_the_adaptive_controls(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, followed: list[dict[str, Any]]
) -> None:
    """A derived run can use a runtime estimate and opt out of event watches."""

    assert (
        start(monkeypatch, tmp_path, FakeKubectl(), expected_duration=1200, watch=False) == 0
    )
    assert followed[0]["poll_seconds"] is None
    assert followed[0]["timing"].expected == 1200
    assert not followed[0]["timing"].watch
