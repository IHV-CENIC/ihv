"""Remove verified duplicate copies from the Mac Studio drives, one approved list at a time.

``pairs`` writes the pair list of two trees with the same layout: each file below the remove
root, its twin at the same path below the kept root, and the S3 key at the same path below an
S3 prefix. A pair list can also be written by hand, one tab-separated line per file:
``<copy to remove>\\t<kept copy>\\t<S3 key>``.

``plan`` checks each pair and writes the plan with its SHA-256 sum. A pair enters the plan
only when each of these holds:

- Both paths are regular files on different inodes, with the same size and SHA-256.
- The S3 listing has the key with the same size, and the same MD5 when S3 gives one.
- Each other file in the folder of the copy is in the plan too, so that no sidecar outlives
  its media. ``--partial-folders`` allows a partial folder.
- The copy is not in a mirrored ``IHV-UPLOAD`` tree, whose bisync carries a removal to the
  other drive. ``--mirror`` allows it.
- No report given with ``--report`` names the path of the copy below its tree.

Any other pair goes to the ``refused`` list of the plan with its reason. ``apply`` takes the
sum of the approved plan and holds the media-tree lock. For each entry it checks the size, the
modification time, and the inode of the plan, hashes both copies again, and reads S3 again.
Then it writes and flushes the ledger line and removes the copy. It stops at the first entry
that fails a check and copies the ledger to S3 at the end.
"""

from __future__ import annotations

import argparse
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
from typing import Any

from common.values.time_helpers import utc_now_iso
from storage.scripts.locks.local_operation_lock import DEFAULT_LOCK_FILE, hold_lock
from storage.scripts.removals import removal_ledger

PLAN_KIND = "mac-duplicate-removal-plan"
MIRROR_TREE = "IHV-UPLOAD"
# Finder and AppleDouble files are not media and never keep a folder from a whole removal.
JUNK_NAMES = (".DS_Store",)
JUNK_PREFIX = "._"

S3Listing = Mapping[str, tuple[int, str]]


def is_junk(name: str) -> bool:
    """Return whether a file name is Finder metadata rather than content."""

    return name in JUNK_NAMES or name.startswith(JUNK_PREFIX)


@dataclass(frozen=True)
class Pair:
    """A copy to remove, the copy that stays on the Mac, and the S3 key of the same bytes."""

    path: str
    kept: str
    s3_key: str


@dataclass(frozen=True)
class Entry:
    """One checked copy that apply removes.

    Attributes:
        path: Absolute path of the copy to remove.
        kept: Absolute path of the copy that stays.
        s3_key: Key in the bucket with the same bytes.
        size: Size in bytes.
        sha256: SHA-256 sum of both copies.
        md5: MD5 sum of both copies, to compare with S3.
        mtime_ns: Modification time of the copy when the plan was made.
        inode: Inode of the copy when the plan was made.
    """

    path: str
    kept: str
    s3_key: str
    size: int
    sha256: str
    md5: str
    mtime_ns: int
    inode: int


def read_pairs(text: str) -> list[Pair]:
    """Parse a pair list of tab-separated lines. Blank lines and ``#`` lines are skipped.

    Raises:
        ValueError: A line does not have three fields.
    """

    pairs = []
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        fields = line.split("\t")
        if len(fields) != 3 or not all(fields):
            raise ValueError(f"line {number} needs three tab-separated fields")
        pairs.append(Pair(*fields))
    return pairs


def same_layout_pairs(remove_root: Path, kept_root: Path, s3_prefix: str) -> list[Pair]:
    """Pair each file below ``remove_root`` with the same path below the kept root and S3."""

    pairs = []
    for folder, folders, names in os.walk(remove_root):
        folders.sort()
        for name in sorted(names):
            if is_junk(name):
                continue
            path = Path(folder) / name
            relative = path.relative_to(remove_root).as_posix()
            pairs.append(
                Pair(
                    str(path), str(kept_root / relative), f"{s3_prefix.strip('/')}/{relative}"
                )
            )
    return pairs


def hashes(path: Path) -> tuple[str, str]:
    """Return the SHA-256 and MD5 sums of a file from one read."""

    sha256 = hashlib.sha256()
    md5 = hashlib.md5(usedforsecurity=False)
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 << 20), b""):
            sha256.update(chunk)
            md5.update(chunk)
    return sha256.hexdigest(), md5.hexdigest()


