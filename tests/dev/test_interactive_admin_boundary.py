"""Keep project admin credentials out of interactive notebook profiles."""

from pathlib import Path

import yaml

from tests.support.k8s_manifest_support import manifest_documents, manifest_resource

ROOT = Path(__file__).resolve().parents[2]
OWNER = "ordingj@sonoma.edu"


def test_hub_has_one_authoritative_project_admin() -> None:
    """Name the project admin only in the users list of the admin role.

    At each start, the hub sets the admin role to exactly that list. If a config section
    sets admin_users, the hub merges it into the role and logs a warning at each start.
    See notebooks/ADMIN.md.
    """
    hub = yaml.safe_load((ROOT / "notebooks/k8s/config.yaml").read_text())["hub"]
    sections = [name for name, traits in hub["config"].items() if "admin_users" in traits]
    assert sections == []
    admin = hub["loadRoles"]["admin"]
    assert admin["users"] == [OWNER]
    assert admin.get("groups", []) == []
    assert admin.get("services", []) == []


def test_interactive_profiles_do_not_receive_cluster_or_shared_provider_credentials() -> None:
    """Notebook users get application/data access rather than production credentials."""
    config = yaml.safe_load((ROOT / "notebooks/k8s/config.yaml").read_text())
    assert config["hub"]["config"]["KubeSpawner"]["automount_service_account_token"] is False
    for profile in config["singleuser"]["profileList"]:
        override = profile.get("kubespawner_override", {})
        assert not override.get("automount_service_account_token", False), profile[
            "display_name"
        ]
        assert not any("secret" in volume for volume in override.get("volumes", {}).values())
        assert "HF_TOKEN_FILE" not in override.get("environment", {})


def test_retired_notebook_service_account_cannot_regain_namespace_permissions() -> None:
    """Reapplying the old manifest must revoke its former Secret and Job access."""
    documents = manifest_documents(ROOT / "k8s/rbac/nerfstudio-notebook-access.yaml")
    assert all(document["metadata"]["namespace"] == "ihv-cenic" for document in documents)
    account = manifest_resource(documents, "ServiceAccount")
    assert account["automountServiceAccountToken"] is False
    assert all(
        not document.get("rules") for document in documents if document["kind"] == "Role"
    )


def test_project_owned_admin_binding_selects_only_the_project_owner() -> None:
    """The repository must not add another broad administrator group grant."""
    document = yaml.safe_load((ROOT / "k8s/rbac/ihv-cenic-admin-binding.yaml").read_text())
    assert document["subjects"] == [
        {
            "apiGroup": "rbac.authorization.k8s.io",
            "kind": "User",
            "name": "http://cilogon.org/serverE/users/415358",
        }
    ]
