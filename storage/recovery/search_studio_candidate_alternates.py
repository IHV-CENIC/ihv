#!/usr/bin/env python3
"""Find alternate Mac Studio copies of unresolved audited S3 candidates."""

from __future__ import annotations

import argparse
import csv
import json
import shlex
import subprocess
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path


REMOTE_PROGRAM = (
    "\nimport csv\nimport json\nimport os\nimport sys\nfrom collections import defaultdict"
    '\n\nROOTS = [\n    ("external_ihv", "/Volumes/ihv-studio-ext/IHV"),\n    ("external_u'
    'pload", "/Volumes/ihv-studio-ext/IHV-UPLOAD"),\n    ("nvme_upload", "/Volumes/ihv-cen'
    'ic-nvme/IHV-UPLOAD"),\n    ("external_preupload_quarantine", "/Volumes/ihv-studio-ext'
    '/IHV-UPLOAD-QUARANTINE"),\n    ("external_bisync_quarantine", "/Volumes/ihv-studio-ex'
    't/IHV-UPLOAD-BISYNC-QUARANTINE"),\n    ("external_backup_quarantine", "/Volumes/ihv-s'
    'tudio-ext/.backup-quarantine-IHV-UPLOAD-20260728T001455Z"),\n    ("nvme_bisync_bootst'
    'rap", "/Volumes/ihv-cenic-nvme/.ihv-upload-bisync-bootstrap"),\n    ("external_i360st'
    'udio", "/Volumes/ihv-studio-ext/i360studio"),\n    ("nvme_i360studio", "/Volumes/ihv-'
    'cenic-nvme/i360studio"),\n]\nOUTPUT_FIELDS = [\n    "deleted_at_utc",\n    "key",\n  '
    '  "size",\n    "etag",\n    "prior_version_id",\n    "alternate_match_count",\n    "a'
    'lternate_matches_json",\n    "classification",\n]\nMAX_MATCHES = 8\n\nrows = list(csv'
    ".DictReader(sys.stdin))\nwanted = defaultdict(list)\nwanted_names = set()\nfor index,"
    ' row in enumerate(rows):\n    basename = row["key"].rsplit("/", 1)[-1]\n    fingerpri'
    'nt = (basename, int(row["size"]))\n    wanted[fingerprint].append(index)\n    wanted_'
    "names.add(basename)\n\nmatches = [[] for unused in rows]\nfor label, root in ROOTS:\n"
    '    if not os.path.isdir(root):\n        print("alternate-scan root=%s status=missing'
    '" % label, file=sys.stderr, flush=True)\n        continue\n    file_names_seen = 0\n '
    "   candidate_names_seen = 0\n    matches_added = 0\n    for directory, directory_name"
    "s, file_names in os.walk(root, followlinks=False):\n        directory_names[:] = [\n "
    "           name\n            for name in directory_names\n            if name not in "
    '{".Spotlight-V100", ".fseventsd", ".Trashes", ".TemporaryItems"}\n        ]\n        '
    "file_names_seen += len(file_names)\n        for name in file_names:\n            if n"
    "ame not in wanted_names:\n                continue\n            candidate_names_seen "
    "+= 1\n            path = os.path.join(directory, name)\n            try:\n           "
    "     size = os.path.getsize(path)\n            except OSError:\n                conti"
    "nue\n            indices = wanted.get((name, size)) or []\n            if not indices"
    ":\n                continue\n            relative = os.path.relpath(path, root)\n    "
    '        match = {"root": label, "relative_path": relative, "size": size}\n           '
    " for index in indices:\n                if len(matches[index]) >= MAX_MATCHES:\n     "
    "               continue\n                if match not in matches[index]:\n           "
    "         matches[index].append(match)\n                    matches_added += 1\n    pr"
    'int(\n        "alternate-scan root=%s files=%d candidate_names=%d matches_added=%d"\n'
    "        % (label, file_names_seen, candidate_names_seen, matches_added),\n        fil"
    "e=sys.stderr,\n        flush=True,\n    )\n\nwriter = csv.DictWriter(sys.stdout, fiel"
    'dnames=OUTPUT_FIELDS, lineterminator="\\n")\nwriter.writeheader()\nfor row, found in '
    'zip(rows, matches):\n    writer.writerow(\n        {\n            "deleted_at_utc": r'
    'ow["deleted_at_utc"],\n            "key": row["key"],\n            "size": row["size"'
    '],\n            "etag": row["etag"],\n            "prior_version_id": row["prior_vers'
    'ion_id"],\n            "alternate_match_count": len(found),\n            "alternate_m'
    'atches_json": json.dumps(found, separators=(",", ":")),\n            "classification"'
    ': "basename_and_size_match" if found else "no_alternate_match",\n        }\n    )\nsy'
    "s.stdout.flush()\n"
)


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidates", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--summary", type=Path, required=True)
    parser.add_argument("--host", required=True)
    parser.add_argument("--identity", type=Path, required=True)
    return parser.parse_args()


def main() -> int:
    """Run the remote alternate-path scan and summarize matches locally."""

    args = parse_args()
    temporary = args.output.with_suffix(args.output.suffix + ".tmp")
    command = [
        "ssh",
        "-i",
        str(args.identity),
        "-o",
        "IdentitiesOnly=yes",
        "-o",
        "BatchMode=yes",
        "-o",
        "ConnectTimeout=8",
        args.host,
        f"python3 -c {shlex.quote(REMOTE_PROGRAM)}",
    ]
    with args.candidates.open("rb") as source, temporary.open("wb") as destination:
        completed = subprocess.run(
            command,
            stdin=source,
            stdout=destination,
            stderr=None,
            check=False,
        )
    if completed.returncode != 0:
        temporary.unlink(missing_ok=True)
        return completed.returncode
    temporary.replace(args.output)

    counts: Counter[str] = Counter()
    sizes: Counter[str] = Counter()
    top_counts: dict[str, Counter[str]] = {}
    root_match_counts: Counter[str] = Counter()
    with args.output.open(newline="", encoding="utf-8") as source:
        for row in csv.DictReader(source):
            classification = row["classification"]
            size = int(row["size"])
            counts[classification] += 1
            sizes[classification] += size
            top = row["key"][len("IHV_UPLOAD/") :].split("/", 1)[0]
            top_counts.setdefault(top, Counter())[classification] += 1
            for match in json.loads(row["alternate_matches_json"]):
                root_match_counts[str(match["root"])] += 1
    summary = {
        "generated_at": datetime.now(UTC).isoformat(),
        "host": args.host,
        "candidate_source": str(args.candidates),
        "comparison_report": str(args.output),
        "candidate_count": sum(counts.values()),
        "candidate_bytes": sum(sizes.values()),
        "status_counts": dict(sorted(counts.items())),
        "status_bytes": dict(sorted(sizes.items())),
        "top_level_status_counts": {
            key: dict(sorted(value.items())) for key, value in sorted(top_counts.items())
        },
        "root_match_counts": dict(sorted(root_match_counts.items())),
        ("match_note"): (
            "Matches use exact basename and byte size; content verification is separate."
        ),
    }
    temporary_summary = args.summary.with_suffix(args.summary.suffix + ".tmp")
    temporary_summary.write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    temporary_summary.replace(args.summary)
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
