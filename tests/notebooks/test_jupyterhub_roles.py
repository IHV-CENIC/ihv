"""Keep the chart's service roles when the JupyterHub values add a role."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def test_values_add_roles_without_replacing_the_idle_culler_role() -> None:
    """Roles go under hub.loadRoles. A load_roles value in hub.config replaces the role list.

    The chart puts the jupyterhub-idle-culler role in c.JupyterHub.load_roles. A value at
    hub.config.JupyterHub.load_roles replaces that list, so the culler gets HTTP 403 for the
    user list and culls no idle server.
    """
    values = yaml.safe_load((ROOT / "notebooks/k8s/config.yaml").read_text())
    assert values["cull"]["enabled"] is True
    assert "load_roles" not in values["hub"]["config"]["JupyterHub"]
