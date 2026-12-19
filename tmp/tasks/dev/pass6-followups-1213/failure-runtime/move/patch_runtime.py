"""Move live failure-runtime consumers with guarded JSON patches.

Usage: patch_runtime.py GROUP MODE OUT_DIR, where MODE is dry-run or apply.
Each patch tests the old image at every runtime container path before it replaces it, so a
changed object fails the whole patch. Each live object is saved before the patch.
"""

import json
import subprocess
import sys
from pathlib import Path

REPO = "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-failure-runtime@sha256:"
OLD = REPO + "498566ebfe28de288073530722d6a876c8048e9a7c77dbdaefe317b9afceec88"
NEW = REPO + "5774be45b628f307eb4b55f9689cfc448ecc8fa8fb93de02bc568f41c7d18628"
KUBECTL = "/opt/homebrew/opt/kubernetes-cli@1.35/bin/kubectl"
HERE = Path(__file__).parent


def runtime_ops(obj: dict, kind: str) -> list[dict]:
    """Return test and replace operations for each container that runs the old runtime."""
    if kind == "cronjob":
        base, spec = "/spec/jobTemplate/spec/template/spec", obj["spec"]["jobTemplate"]["spec"]
        spec = spec["template"]["spec"]
    else:
        base, spec = "/spec/template/spec", obj["spec"]["template"]["spec"]
    ops: list[dict] = []
    for field in ("initContainers", "containers"):
        for index, container in enumerate(spec.get(field) or []):
            image = container.get("image", "")
            if image.startswith(REPO):
                if image != OLD:
                    raise SystemExit(f"{obj['metadata']['name']}: unexpected runtime {image}")
                path = f"{base}/{field}/{index}/image"
                ops += [
                    {"op": "test", "path": path, "value": OLD},
                    {"op": "replace", "path": path, "value": NEW},
                ]
    return ops


def main() -> int:
    group, mode, out = sys.argv[1], sys.argv[2], Path(sys.argv[3])
    if mode not in ("dry-run", "apply"):
        raise SystemExit("MODE must be dry-run or apply")
    out.mkdir(parents=True, exist_ok=True)
    failures = 0
    for line in (HERE / "groups.txt").read_text().splitlines():
        g, ns, kind, name = line.split()
        if g != group:
            continue
        live = subprocess.run(
            [KUBECTL, "-n", ns, "get", kind, name, "-o", "json"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        (out / f"{name}.live-before.json").write_text(live)
        ops = runtime_ops(json.loads(live), kind)
        if not ops:
            print(f"{name}: no old runtime reference")
            failures += 1
            continue
        command = [
            KUBECTL,
            "-n",
            ns,
            "patch",
            kind,
            name,
            "--type=json",
            "-p",
            json.dumps(ops),
        ]
        if mode == "dry-run":
            command.append("--dry-run=server")
        result = subprocess.run(command, capture_output=True, text=True)
        print(
            f"{name}: {len(ops) // 2} paths, exit {result.returncode}: "
            f"{(result.stdout + result.stderr).strip()}"
        )
        failures += result.returncode != 0
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
