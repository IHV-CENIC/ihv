"""Audit production bindings and interactive identities without reading Secrets.

This report proves only the selected namespace bindings and effective service-account rules.
It does not enumerate NRP group membership or prove application account policy.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
from typing import Any

from common.io import kubectl
from common.io.json_helpers import write_json

OWNER = "http://cilogon.org/serverE/users/415358"
NAMESPACES = ("ihv-cenic", "nrp-thingsboard", "ihv-cenic-coder")
WRITE_VERBS = {
    "*",
    "create",
    "update",
    "patch",
    "delete",
    "deletecollection",
    "impersonate",
    "bind",
    "escalate",
}
SELF_REVIEWS = {"selfsubjectaccessreviews", "selfsubjectrulesreviews", "selfsubjectreviews"}


def assess_namespace(
    namespace: str,
    bindings: list[dict[str, Any]],
    identities: dict[str, dict[str, Any]],
    owner: str = OWNER,
) -> dict[str, Any]:
    """Review external grants and effective credentials in ordinary notebook identities.

    Args:
        namespace: Namespace inspected by the caller.
        bindings: RoleBinding objects, with metadata, subjects and role references only.
        identities: SelfSubjectRulesReview status for each interactive service account.
        owner: A known project operator's Kubernetes user identity.

    Returns:
        Credential-free findings and a closed-scope verification verdict. Incomplete rules
        never qualify as proof of denied access.
    """
    findings: list[dict[str, Any]] = []
    namespace_bindings: list[dict[str, Any]] = []
    for binding in bindings:
        for subject in binding.get("subjects", []):
            if subject["kind"] == "ServiceAccount":
                continue
            if subject["kind"] == "User" and subject["name"] == owner:
                continue
            if subject["kind"] == "Group" and subject["name"] in {
                f"oidcgroup:{namespace}",
                f"oidcgroup:{namespace}:admin",
            }:
                namespace_bindings.append(
                    {
                        "binding": binding["metadata"]["name"],
                        "group": subject["name"],
                        "role": binding["roleRef"]["name"],
                    }
                )
                continue
            findings.append(
                {
                    "kind": "external-binding-review",
                    "binding": binding["metadata"]["name"],
                    "subject": {"kind": subject["kind"], "name": subject["name"]},
                    "role": binding["roleRef"]["name"],
                }
            )
    for identity, status in identities.items():
        if (
            "resourceRules" not in status
            or status.get("incomplete")
            or status.get("evaluationError")
        ):
            findings.append({"kind": "incomplete-permissions", "identity": identity})
        for rule in status.get("resourceRules", []):
            resources, verbs = set(rule["resources"]), set(rule["verbs"])
            secret_access = resources & {"*", "secrets"} and verbs & {
                "*",
                "get",
                "list",
                "watch",
                "create",
                "patch",
                "update",
            }
            self_review = resources <= SELF_REVIEWS and set(rule["apiGroups"]) <= {
                "authorization.k8s.io",
                "authentication.k8s.io",
            }
            workload_access = bool(verbs & WRITE_VERBS) and not self_review
            connection_access = bool(
                resources
                & {
                    "pods/exec",
                    "pods/attach",
                    "pods/portforward",
                    "pods/proxy",
                    "services/proxy",
                    "nodes/proxy",
                }
                and verbs & {"*", "get", "create"}
            )
            if secret_access or workload_access or connection_access:
                findings.append(
                    {"kind": "interactive-privilege", "identity": identity, "rule": rule}
                )
    return {
        "namespace": namespace,
        "verified": not findings,
        "findings": findings,
        "namespace_bindings": namespace_bindings,
    }


def audit_namespace(namespace: str, owner: str) -> dict[str, Any]:
    """Read bindings and effective rules for the namespace's interactive identities.

    It reads Kubernetes metadata and authorization results, never Secret objects. Empty
    kubectl output raises ``KeyError``, the same as a response without the expected field.
    """
    bindings = (
        kubectl.run_json(
            "get", "rolebindings", "-o", "json", namespace=namespace, request_timeout=20
        )
        or {}
    )["items"]
    names = ["default"]
    if namespace == "ihv-cenic":
        names.append("nerfstudio-notebook")
    identities = {}
    for name in names:
        identity = f"system:serviceaccount:{namespace}:{name}"
        payload = {
            "apiVersion": "authorization.k8s.io/v1",
            "kind": "SelfSubjectRulesReview",
            "spec": {"namespace": namespace},
        }
        identities[identity] = (
            kubectl.run_json(
                "--as",
                identity,
                "create",
                "--validate=false",
                "-f",
                "-",
                "-o",
                "json",
                namespace=namespace,
                request_timeout=20,
                body=payload,
            )
            or {}
        )["status"]
    return assess_namespace(namespace, bindings, identities, owner)


def main() -> int:
    """Write a credential-free report and fail if any selected check remains open."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--namespace", action="append", help="Repeat to replace the project defaults"
    )
    parser.add_argument(
        "--owner", default=OWNER, help="The approved operator's exact Kubernetes user ID"
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    results = []
    for namespace in args.namespace or NAMESPACES:
        try:
            result = audit_namespace(namespace, args.owner)
        except (subprocess.CalledProcessError, json.JSONDecodeError, KeyError):
            # Do not persist command output: authentication helpers can include credentials.
            result = {
                "namespace": namespace,
                "verified": False,
                "findings": [{"kind": "check-unavailable"}],
            }
        results.append(result)
    report = {"verified": all(result["verified"] for result in results), "namespaces": results}
    write_json(args.output, report)
    print(f"{'PASS' if report['verified'] else 'OPEN'}: {args.output}")
    return 0 if report["verified"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
