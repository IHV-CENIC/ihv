"""Prepare the pinned CVAT dependency templates for image-owned scripts."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import sys


SCRIPTS = Path(__file__).with_name("database_scripts")
REDIS_HEALTH = (
    "ping_liveness_local",
    "ping_liveness_local_and_master",
    "ping_liveness_master",
    "ping_readiness_local",
    "ping_readiness_local_and_master",
    "ping_readiness_master",
)
REDIS_GROUPS = (
    ("start-scripts", "scripts", "redis-start", ("start-master",)),
    ("health", "health", "redis-health", REDIS_HEALTH),
)
CLICKHOUSE_GROUPS = (("scripts", "scripts", "clickhouse", ("setup",)),)


def _install_scripts(
    template: Path,
    image: str,
    context: str,
    groups: tuple[tuple[str, str, str, tuple[str, ...]], ...],
) -> tuple[str, dict]:
    """Swap code volumes and assert that the chart renders the same source."""
    text = template.read_text()
    mounts = []
    instructions: list[str] = []
    for volume, suffix, group, script_names in groups:
        old = (
            f"        - name: {volume}\n"
            "          configMap:\n"
            f'            name: {{{{ printf "%s-{suffix}" (include "common.names.fullname" '
            f"{context}) }}}}\n"
            "            defaultMode: 0755\n"
        )
        if text.count(old) != 1:
            raise ValueError(f"Unexpected chart volume in {template}: {volume}")
        guard = [
            "{{- $scriptData := (include (print $.Template.BasePath "
            f'"/_{suffix}-configmap.yaml") '
            f"{context} | fromYaml).data }}}}\n"
        ]
        mount_path = f"/bootstrap/{volume}"
        mounts.append({"name": volume, "mountPath": mount_path})
        for name in script_names:
            checksum = hashlib.sha256((SCRIPTS / group / name).read_bytes()).hexdigest()
            guard.append(
                f'{{{{- if ne (index $scriptData "{name}.sh" | toString | sha256sum) '
                f'"{checksum}" '
                f'}}}}{{{{ fail "CVAT chart script changed: {name}.sh" }}}}{{{{- end }}}}\n'
            )
            source = f"/opt/ihv/cvat-database/{group}/{name}"
            target = f"{mount_path}/{name}.sh"
            instructions.extend(
                (
                    f"printf '%s\\n' '{checksum}  {source}' | sha256sum -c -",
                    f"cp {source} {target}",
                    f"chmod 0755 {target}",
                )
            )
        changed = (
            f"        - name: {volume}\n          emptyDir:\n            sizeLimit: 1Mi\n"
        )
        text = text.replace(old, "".join(guard) + changed)
    resources = {"cpu": "50m", "memory": "64Mi", "ephemeral-storage": "16Mi"}
    return text, {
        "name": "install-database-scripts",
        "image": image,
        "imagePullPolicy": "IfNotPresent",
        "command": ["sh", "-ec"],
        "args": ["\n".join(instructions)],
        "resources": {"requests": resources, "limits": resources},
        "securityContext": {
            "runAsNonRoot": True,
            "runAsUser": 1001,
            "runAsGroup": 1001,
            "readOnlyRootFilesystem": True,
            "allowPrivilegeEscalation": False,
            "capabilities": {"drop": ["ALL"]},
            "seccompProfile": {"type": "RuntimeDefault"},
        },
        "volumeMounts": mounts,
    }


def _hide_script_configmaps(templates: Path, suffixes: tuple[str, ...]) -> None:
    """Turn the chart's script ConfigMaps into partials that only `include` renders.

    Helm leaves a template whose name starts with an underscore out of the release. The script
    guard and the chart's checksum annotations still include it, so their values stay the same,
    but the release no longer creates a ConfigMap that holds code.
    """
    for path in templates.rglob("*.yaml"):
        text = path.read_text()
        changed = text
        for suffix in suffixes:
            changed = changed.replace(
                f'"/{suffix}-configmap.yaml"', f'"/_{suffix}-configmap.yaml"'
            )
        if changed != text:
            path.write_text(changed)
    for suffix in suffixes:
        (templates / f"{suffix}-configmap.yaml").rename(
            templates / f"_{suffix}-configmap.yaml"
        )


def prepare_database_scripts(chart: Path, image: str) -> dict:
    """Patch only the temporary chart and return its init-container values."""
    if not re.fullmatch(
        r"gitlab-registry\.nrp-nautilus\.io/ihv-cenic1/ihv/ihv-operations@sha256:[a-f0-9]{64}",
        image,
    ):
        raise ValueError("Use a digest-pinned operations image for CVAT database scripts")
    redis = chart / "charts/redis/templates/master/application.yaml"
    clickhouse = chart / "charts/clickhouse/templates/statefulset.yaml"
    redis_text, redis_install = _install_scripts(redis, image, ".", REDIS_GROUPS)
    clickhouse_text, clickhouse_install = _install_scripts(
        clickhouse, image, "$", CLICKHOUSE_GROUPS
    )
    hidden = (
        (redis.parents[1], tuple(group[1] for group in REDIS_GROUPS)),
        (clickhouse.parent, tuple(group[1] for group in CLICKHOUSE_GROUPS)),
    )
    for templates, suffixes in hidden:
        for suffix in suffixes:
            if not (templates / f"{suffix}-configmap.yaml").is_file():
                raise ValueError(f"Missing chart script ConfigMap in {templates}: {suffix}")
    redis.write_text(redis_text)
    clickhouse.write_text(clickhouse_text)
    for templates, suffixes in hidden:
        _hide_script_configmaps(templates, suffixes)
    return {
        "redis": {"master": {"initContainers": [redis_install]}},
        "clickhouse": {"initContainers": [clickhouse_install]},
    }


if __name__ == "__main__":
    print(json.dumps(prepare_database_scripts(Path(sys.argv[1]), sys.argv[2])))
