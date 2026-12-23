"""Command line of ``python3 -m dev.tools.tmp_audit``: the report, the plan, and apply."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
import hashlib
import os
from pathlib import Path
import re
import sys
import time

from dev.tools.tmp_audit.apply import PlanRefused, apply, read_plan
from dev.tools.tmp_audit.gitcheck import AuditError, git
from dev.tools.tmp_audit.names import mentions, within
from dev.tools.tmp_audit.plan import (
    GIB,
    SCRATCHPAD_MIN_DAYS,
    Keep,
    plan,
    plan_file_bytes,
    report,
    scratch_entries,
    survey,
)


class UsageError(Exception):
    """An option value that the command cannot use."""


def default_scratch_base() -> Path | None:
    """Return the scratchpad root of Claude Code sessions for this user, when it exists."""

    for name in (f"/private/tmp/claude-{os.getuid()}/s", f"/tmp/claude-{os.getuid()}/s"):
        base = Path(name)
        if base.is_dir():
            return base
    return None


def cite_folders(root: Path, given: Sequence[Path]) -> list[Path]:
    """Return the cite folders: the given ones and the agent memory folder of the checkout."""

    folders = [folder.resolve() for folder in given]
    project = re.sub(r"[^A-Za-z0-9]", "-", str(root))
    memory = Path.home() / ".claude" / "projects" / project / "memory"
    if memory.is_dir() and memory.resolve() not in folders:
        folders.append(memory.resolve())
    return folders


def keep_paths(root: Path, base: Path | None, given: Sequence[Path]) -> frozenset[str]:
    """Return the ``--keep`` paths, in the form of plan entries.

    Args:
        root: Repository root. A relative path is relative to it.
        base: Scratchpad root, or ``None``.
        given: Paths of the ``--keep`` options.

    Returns:
        Each path below ``tmp/`` relative to the root, and each path in a scratchpad absolute.

    Raises:
        UsageError: A path does not exist, or is neither below ``tmp/`` nor in a scratchpad.
    """

    found = set()
    for path in given:
        absolute = os.path.normpath(path if path.is_absolute() else root / path)
        if not os.path.lexists(absolute):
            raise UsageError(f"--keep {path} does not exist.")
        if within(absolute, (root / "tmp").as_posix()):
            found.add(Path(absolute).relative_to(root).as_posix())
        elif base is not None and within(absolute, base.as_posix()):
            found.add(absolute)
        else:
            raise UsageError(f"--keep {path} is not below tmp/ or in a scratchpad.")
    return frozenset(found)


def days(text: str) -> float:
    """Return a count of days of 1 or more, for ``--min-age-days``."""

    value = float(text)
    if not value >= 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return value


def main(argv: Sequence[str] | None = None) -> int:
    """Run the report, or apply a reviewed plan, and return the exit status."""

    parser = argparse.ArgumentParser(
        prog="python3 -m dev.tools.tmp_audit",
        description="Report stale content in tmp/ and plan or apply its guarded deletion.",
    )
    parser.add_argument("--repo", type=Path, default=Path.cwd(), help="repository root")
    parser.add_argument("--min-age-days", type=days, default=14, help="days without a change")
    parser.add_argument("--plan", type=Path, help="write the deletion plan to this JSON file")
    parser.add_argument("--apply", type=Path, help="delete the entries of an approved plan")
    parser.add_argument("--approve", help="SHA-256 sum of the approved plan file, for --apply")
    parser.add_argument(
        "--cite-dir",
        type=Path,
        action="append",
        default=[],
        help="cite folder: more Markdown files whose tmp/ paths count as citations",
    )
    parser.add_argument("--scratchpads", type=Path, help="scratchpad root of agent sessions")
    parser.add_argument(
        "--include-scratchpads", action="store_true", help="plan old session folders too"
    )
    parser.add_argument(
        "--include-scripts",
        action="store_true",
        help="plan scripts and the Markdown files beside them too",
    )
    parser.add_argument(
        "--keep",
        type=Path,
        action="append",
        default=[],
        help="keep this path and each path in it, relative to the repository root",
    )
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    try:
        root = Path(git(args.repo, "rev-parse", "--show-toplevel").strip())
        if args.apply:
            return apply_plan(root, args.apply, args.approve)
        return run(root, args)
    except (AuditError, PlanRefused, UsageError) as error:
        print(f"tmp_audit: {error}", file=sys.stderr)
        return 2


def run(root: Path, args: argparse.Namespace) -> int:
    """Print the report, write the plan when ``--plan`` names a file, and return 0."""

    now = time.time()
    base = args.scratchpads or default_scratch_base()
    cite_dirs = cite_folders(root, args.cite_dir)
    keep = Keep(scripts=not args.include_scripts, paths=keep_paths(root, base, args.keep))
    scratch_days = (
        max(args.min_age_days, SCRATCHPAD_MIN_DAYS) if args.include_scratchpads else None
    )
    result = survey(
        root,
        mentions(root, cite_dirs),
        now=now,
        min_age_days=args.min_age_days,
        scratch_base=base,
        scratch_days=scratch_days,
        keep=keep,
    )
    print(report(result.units, result.pads, keep))
    if args.plan:
        entries = plan(result.units, root, keep) + scratch_entries(result.pads, scratch_days)
        data = plan_file_bytes(
            root=root,
            created=now,
            min_age_days=args.min_age_days,
            cite_dirs=cite_dirs,
            scratch_base=base,
            keep=keep,
            entries=entries,
        )
        args.plan.write_bytes(data)
        total = sum(item["bytes"] for item in entries)
        code = sum(item["code_files"] for item in entries)
        records = sum(len(item["worktree_records"]) for item in entries)
        kept = sum(1 for item in entries if item["copies_left"])
        print(
            f"\nplan: {len(entries)} entries, {total / GIB:.2f} GiB, {code} scripts, "
            f"{records} worktree records, {kept} entries with a copy that stays, "
            f"in {args.plan}\nsha256: {hashlib.sha256(data).hexdigest()}"
        )
    return 0


def apply_plan(root: Path, plan_file: Path, approve: str | None) -> int:
    """Apply an approved plan file, print each result, and return the exit status."""

    saved = read_plan(root, plan_file, approve)
    results = apply(
        root,
        saved["entries"],
        created=float(saved["created"]),
        scratch_base=Path(saved["scratch_base"]) if saved["scratch_base"] else None,
        cite_dirs=[Path(folder) for folder in saved["cite_dirs"]],
    )
    failed = False
    for path, outcome in results:
        print(f"{outcome}  {path}", flush=True)
        failed = failed or not outcome.deleted
    return 1 if failed else 0