def _regular(path: Path) -> os.stat_result | None:
    try:
        info = path.lstat()
    except OSError:
        return None
    return info if stat.S_ISREG(info.st_mode) else None


def list_s3(rclone: str, remote: str, prefixes: Iterable[str]) -> dict[str, tuple[int, str]]:
    """List the keys below each prefix with their size and MD5 (empty when S3 has none).

    Args:
        rclone: rclone executable.
        remote: rclone path of the bucket, such as ``:s3:ihv-cenic``.
        prefixes: Key prefixes to list.

    Raises:
        RuntimeError: A listing failed, so no check may rely on it.
    """

    listing: dict[str, tuple[int, str]] = {}
    for prefix in sorted(set(prefixes)):
        command = [
            rclone,
            "lsf",
            "-R",
            "--files-only",
            "--fast-list",
            "--format",
            "psh",
            "--hash",
            "MD5",
            "--separator",
            "\t",
            f"{remote.rstrip('/')}/{prefix}",
        ]
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            raise RuntimeError(
                f"rclone lsf of {prefix} failed: {result.stderr.strip()[-400:]}"
            )
        for line in result.stdout.splitlines():
            fields = line.split("\t")
            if len(fields) == 3 and fields[1].isdigit():
                key = f"{prefix.strip('/')}/{fields[0]}" if prefix.strip("/") else fields[0]
                listing[key] = (int(fields[1]), fields[2])
    return listing


def s3_prefixes(pairs: Iterable[Pair], depth: int = 2) -> set[str]:
    """Return the prefixes to list: the first ``depth`` folders of each key, none nested.

    One recursive listing of ``IHV/SORTED`` covers a whole tree, where a listing of each leaf
    folder would take one rclone call per folder.
    """

    prefixes = {"/".join(pair.s3_key.split("/")[:-1][:depth]) for pair in pairs}
    return {
        prefix
        for prefix in prefixes
        if not any(
            other != prefix and (other == "" or prefix.startswith(other + "/"))
            for other in prefixes
        )
    }


def _s3_failure(listing: S3Listing, key: str, size: int, md5: str) -> str | None:
    found = listing.get(key)
    if found is None:
        return "S3 does not list the key"
    if found[0] != size:
        return f"S3 lists {found[0]} bytes, not {size}"
    if found[1] and found[1] != md5:
        return "S3 lists another MD5"
    return None


def _relative_in_tree(path: str) -> str | None:
    """Return the path below its ``IHV-UPLOAD`` style tree, as reports name it, or ``None``."""

    parts = Path(path).parts
    for index, part in enumerate(parts):
        if part in (MIRROR_TREE, "IHV-UPLOAD-QUARANTINE") and index + 1 < len(parts):
            rest = parts[index + 1 :]
            if part == "IHV-UPLOAD-QUARANTINE" and len(rest) > 1:
                rest = rest[1:]
            return "/".join(rest)
    return None


@dataclass(frozen=True)
class PlanOptions:
    """Rules that a plan may relax, each recorded in the plan file."""

    mirror: bool = False
    partial_folders: bool = False


def check_pair(
    pair: Pair, listing: S3Listing, report_text: str, options: PlanOptions
) -> Entry | str:
    """Return the plan entry of a pair, or the reason that it cannot enter the plan."""

    path, kept = Path(pair.path), Path(pair.kept)
    if not path.is_absolute() or not kept.is_absolute():
        return "both paths must be absolute"
    info, kept_info = _regular(path), _regular(kept)
    if info is None:
        return "the copy is not a regular file"
    if kept_info is None:
        return "the kept copy is not a regular file"
    if (info.st_dev, info.st_ino) == (kept_info.st_dev, kept_info.st_ino):
        return "both paths are one file"
    if info.st_size != kept_info.st_size:
        return "the sizes differ"
    if not options.mirror and MIRROR_TREE in path.parts:
        return "the copy is in a mirrored IHV-UPLOAD tree"
    relative = _relative_in_tree(pair.path)
    if relative and report_text and relative in report_text:
        return "a report names the copy"
    sha256, md5 = hashes(path)
    if hashes(kept)[0] != sha256:
        return "the bytes differ"
    failure = _s3_failure(listing, pair.s3_key, info.st_size, md5)
    if failure:
        return failure
    return Entry(
        path=pair.path,
        kept=pair.kept,
        s3_key=pair.s3_key,
        size=info.st_size,
        sha256=sha256,
        md5=md5,
        mtime_ns=info.st_mtime_ns,
        inode=info.st_ino,
    )


