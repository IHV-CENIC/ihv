"""Use image-owned Python scripts in a pinned JupyterHub chart."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import sys


SCRIPTS = Path(__file__).parents[1] / "hub_chart_scripts"
FILES = ("jupyterhub_config", "z2jh")

CONFIG_VOLUME = """        - name: config
          configMap:
            name: {{ include "jupyterhub.hub.fullname" . }}
"""
CHART_FILES = '  {{- (.Files.Glob "files/hub/*").AsConfig | nindent 2 }}\n'
INIT_CONTAINERS = """      {{- with .Values.hub.initContainers }}
      initContainers:
        {{- . | toYaml | nindent 8 }}
      {{- end }}
"""


def prepare_chart(chart: Path, image: str) -> None:
    """Move the chart's two Python files out of the hub ConfigMap and into an image volume."""
    if not re.fullmatch(
        r"gitlab-registry\.nrp-nautilus\.io/ihv-cenic1/ihv/ihv-operations@sha256:[a-f0-9]{64}",
        image,
    ):
        raise ValueError("Use a digest-pinned operations image for JupyterHub scripts")

    commands: list[str] = []
    for name in FILES:
        content = (SCRIPTS / name).read_bytes()
        filename = f"{name}.py"
        if (chart / "files/hub" / filename).read_bytes() != content:
            raise ValueError(f"JupyterHub chart file changed: {filename}")
        checksum = hashlib.sha256(content).hexdigest()
        source = f"/opt/ihv/jupyterhub/{name}"
        commands.extend(
            (
                f"printf '%s\\n' '{checksum}  {source}' | sha256sum -c -",
                f"cp {source} /scripts/{filename}",
            )
        )

    resources = {"cpu": "50m", "memory": "64Mi", "ephemeral-storage": "16Mi"}
    installer = {
        "name": "install-chart-scripts",
        "image": image,
        "imagePullPolicy": "IfNotPresent",
        "command": ["sh", "-ec"],
        "args": ["\n".join(commands)],
        "securityContext": {
            "runAsNonRoot": True,
            "runAsUser": 1000,
            "runAsGroup": 1000,
            "readOnlyRootFilesystem": True,
            "allowPrivilegeEscalation": False,
            "capabilities": {"drop": ["ALL"]},
            "seccompProfile": {"type": "RuntimeDefault"},
        },
        "resources": {"requests": resources, "limits": resources},
        "volumeMounts": [{"name": "chart-scripts", "mountPath": "/scripts"}],
    }
    changes = {
        CONFIG_VOLUME: CONFIG_VOLUME
        + """        - name: chart-scripts
          emptyDir:
            sizeLimit: 1Mi
""",
        INIT_CONTAINERS: "      initContainers:\n"
        + f"        - {json.dumps(installer)}\n"
        + INIT_CONTAINERS.replace("      initContainers:\n", ""),
    }
    for name in FILES:
        mount = (
            f"            - mountPath: /usr/local/etc/jupyterhub/{name}.py\n"
            f"              subPath: {name}.py\n"
            "              name: config\n"
        )
        changes[mount] = mount.replace("name: config", "name: chart-scripts") + (
            "              readOnly: true\n"
        )

    deployment = chart / "templates/hub/deployment.yaml"
    configmap = chart / "templates/hub/configmap.yaml"
    text = deployment.read_text()
    config_text = configmap.read_text()
    for template, old in [(text, old) for old in changes] + [(config_text, CHART_FILES)]:
        if template.count(old) != 1:
            raise ValueError(
                f"Unexpected JupyterHub chart template near {old.splitlines()[0]}"
            )
    for old, new in changes.items():
        text = text.replace(old, new)
    deployment.write_text(text)
    configmap.write_text(config_text.replace(CHART_FILES, ""))


if __name__ == "__main__":
    prepare_chart(Path(sys.argv[1]), sys.argv[2])
