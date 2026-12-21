"""Tests for the shared kubectl runner of operator commands."""

from __future__ import annotations

import subprocess

import pytest

from common.io import kubectl


class FakeTextCommand:
    """Record each command and return one prepared process result."""

    def __init__(self, stdout: str = "", returncode: int = 0, stderr: str = "") -> None:
        self.calls: list[tuple[list[str], str | None, float | None]] = []
        self.result = (returncode, stdout, stderr)

    def __call__(
        self,
        args: list[str],
        *,
        input_text: str | None = None,
        timeout: float | None = None,
    ) -> subprocess.CompletedProcess[str]:
        self.calls.append((list(args), input_text, timeout))
        returncode, stdout, stderr = self.result
        return subprocess.CompletedProcess(args, returncode, stdout, stderr)


def test_run_puts_global_options_before_the_command(monkeypatch) -> None:
    """Context, request timeout, and namespace come first, in that order."""
    fake = FakeTextCommand(stdout="out\n")
    monkeypatch.setattr(kubectl, "run_text_command", fake)

    output = kubectl.run(
        "get",
        "job",
        "one",
        namespace="ns",
        context="nrp",
        request_timeout=10,
        timeout=15,
        input_text="body",
    )

    assert output == "out\n"
    assert fake.calls == [
        (
            [
                "kubectl",
                "--context",
                "nrp",
                "--request-timeout=10s",
                "-n",
                "ns",
                "get",
                "job",
                "one",
            ],
            "body",
            15,
        )
    ]


def test_run_without_options_passes_only_the_arguments(monkeypatch) -> None:
    """A caller that names the namespace in its own arguments gets no extra options."""
    fake = FakeTextCommand()
    monkeypatch.setattr(kubectl, "run_text_command", fake)

    kubectl.run("-n", "ns", "logs", "pod")

    assert fake.calls == [(["kubectl", "-n", "ns", "logs", "pod"], None, None)]


def test_run_json_sends_the_body_and_decodes_the_reply(monkeypatch) -> None:
    """A JSON body goes on standard input, and the JSON reply comes back decoded."""
    fake = FakeTextCommand(stdout='{"kind": "Job"}')
    monkeypatch.setattr(kubectl, "run_text_command", fake)

    reply = kubectl.run_json("create", "-f", "-", "-o", "json", body={"kind": "Job"})

    assert reply == {"kind": "Job"}
    assert fake.calls[0][1] == '{"kind": "Job"}'


def test_run_json_returns_none_for_empty_output(monkeypatch) -> None:
    """An ``--ignore-not-found`` read of an absent resource gives ``None``."""
    monkeypatch.setattr(kubectl, "run_text_command", FakeTextCommand(stdout="\n"))

    assert kubectl.run_json("get", "job", "gone", "--ignore-not-found", "-o", "json") is None


def test_failure_raises_called_process_error_with_kubectl_text(monkeypatch) -> None:
    """The error keeps the process fields and ends with kubectl's last error line."""
    monkeypatch.setattr(
        kubectl,
        "run_text_command",
        FakeTextCommand(
            returncode=1, stderr="warning\nError from server (NotFound): no job\n"
        ),
    )

    with pytest.raises(subprocess.CalledProcessError) as caught:
        kubectl.run("get", "job", "gone", namespace="ns")

    error = caught.value
    assert isinstance(error, kubectl.KubectlError)
    assert error.returncode == 1
    assert error.cmd == ["kubectl", "-n", "ns", "get", "job", "gone"]
    assert str(error).endswith("Error from server (NotFound): no job")


def test_failure_without_error_text_says_so(monkeypatch) -> None:
    """A silent failure still gives a complete message."""
    monkeypatch.setattr(kubectl, "run_text_command", FakeTextCommand(returncode=2))

    with pytest.raises(kubectl.KubectlError, match="kubectl wrote no error text"):
        kubectl.run("version")


def test_apply_manifest_sends_the_manifest_on_standard_input(monkeypatch) -> None:
    """A manifest can hold Secret data, so it never goes into the arguments."""
    fake = FakeTextCommand(stdout="secret/x configured\n")
    monkeypatch.setattr(kubectl, "run_text_command", fake)

    assert kubectl.apply_manifest("kind: Secret\n") == "secret/x configured\n"
    assert fake.calls == [(["kubectl", "apply", "-f", "-"], "kind: Secret\n", None)]


def test_secret_values_reads_the_secret_once_and_decodes_the_named_keys(monkeypatch) -> None:
    """Decode only the requested keys, in request order, from one namespaced read."""

    fake = FakeTextCommand(
        stdout='{"data": {"B": "Yg==", "A": "YQ==", "UNUSED": "eA=="}}',
    )
    monkeypatch.setattr(kubectl, "run_text_command", fake)

    values = kubectl.secret_values("demo", ("A", "B"), namespace="ns")

    assert list(values.items()) == [("A", "a"), ("B", "b")]
    assert fake.calls == [
        (["kubectl", "-n", "ns", "get", "secret", "demo", "-o", "json"], None, None)
    ]


@pytest.mark.parametrize(
    ("secret", "message"),
    [
        ({"data": {"A": "YQ=="}}, "Secret ns/demo is missing required keys: B, C"),
        ({}, "Secret ns/demo is missing required keys: A, B, C"),
        ({"data": {"A": "not base64!", "B": "Yg==", "C": "Yw=="}}, "base64"),
        ({"data": {"A": "/w==", "B": "Yg==", "C": "Yw=="}}, "utf-8"),
    ],
)
def test_decode_secret_values_rejects_missing_keys_and_bad_values(
    secret: dict[str, object], message: str
) -> None:
    """Name the Secret and every missing key, and refuse values that are not UTF-8 text."""

    with pytest.raises(ValueError, match=message):
        kubectl.decode_secret_values(secret, ("A", "B", "C"), reference="ns/demo")


def test_contains_manifest_allows_default_fields_and_nothing_else() -> None:
    """Accept fields that Kubernetes adds, and refuse a missing or changed reviewed field."""

    manifest = {
        "spec": {
            "backoffLimit": 0,
            "template": {"spec": {"containers": [{"name": "migrate", "image": "app@sha"}]}},
        }
    }
    live = {
        "metadata": {"uid": "1"},
        "spec": {
            "backoffLimit": 0,
            "completions": 1,
            "template": {
                "spec": {
                    "containers": [
                        {
                            "name": "migrate",
                            "image": "app@sha",
                            "imagePullPolicy": "IfNotPresent",
                        }
                    ],
                    "restartPolicy": "Never",
                }
            },
        },
    }

    assert kubectl.contains_manifest(live, manifest)
    assert not kubectl.contains_manifest({"spec": {"completions": 1}}, manifest)
    changed = {"spec": {**live["spec"], "backoffLimit": 1}}
    assert not kubectl.contains_manifest(changed, manifest)


@pytest.mark.parametrize(
    ("live", "manifest"),
    [
        (["a", "b", "c"], ["a", "b"]),
        (["b", "a"], ["a", "b"]),
        (True, 1),
        (1.0, 1),
        ({"a": 1}, [{"a": 1}]),
    ],
)
def test_contains_manifest_matches_lists_by_position_and_values_by_type(
    live: object, manifest: object
) -> None:
    """Refuse a longer or reordered list, and a value of another type that compares equal."""

    assert not kubectl.contains_manifest(live, manifest)
