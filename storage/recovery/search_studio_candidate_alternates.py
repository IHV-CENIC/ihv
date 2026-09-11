#!/usr/bin/env python3
"""Find alternate Mac Studio copies of unresolved audited S3 candidates."""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from storage.recovery.remote_candidate_scan import (  # noqa: E402
    parse_candidate_scan_args,
    transfer_candidate_report,
)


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


def main() -> int:
    """Run the remote alternate-path scan and summarize matches locally."""

    args = parse_candidate_scan_args(__doc__)
    result = transfer_candidate_report(
        candidates=args.candidates,
        output=args.output,
        host=args.host,
        identity=args.identity,
        program=REMOTE_PROGRAM,
        capture_stderr=False,
    )
    if result != 0:
        return result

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