def _partial_folders(entries: Sequence[Entry]) -> dict[str, str]:
    """Return each planned path whose folder holds a file that the plan leaves behind."""

    planned = {entry.path for entry in entries}
    partial: dict[str, str] = {}
    for folder in sorted({str(Path(entry.path).parent) for entry in entries}):
        others = [
            name
            for name in os.listdir(folder)
            if not is_junk(name)
            and (Path(folder) / name).is_file()
            and str(Path(folder) / name) not in planned
        ]
        if others:
            for entry in entries:
                if str(Path(entry.path).parent) == folder:
                    partial[entry.path] = f"its folder keeps {len(others)} other files"
    return partial


def make_plan(
    pairs: Sequence[Pair], listing: S3Listing, report_text: str, options: PlanOptions
) -> dict[str, Any]:
    """Check each pair and return the plan: the entries and the refused pairs with reasons."""

    entries: list[Entry] = []
    refused: list[dict[str, str]] = []
    for pair in pairs:
        result = check_pair(pair, listing, report_text, options)
        if isinstance(result, Entry):
            entries.append(result)
        else:
            refused.append({**asdict(pair), "reason": result})
    if not options.partial_folders:
        partial = _partial_folders(entries)
        refused.extend(
            {"path": e.path, "kept": e.kept, "s3_key": e.s3_key, "reason": partial[e.path]}
            for e in entries
            if e.path in partial
        )
        entries = [entry for entry in entries if entry.path not in partial]
    return {
        "kind": PLAN_KIND,
        "created": utc_now_iso(),
        "options": asdict(options),
        "count": len(entries),
        "bytes": sum(entry.size for entry in entries),
        "entries": [asdict(entry) for entry in entries],
        "refused": refused,
    }


class PlanRefused(Exception):
    """A plan file that apply refuses: not approved, or not a plan of this command."""


def read_plan(plan_file: Path, approve: str) -> tuple[list[Entry], str]:
    """Return the entries of an approved plan and the sum of the plan file.

    Raises:
        PlanRefused: The sum is not ``approve`` or the file is not a plan of this command.
    """

    data = plan_file.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != approve:
        raise PlanRefused(
            f"--approve is not the SHA-256 sum of {plan_file}. Read the plan, get our "
            "approval, and pass the sum that the plan step printed."
        )
    plan = json.loads(data)
    if not isinstance(plan, dict) or plan.get("kind") != PLAN_KIND:
        raise PlanRefused(f"{plan_file} is not a plan of this command.")
    return [Entry(**row) for row in plan["entries"]], digest


def check_entry(entry: Entry, listing: S3Listing) -> str | None:
    """Check one entry again just before its removal. Return the failed check, or ``None``."""

    path, kept = Path(entry.path), Path(entry.kept)
    info = _regular(path)
    planned = (entry.size, entry.mtime_ns, entry.inode)
    if info is None or (info.st_size, info.st_mtime_ns, info.st_ino) != planned:
        return "the copy changed after the plan"
    kept_info = _regular(kept)
    if kept_info is None or kept_info.st_size != entry.size:
        return "the kept copy changed after the plan"
    if hashes(path)[0] != entry.sha256 or hashes(kept)[0] != entry.sha256:
        return "a SHA-256 sum changed after the plan"
    failure = _s3_failure(listing, entry.s3_key, entry.size, entry.md5)
    if failure:
        return failure
    last = _regular(path)
    if last is None or (last.st_size, last.st_mtime_ns, last.st_ino) != planned:
        return "the copy changed during the check"
    return None


