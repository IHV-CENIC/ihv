"""Apply each live object whose only change is the failure runtime digest.

Usage: python3 apply_runtime_pin.py NEW_DIGEST_REFERENCE FILE... [--apply]

For each CronJob, Deployment, or StatefulSet document that names the new reference, run
``kubectl diff`` on that document alone. Changed lines other than the runtime image and the
``generation`` counter hold the object for review. Without ``--apply`` the script only reports.
A Job runs once, so it takes the pin at its next submission and is skipped. A document with a
template placeholder is skipped.
"""

from __future__ import annotations

import subprocess
import sys

import yaml

LASTING_KINDS = {"CronJob", "Deployment", "StatefulSet"}
RUNTIME = "ihv-failure-runtime@sha256:"


def changed_lines(diff: str) -> list[str]:
    lines = []
    for line in diff.splitlines():
        if line.startswith(("+++", "---")) or not line.startswith(("+", "-")):
            continue
        body = line[1:].strip()
        if body.startswith("generation:"):
            continue
        lines.append(line)
    return lines


def main(argv: list[str]) -> int:
    apply = "--apply" in argv
    args = [arg for arg in argv if arg != "--apply"]
    new, files = args[0], args[1:]
    held = 0
    for path in files:
        text = open(path, encoding="utf-8").read()
        for doc in yaml.safe_load_all(text):
            if not isinstance(doc, dict) or new not in yaml.safe_dump(doc):
                continue
            kind = doc.get("kind")
            name = doc.get("metadata", {}).get("name", "")
            namespace = doc.get("metadata", {}).get("namespace")
            label = f"{path}: {kind} {namespace}/{name}"
            if kind not in LASTING_KINDS:
                print(f"SKIP one-off {label}")
                continue
            if "__" in name or namespace is None:
                print(f"SKIP template {label}")
                continue
            body = yaml.safe_dump(doc)
            result = subprocess.run(
                ["kubectl", "diff", "-f", "-"], input=body, capture_output=True, text=True
            )
            if result.returncode not in (0, 1):
                held += 1
                print(f"HOLD diff error {label}: {result.stderr.strip()[:300]}")
                continue
            lines = changed_lines(result.stdout)
            other = [line for line in lines if RUNTIME not in line]
            if not lines:
                print(f"SAME {label}")
                continue
            if other:
                held += 1
                print(f"HOLD {label}: {len(other)} other changed lines")
                for line in other[:12]:
                    print(f"    {line}")
                continue
            if not apply:
                print(f"READY {label}: {len(lines)} image lines")
                continue
            applied = subprocess.run(
                ["kubectl", "apply", "-f", "-"], input=body, capture_output=True, text=True
            )
            status = "APPLIED" if applied.returncode == 0 else "APPLY FAILED"
            out = (applied.stdout or applied.stderr).strip()
            print(f"{status} {label}: {out}")
            held += applied.returncode != 0
    return 1 if held else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
