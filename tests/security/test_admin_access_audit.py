"""Exercise the live audit's authorization verdict with captured permission shapes."""

from security.admin_access_audit import OWNER, assess_namespace


def test_job_creation_is_credential_access_without_secret_get() -> None:
    """A user-created workload can mount Secrets without explicit Secret read permission."""
    result = assess_namespace(
        "example",
        [],
        {
            "notebook": {
                "resourceRules": [
                    {"apiGroups": ["batch"], "resources": ["jobs"], "verbs": ["create"]}
                ]
            }
        },
    )
    assert not result["verified"]
    assert result["findings"][0]["kind"] == "interactive-privilege"


def test_named_secret_read_is_still_an_interactive_credential_grant() -> None:
    """Resource-name restrictions do not make a private credential safe for notebooks."""
    result = assess_namespace(
        "example",
        [],
        {
            "notebook": {
                "resourceRules": [
                    {
                        "apiGroups": [""],
                        "resources": ["secrets"],
                        "resourceNames": ["database"],
                        "verbs": ["get"],
                    }
                ]
            }
        },
    )
    assert not result["verified"]


def test_owner_and_trusted_controller_bindings_with_empty_notebook_rules_pass() -> None:
    """Preserve the explicit operator and runtime controllers without broad user groups."""
    bindings = [
        {
            "metadata": {"name": "operator"},
            "roleRef": {"name": "admin"},
            "subjects": [
                {"kind": "User", "name": OWNER},
                {"kind": "ServiceAccount", "name": "hub"},
            ],
        }
    ]
    result = assess_namespace(
        "example", bindings, {"notebook": {"resourceRules": [], "incomplete": False}}
    )
    assert result == {
        "namespace": "example",
        "verified": True,
        "findings": [],
        "namespace_bindings": [],
    }


def test_incomplete_rules_cannot_pass_and_membership_is_preserved() -> None:
    """A missing authorization result must not be mistaken for denied access."""
    bindings = [
        {
            "metadata": {"name": "members"},
            "roleRef": {"name": "edit"},
            "subjects": [{"kind": "Group", "name": "oidcgroup:example"}],
        }
    ]
    result = assess_namespace(
        "example", bindings, {"notebook": {"incomplete": True, "resourceRules": []}}
    )
    assert [finding["kind"] for finding in result["findings"]] == [
        "incomplete-permissions",
    ]
    assert result["namespace_bindings"][0]["role"] == "edit"


def test_members_and_namespace_admins_are_not_external_users() -> None:
    """The audit must not prescribe removing approved namespace command access."""
    bindings = [
        {
            "metadata": {"name": "members"},
            "roleRef": {"name": "edit"},
            "subjects": [{"kind": "Group", "name": "oidcgroup:example"}],
        },
        {
            "metadata": {"name": "admins"},
            "roleRef": {"name": "admin"},
            "subjects": [{"kind": "Group", "name": "oidcgroup:example:admin"}],
        },
    ]
    result = assess_namespace("example", bindings, {})
    assert result["verified"]
    assert len(result["namespace_bindings"]) == 2


def test_public_identity_grants_require_review() -> None:
    """An authenticated cluster outsider is not automatically a project member."""
    result = assess_namespace(
        "example",
        [
            {
                "metadata": {"name": "public"},
                "roleRef": {"name": "edit"},
                "subjects": [{"kind": "Group", "name": "system:authenticated"}],
            }
        ],
        {},
    )
    assert not result["verified"]
    assert result["findings"][0]["kind"] == "external-binding-review"


def test_writable_configmaps_are_an_indirect_workload_control() -> None:
    """A mounted runtime script must not be writable by an interactive identity."""
    result = assess_namespace(
        "example",
        [],
        {
            "notebook": {
                "resourceRules": [
                    {"apiGroups": [""], "resources": ["configmaps"], "verbs": ["patch"]}
                ]
            }
        },
    )
    assert not result["verified"]


def test_failed_authentication_output_is_not_written_or_printed(
    tmp_path, monkeypatch, capsys
) -> None:
    """Authentication helpers can include credentials in failure output."""
    import json
    import subprocess
    import sys
    from security import admin_access_audit as audit

    def fail(namespace, owner):
        raise subprocess.CalledProcessError(
            1, ["kubectl"], output="PRIVATE_TOKEN", stderr="PRIVATE_TOKEN"
        )

    output = tmp_path / "report.json"
    monkeypatch.setattr(audit, "audit_namespace", fail)
    monkeypatch.setattr(
        sys, "argv", ["audit", "--namespace", "example", "--output", str(output)]
    )
    assert audit.main() == 1
    assert "PRIVATE_TOKEN" not in output.read_text() + capsys.readouterr().out
    assert json.loads(output.read_text())["namespaces"][0]["findings"] == [
        {"kind": "check-unavailable"}
    ]


def test_missing_rule_data_cannot_qualify_denied_access() -> None:
    """An empty API result is missing evidence, not proof of no privileges."""
    assert not assess_namespace("example", [], {"notebook": {}})["verified"]


def test_get_exec_and_proxy_connections_are_credential_paths() -> None:
    """GET-based connections can reach a backend without any workload write verb."""
    for resource in ("pods/exec", "services/proxy"):
        result = assess_namespace(
            "example",
            [],
            {
                "notebook": {
                    "resourceRules": [
                        {"apiGroups": [""], "resources": [resource], "verbs": ["get"]}
                    ]
                }
            },
        )
        assert not result["verified"]


def test_audit_reads_bindings_and_rules_through_the_shared_kubectl_owner(
    monkeypatch, tmp_path, capsys
) -> None:
    """Send each identity's rules review on stdin, and treat empty output as unavailable."""
    import json
    import subprocess
    import sys

    from common.io import kubectl
    from security import admin_access_audit as audit

    calls = []
    answers = iter(['{"items": []}', '{"status": {"resourceRules": []}}', ""])

    def run_text_command(args, *, input_text=None, timeout=None):
        calls.append((args, input_text))
        return subprocess.CompletedProcess(args, 0, next(answers), "")

    monkeypatch.setattr(kubectl, "run_text_command", run_text_command)
    output = tmp_path / "report.json"
    monkeypatch.setattr(
        sys, "argv", ["audit", "--namespace", "example", "--output", str(output)]
    )
    audit.main()
    capsys.readouterr()
    base = ["kubectl", "--request-timeout=20s", "-n", "example"]
    identity = "system:serviceaccount:example:default"
    assert calls == [
        ([*base, "get", "rolebindings", "-o", "json"], None),
        (
            [*base, "--as", identity, "create", "--validate=false", "-f", "-", "-o", "json"],
            json.dumps(
                {
                    "apiVersion": "authorization.k8s.io/v1",
                    "kind": "SelfSubjectRulesReview",
                    "spec": {"namespace": "example"},
                }
            ),
        ),
    ]

    assert audit.main() == 1  # The third answer, for this run's bindings, is empty.
    assert json.loads(output.read_text())["namespaces"][0]["findings"] == [
        {"kind": "check-unavailable"}
    ]