def apply_plan(
    entries: Sequence[Entry],
    listing: S3Listing,
    ledger: Path,
    plan_sha256: str,
) -> int:
    """Remove each entry after its checks, and stop at the first failure.

    Returns:
        ``0`` when every entry is removed, else ``1``.
    """

    removed = removed_bytes = 0
    stopped = False
    for entry in entries:
        if stopped:
            print(f"not reached {entry.path}", flush=True)
            continue
        failure = check_entry(entry, listing)
        if failure is None:
            try:
                removal_ledger.append(
                    ledger,
                    removal_ledger.Removal(
                        path=entry.path,
                        size=entry.size,
                        sha256=entry.sha256,
                        kept=entry.kept,
                        s3_key=entry.s3_key,
                        plan_sha256=plan_sha256,
                        removed_at=utc_now_iso(),
                    ),
                )
                Path(entry.path).unlink()
            except OSError as exc:
                failure = f"failed: {exc}"
        if failure is not None:
            print(f"skipped {entry.path}: {failure}", flush=True)
            stopped = True
            continue
        removed += 1
        removed_bytes += entry.size
        print(f"removed {entry.path} ({entry.size} bytes)", flush=True)
    print(f"Removed {removed} of {len(entries)} copies, {removed_bytes} bytes.")
    return 1 if stopped else 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    pairs = commands.add_parser("pairs", help="Pair two trees with the same layout.")
    pairs.add_argument("--remove-root", type=Path, required=True)
    pairs.add_argument("--kept-root", type=Path, required=True)
    pairs.add_argument("--s3-prefix", required=True)
    pairs.add_argument("--out", type=Path, required=True)
    plan = commands.add_parser("plan", help="Check each pair and write the plan.")
    plan.add_argument("--pairs", type=Path, required=True)
    plan.add_argument("--out", type=Path, required=True)
    plan.add_argument("--report", type=Path, action="append", default=[])
    plan.add_argument("--mirror", action="store_true", help="Allow copies in IHV-UPLOAD.")
    plan.add_argument("--partial-folders", action="store_true")
    apply = commands.add_parser("apply", help="Remove the entries of an approved plan.")
    apply.add_argument("--plan", type=Path, required=True)
    apply.add_argument("--approve", required=True, help="SHA-256 sum that plan printed.")
    apply.add_argument("--ledger", type=Path, default=removal_ledger.DEFAULT_LEDGER)
    apply.add_argument(
        "--ledger-s3-key", default="IHV/BACKUPS/mac-removal-ledger/removals.jsonl"
    )
    apply.add_argument("--lock-file", type=Path, default=DEFAULT_LOCK_FILE)
    for command in (plan, apply):
        command.add_argument("--rclone", default=os.environ.get("RCLONE_BIN", "rclone"))
        command.add_argument(
            "--s3-remote", default=f":s3:{os.environ.get('S3_BUCKET', 'ihv-cenic')}"
        )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the pairs, plan, or apply step.

    Returns:
        ``0`` on success, ``1`` when apply stopped at an entry or the ledger copy failed, or
        ``2`` for a refused plan.
    """

    args = _parser().parse_args(argv)
    if args.command == "pairs":
        pairs = same_layout_pairs(args.remove_root, args.kept_root, args.s3_prefix)
        args.out.write_text(
            "".join(f"{p.path}\t{p.kept}\t{p.s3_key}\n" for p in pairs), encoding="utf-8"
        )
        print(f"{len(pairs)} pairs in {args.out}")
        return 0
    if args.command == "plan":
        pairs = read_pairs(args.pairs.read_text(encoding="utf-8"))
        listing = list_s3(args.rclone, args.s3_remote, s3_prefixes(pairs))
        report_text = "".join(path.read_text(encoding="utf-8") for path in args.report)
        options = PlanOptions(mirror=args.mirror, partial_folders=args.partial_folders)
        plan = make_plan(pairs, listing, report_text, options)
        data = (json.dumps(plan, indent=2, sort_keys=True) + "\n").encode()
        args.out.write_bytes(data)
        print(f"{plan['count']} copies, {plan['bytes']} bytes, {len(plan['refused'])} refused")
        print(f"plan: {args.out}\nsha256: {hashlib.sha256(data).hexdigest()}")
        return 0
    try:
        entries, digest = read_plan(args.plan, args.approve)
    except PlanRefused as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    with hold_lock(args.lock_file, operation="duplicate-removal"):
        listing = list_s3(
            args.rclone,
            args.s3_remote,
            s3_prefixes(Pair(e.path, e.kept, e.s3_key) for e in entries),
        )
        status = apply_plan(entries, listing, args.ledger, digest)
    copy = subprocess.run(
        [
            args.rclone,
            "copyto",
            str(args.ledger),
            f"{args.s3_remote.rstrip('/')}/{args.ledger_s3_key}",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if copy.returncode != 0 and args.ledger.exists():
        print(f"ERROR: the ledger copy to S3 failed: {copy.stderr.strip()[-400:]}")
        return 1
    return status


__all__ = [
    "Entry",
    "Pair",
    "PlanOptions",
    "PlanRefused",
    "apply_plan",
    "check_entry",
    "check_pair",
    "list_s3",
    "make_plan",
    "read_pairs",
    "read_plan",
    "same_layout_pairs",
]


if __name__ == "__main__":
    raise SystemExit(main())
