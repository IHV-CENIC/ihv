"""Diff or apply only the CronJobs whose node lists gained Fullerton GPU 05 and GPU 06.

Usage: cronjob_node_apply.py diff|apply OUTDIR

diff: runs `kubectl diff` on each CronJob document of the registry targets that uses the
monitoring, core-services, or map-tls-health profile. It saves each diff and prints a
summary: whether the change is only the two added hosts.
apply: applies each CronJob whose saved diff was clean, with the same client-side apply
that created it. It prints names and results only.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path("/Users/joeording/ihv-cenic/ihv")
PROFILES = ("monitoring", "core-services", "map-tls-health")
HOSTS = ("nautilus-it-gpu05.fullerton.edu", "nautilus-it-gpu06.fullerton.edu")
KUBECTL = ["kubectl", "--context", "nautilus"]
MARKER = re.compile(r"node-exclusions(?:-csv|-toml)?: (" + "|".join(PROFILES) + r")\b")


def cronjob_docs() -> list[tuple[str, str, str, str]]:
    """Return (file, namespace, name, raw text) for each CronJob that uses the profiles."""
    registry = json.loads((ROOT / "k8s/config/cluster-node-exclusions.json").read_text())
    found = []
    for target in registry["targets"]:
        text = (ROOT / target).read_text()
        for raw in re.split(r"(?m)^---[ \t]*\n", text):
            if not MARKER.search(raw):
                continue
            doc = yaml.safe_load(raw)
            if not isinstance(doc, dict) or doc.get("kind") != "CronJob":
                continue
            namespace = doc["metadata"].get("namespace")
            if not namespace:
                sys.exit(f"{target}: CronJob {doc['metadata']['name']} has no namespace")
            found.append((target, namespace, doc["metadata"]["name"], raw))
    return found


def clean(diff: str) -> bool:
    """Accept a diff whose only changes are the two hosts and the generation."""
    for line in diff.splitlines():
        if not line or line.startswith(("+++", "---", "diff ")) or line[0] not in "+-":
            continue
        body = line[1:].strip()
        if line[0] == "+" and body.lstrip("- ").strip() in HOSTS:
            continue
        if body.startswith("generation:"):
            continue
        return False
    return True


def main() -> None:
    """Run the diff or apply mode."""
    mode, outdir = sys.argv[1], Path(sys.argv[2])
    outdir.mkdir(parents=True, exist_ok=True)
    docs = cronjob_docs()
    print(f"{len(docs)} CronJobs")
    for target, namespace, name, raw in docs:
        key = f"{namespace}__{name}"
        if mode == "diff":
            live = subprocess.run(
                [*KUBECTL, "-n", namespace, "get", "cronjob", name, "-o", "json"],
                capture_output=True,
                text=True,
            )
            if live.returncode:
                print(f"MISSING {namespace}/{name} ({target})")
                continue
            notes = json.loads(live.stdout)["metadata"].get("annotations", {})
            client = "kubectl.kubernetes.io/last-applied-configuration" in notes
            result = subprocess.run(
                [*KUBECTL, "-n", namespace, "diff", "-f", "-"],
                input=raw,
                capture_output=True,
                text=True,
            )
            (outdir / f"{key}.diff").write_text(result.stdout + result.stderr)
            added = sum(
                1
                for line in result.stdout.splitlines()
                if line.startswith("+") and line[1:].strip().lstrip("- ") in HOSTS
            )
            ok = result.returncode in (0, 1) and clean(result.stdout)
            status = "CLEAN" if ok else "OTHER"
            (outdir / f"{key}.status").write_text(status)
            print(
                f"{status} {namespace}/{name} hosts+={added}",
                f"client_apply={client} rc={result.returncode}",
            )
        elif mode == "apply":
            status_file = outdir / f"{key}.status"
            if not status_file.exists() or status_file.read_text() != "CLEAN":
                print(f"SKIP {namespace}/{name}")
                continue
            result = subprocess.run(
                [*KUBECTL, "-n", namespace, "apply", "-f", "-"],
                input=raw,
                capture_output=True,
                text=True,
            )
            (outdir / f"{key}.apply.log").write_text(result.stdout + result.stderr)
            print(f"rc={result.returncode} {result.stdout.strip()}")
        else:
            sys.exit(f"unknown mode {mode}")


if __name__ == "__main__":
    main()
