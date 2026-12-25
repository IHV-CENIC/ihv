"""Store each unchanged pre-upload reconcile report once across the run folders.

Each reconcile run fetches the Dagster reports into its own stamped folder below
``<work dir>/reports``. A report often stays the same for weeks, and a full copy per night
filled the archive drive with repeats. A fetched report with the same bytes as the copy of the
last run that holds it becomes a hard link to that copy. Each run folder keeps its full file
list and its paths, and the bytes are stored once.

The CLI compacts the folders of earlier runs in two steps. ``plan`` lists each later copy of a
fetched report with the same bytes as an earlier copy, writes the list, and prints its SHA-256
sum. ``apply`` takes that sum, checks each entry again, and replaces the copy with a hard link
to the kept copy. No path and no distinct report goes away. Apply gives each result when it is
known and stops at the first entry that fails a check.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from dataclasses import asdict, dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys

from common.values.time_helpers import utc_now_iso
from storage.scripts.preupload.local_files import same_file_contents

FETCHED_REPORTS = (
    "sorting-copy-report.json",
    "sorted-media-mismatch-apply-report.json",
)
PLAN_KIND = "preupload-report-history-plan"
_RUN_FOLDER = re.compile(r"^\d{8}T\d{6}Z$")


def _earlier_copy(path: Path) -> Path | None:
    """Return the same report in the latest earlier run folder that holds it."""

    run_dir = path.parent
    earlier_runs = sorted(
        (
            folder
            for folder in run_dir.parent.iterdir()
            if _RUN_FOLDER.match(folder.name) and folder.name < run_dir.name
        ),
        reverse=True,
    )
    for folder in earlier_runs:
        candidate = folder / path.name
        if candidate.is_file() and not candidate.is_symlink():
            return candidate
    return None


def link_to_identical(path: Path, kept: Path) -> None:
    """Replace ``path`` with a hard link to ``kept`` in one rename.

    Args:
        path: A file with the same bytes as ``kept``.
        kept: The copy that stays.

    Raises:
        OSError: The link or the rename failed. ``path`` is then unchanged.
    """

    temporary = path.with_name(f".{path.name}.link")
    os.link(kept, temporary)
    try:
        os.replace(temporary, path)
    except OSError:
        temporary.unlink(missing_ok=True)
        raise


def share_unchanged_report(path: Path) -> Path | None:
    """Make a fetched report a hard link to the last earlier copy with the same bytes.

    Args:
        path: A report in a stamped run folder below the reports folder.

    Returns:
        The earlier copy that ``path`` now shares, or ``None`` when ``path`` keeps its own
        bytes: no earlier copy, other bytes, or a failed link.
    """

    earlier = _earlier_copy(path)
    if earlier is None or not same_file_contents(path, earlier):
        return None
    try:
        if not os.path.samefile(path, earlier):
            link_to_identical(path, earlier)
    except OSError as exc:
        print(f"WARNING: kept a full copy of {path}: {exc}", file=sys.stderr)
        return None
    return earlier


@dataclass(frozen=True)
class Entry:
    """One later copy that apply replaces with a hard link.

    Attributes:
        path: The copy, as ``<run>/<report>`` below the reports folder.
        kept: The earliest copy with the same bytes, in the same form.
        size: Size of both copies in bytes.
        sha256: SHA-256 sum of both copies.
        mtime_ns: Modification time of the copy when the plan was made.
        inode: Inode of the copy when the plan was made.
        kept_inode: Inode of the kept copy when the plan was made.
    """

    path: str
    kept: str
    size: int
    sha256: str
    mtime_ns: int
    inode: int
    kept_inode: int


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def plan_entries(reports_root: Path) -> list[Entry]:
    """List each later copy of a fetched report with the bytes of an earlier copy.

    Args:
        reports_root: The ``reports`` folder of the reconcile work folder.

    Returns:
        The entries in run order. A copy that already shares the inode of its kept copy is
        not listed.
    """

    kept: dict[tuple[str, int, str], tuple[str, int]] = {}
    entries: list[Entry] = []
    runs = sorted(f for f in reports_root.iterdir() if _RUN_FOLDER.match(f.name))
    for run in runs:
        for name in FETCHED_REPORTS:
            path = run / name
            info = _regular(path)
            if info is None:
                continue
            key = (name, info.st_size, _sha256(path))
            relative = f"{run.name}/{name}"
            if key not in kept:
                kept[key] = (relative, info.st_ino)
                continue
            kept_path, kept_inode = kept[key]
            if info.st_ino == kept_inode:
                continue
            entries.append(
                Entry(
                    path=relative,
                    kept=kept_path,
                    size=info.st_size,
                    sha256=key[2],
                    mtime_ns=info.st_mtime_ns,
                    inode=info.st_ino,
                    kept_inode=kept_inode,
                )
            )
    return entries


def write_plan(reports_root: Path, out: Path) -> str:
    """Write the plan of ``reports_root`` to ``out`` and return the SHA-256 sum of the file."""

    entries = plan_entries(reports_root)
    plan = {
        "kind": PLAN_KIND,
        "reports_root": str(reports_root),
        "created": utc_now_iso(),
        "count": len(entries),
        "bytes": sum(entry.size for entry in entries),
        "entries": [asdict(entry) for entry in entries],
    }
    data = (json.dumps(plan, indent=2, sort_keys=True) + "\n").encode()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


class PlanRefused(Exception):
    """A plan file that apply refuses: not approved, not a plan, or of another folder."""


def read_plan(reports_root: Path, plan_file: Path, approve: str) -> list[Entry]:
    """Return the entries of an approved plan of ``reports_root``.

    Raises:
        PlanRefused: The sum is not ``approve``, the file is not a plan, or it is the plan of
            another reports folder.
    """

    data = plan_file.read_bytes()
    if hashlib.sha256(data).hexdigest() != approve:
        raise PlanRefused(
            f"--approve is not the SHA-256 sum of {plan_file}. Read the plan, get our "
            "approval, and pass the sum that the plan step printed."
        )
    plan = json.loads(data)
    if not isinstance(plan, dict) or plan.get("kind") != PLAN_KIND:
        raise PlanRefused(f"{plan_file} is not a plan of this command.")
    if Path(plan["reports_root"]) != reports_root:
        raise PlanRefused(f"{plan_file} is a plan of {plan['reports_root']}.")
    return [Entry(**row) for row in plan["entries"]]


def _report_path(reports_root: Path, relative: str) -> Path | None:
    """Return ``reports_root/<run>/<report>`` for a well-formed path, else ``None``."""

    parts = relative.split("/")
    if len(parts) != 2 or not _RUN_FOLDER.match(parts[0]):
        return None
    if parts[1] not in FETCHED_REPORTS:
        return None
    return reports_root / parts[0] / parts[1]


def _regular(path: Path) -> os.stat_result | None:
    try:
        info = path.lstat()
    except OSError:
        return None
    return info if stat.S_ISREG(info.st_mode) else None


def check_entry(reports_root: Path, entry: Entry) -> str | None:
    """Check one entry again just before its link.

    Returns:
        ``None`` when the copy and the kept copy still match the plan and each other, or the
        failed check.
    """

    path = _report_path(reports_root, entry.path)
    kept = _report_path(reports_root, entry.kept)
    if path is None or kept is None or path == kept:
        return "not a report path of this folder"
    info = _regular(path)
    if info is None or (info.st_size, info.st_mtime_ns, info.st_ino) != (
        entry.size,
        entry.mtime_ns,
        entry.inode,
    ):
        return "the copy changed after the plan"
    kept_info = _regular(kept)
    if kept_info is None or (kept_info.st_size, kept_info.st_ino) != (
        entry.size,
        entry.kept_inode,
    ):
        return "the kept copy changed after the plan"
    if not same_file_contents(path, kept):
        return "the bytes differ from the kept copy"
    last = _regular(path)
    if last is None or (last.st_size, last.st_mtime_ns, last.st_ino) != (
        entry.size,
        entry.mtime_ns,
        entry.inode,
    ):
        return "the copy changed during the check"
    return None


def apply_plan(reports_root: Path, entries: Sequence[Entry]) -> int:
    """Replace each planned copy with a hard link, and stop at the first failure.

    Returns:
        ``0`` when every entry is linked, else ``1``.
    """

    linked = linked_bytes = 0
    stopped = False
    for entry in entries:
        if stopped:
            print(f"not reached {entry.path}", flush=True)
            continue
        failure = check_entry(reports_root, entry)
        if failure is None:
            path = reports_root / entry.path
            kept = reports_root / entry.kept
            try:
                link_to_identical(path, kept)
                if not os.path.samefile(path, kept):
                    failure = "the link does not share the kept copy"
            except OSError as exc:
                failure = f"failed: {exc}"
        if failure is not None:
            print(f"skipped {entry.path}: {failure}", flush=True)
            stopped = True
            continue
        linked += 1
        linked_bytes += entry.size
        print(f"linked {entry.path} -> {entry.kept} ({entry.size} bytes)", flush=True)
    print(f"Linked {linked} of {len(entries)} copies, {linked_bytes} bytes.")
    return 1 if stopped else 0


def main(argv: Sequence[str] | None = None) -> int:
    """Plan or apply the compaction of the reconcile report folders.

    Returns:
        ``0`` on success, ``1`` when apply stopped at an entry, or ``2`` for a refused plan.
    """

    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    plan = commands.add_parser("plan", help="List the later copies of each unchanged report.")
    plan.add_argument("--reports-root", type=Path, required=True)
    plan.add_argument("--out", type=Path, required=True)
    apply = commands.add_parser("apply", help="Link the copies of an approved plan.")
    apply.add_argument("--reports-root", type=Path, required=True)
    apply.add_argument("--plan", type=Path, required=True)
    apply.add_argument("--approve", required=True, help="SHA-256 sum that plan printed.")
    args = parser.parse_args(argv)
    reports_root = args.reports_root.expanduser()
    if args.command == "plan":
        digest = write_plan(reports_root, args.out)
        saved = json.loads(args.out.read_text(encoding="utf-8"))
        print(f"{saved['count']} copies, {saved['bytes']} bytes, in {args.out}")
        print(f"sha256: {digest}")
        return 0
    try:
        entries = read_plan(reports_root, args.plan, args.approve)
    except PlanRefused as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    return apply_plan(reports_root, entries)


__all__ = [
    "FETCHED_REPORTS",
    "Entry",
    "PlanRefused",
    "apply_plan",
    "check_entry",
    "link_to_identical",
    "plan_entries",
    "read_plan",
    "share_unchanged_report",
    "write_plan",
]


if __name__ == "__main__":
    raise SystemExit(main())
