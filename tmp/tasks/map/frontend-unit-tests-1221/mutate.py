"""Break each component in one place, run its tests, and report which breaks they catch.

Usage: python3 mutate.py MUTATIONS_JSON (run from map/frontend). Each entry is
{"file", "old", "new", "test", "name"}. The script restores each file after its run, and
refuses an entry whose old text does not occur exactly once.
"""

import json
import subprocess
import sys
from pathlib import Path


def main():
    entries = json.loads(Path(sys.argv[1]).read_text())
    results = []
    for entry in entries:
        path = Path(entry["file"])
        original = path.read_text()
        if original.count(entry["old"]) != 1:
            results.append({**entry, "result": "old text not found once"})
            continue
        try:
            path.write_text(original.replace(entry["old"], entry["new"]))
            run = subprocess.run(
                ["npx", "vitest", "run", entry["test"]],
                capture_output=True,
                text=True,
                timeout=300,
            )
            caught = run.returncode != 0
        finally:
            path.write_text(original)
        results.append({**entry, "result": "caught" if caught else "NOT CAUGHT"})
        print(
            "%-11s %-26s %s"
            % (results[-1]["result"], Path(entry["file"]).stem, entry["name"]),
            flush=True,
        )
    json.dump(results, sys.stdout if len(sys.argv) < 3 else open(sys.argv[2], "w"), indent=2)


if __name__ == "__main__":
    main()
