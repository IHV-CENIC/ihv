"""Copy each S3 capture that the Mac archive drive lacks onto the drive, copy only.

The archive drive ``ihv-studio-ext`` holds every capture, as a physical copy beside S3. Each
week this job lists the capture prefixes of the bucket and the matching trees of the drive:

    S3 ``IHV_UPLOAD/``  and  ``/Volumes/ihv-studio-ext/IHV-UPLOAD/``
    S3 ``IHV/SORTED/``  and  ``/Volumes/ihv-studio-ext/IHV/SORTED/``

An S3 object is missing on the drive when no file is at its path and no file with the same
name and size is anywhere in the searched folders of the drive. The name rule covers a sort
in flight: the cluster sorts an object in S3 a night before the pre-upload reconcile moves the
local file. The job leaves out each path that the removal ledger names, so a duplicate that we
removed does not come back, and the S3-only namespaces of Dagster. It copies only captures:
media and their capture sidecars. It reports each other missing object, and each object whose
size differs from the file at its path, and copies neither.

The copy is staged. ``rclone copy --immutable`` writes each missing capture into a staging
folder on the drive, outside every synced tree, and ``rclone check --one-way`` compares the
staged files with S3. Then the job takes the media-tree lock and links each staged file to its
path. A link fails when a file is there, so the job never replaces a file. Under the lock it
lists the drive again first only when a pre-upload reconcile ran since the first listing,
because that job moves archive files to new paths. A full listing takes about 20 minutes,
and media landing skips its runs while the lock is held. It stops before any copy when a run
would copy more files or bytes than its limits, when the drive lacks the space, and when it
cannot read a folder or a tree is absent, because each file there would look missing.

The state file tells the watchdog the counts, each copied path, and each error.

Exit codes:
    0: Nothing was missing, or each missing capture is in place.
    1: The job copied at least one capture. The state lists each missing object that is not a
       capture, but such an object alone does not change the exit code.
    2: A listing, a copy, a check, or a limit stopped the job.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import Any
import unicodedata

from ingestion.contracts.metadata_file_contracts import (
    I360_EXTENSIONS,
    IMAGE_EXTENSIONS,
    RASTER_EXTENSIONS,
    VIDEO_EXTENSIONS,
)
from storage.scripts.locks.local_operation_lock import DEFAULT_LOCK_FILE, hold_lock
from storage.scripts.removals import removal_ledger

ARCHIVE = Path("/Volumes/ihv-studio-ext")
DEFAULT_PAIRS = (f"IHV_UPLOAD={ARCHIVE}/IHV-UPLOAD", f"IHV/SORTED={ARCHIVE}/IHV/SORTED")
DEFAULT_ELSEWHERE = tuple(
    str(ARCHIVE / name)
    for name in (
        "IHV-UPLOAD",
        "IHV",
        "IHV-UPLOAD-HOLD",
        "IHV-UPLOAD-QUARANTINE",
        "IHV-UPLOAD-BISYNC-QUARANTINE",
    )
)
DEFAULT_STAGE = ARCHIVE / ".ihv-archive-parity"
DEFAULT_REPORTS = ARCHIVE / ".ihv-preupload-reconcile/reports"
# Dagster and the splat tools own these prefixes in S3. They have no Mac counterpart.
S3_ONLY_PREFIXES = ("_dagster_artifacts/", "_watch/", "_coordination/", "nerfstudio/")
CAPTURE_EXTENSIONS = (
    I360_EXTENSIONS
    | VIDEO_EXTENSIONS
    | IMAGE_EXTENSIONS
    | RASTER_EXTENSIONS
    | frozenset({".gpx", ".mrk", ".nav", ".obs", ".srt", ".xmp"})
)
STATE_VERSION = 1
LISTED_PATHS = 50
FREE_SPACE_MARGIN = 50 * 1024**3

Runner = Callable[[Sequence[str]], subprocess.CompletedProcess[str]]


class ParityError(RuntimeError):
    """A listing, a copy, a check, or a limit stopped the job."""


@dataclass(frozen=True)
class Pair:
    """One S3 prefix and the archive tree that holds the same paths.

    Attributes:
        prefix: The S3 prefix below the bucket, such as ``IHV/SORTED``.
        tree: The archive folder.
    """

    prefix: str
    tree: Path

    @classmethod
    def parse(cls, value: str) -> Pair:
        """Read ``PREFIX=TREE``."""

        prefix, _, tree = value.partition("=")
        if not prefix or not tree:
            raise argparse.ArgumentTypeError(f"expected PREFIX=TREE, not {value!r}")
        return cls(prefix=prefix.strip("/"), tree=Path(tree))

    @property
    def stage_name(self) -> str:
        """Return the staging subfolder of this pair."""

        return self.prefix.replace("/", "_")


@dataclass(frozen=True)
class Missing:
    """One S3 object that the archive lacks.

    Attributes:
        pair: Its prefix and tree.
        path: The path below the prefix and below the tree, in NFC, for comparisons.
        size: Size in bytes from the S3 listing.
        key: The path below the prefix exactly as S3 lists it. A name that a Mac uploaded can
            be in NFD, and S3 finds an object only by its exact key.
    """

    pair: Pair
    path: str
    size: int
    key: str


@dataclass(frozen=True)
class S3Object:
    """One object of an S3 listing.

    Attributes:
        size: Size in bytes.
        key: The path below the prefix exactly as S3 lists it.
    """

    size: int
    key: str


@dataclass
class Comparison:
    """What the S3 listing has that the archive lacks.

    Attributes:
        captures: Missing captures, which the job copies.
        others: Missing objects that are not captures, which the job reports.
        size_differs: Paths whose archive file has another size than S3.
        ledger: Missing paths that the removal ledger names.
    """

    captures: list[Missing] = field(default_factory=list)
    others: list[Missing] = field(default_factory=list)
    size_differs: list[str] = field(default_factory=list)
    ledger: list[str] = field(default_factory=list)


def run_command(command: Sequence[str]) -> subprocess.CompletedProcess[str]:
    """Run one rclone command and capture its text output."""

    return subprocess.run(
        list(command), capture_output=True, text=True, encoding="utf-8", check=False
    )


def _key(path: str | Path) -> str:
    """Return the path in NFC, the form rclone prints for macOS names."""

    return unicodedata.normalize("NFC", str(path))


def ignored(path: str) -> bool:
    """Return whether a key is an S3-only namespace or a temporary or system file."""

    name = path.rsplit("/", 1)[-1]
    return (
        path.startswith(S3_ONLY_PREFIXES)
        or name == ".DS_Store"
        or name.startswith(("._", ".sync_", ".~"))
        or "-chunking-" in name
    )


def is_capture(path: str) -> bool:
    """Return whether a key is a capture: media or one of its capture sidecars."""

    return os.path.splitext(path)[1].lower() in CAPTURE_EXTENSIONS


def list_s3(run: Runner, rclone: str, remote: str, prefix: str) -> dict[str, S3Object]:
    """Return each object below ``prefix``, by its path below the prefix in NFC.

    Raises:
        ParityError: The listing failed.
    """

    result = run(
        [
            rclone,
            "lsf",
            "-R",
            "--files-only",
            "--fast-list",
            "--format",
            "ps",
            "--separator",
            "\t",
            f"{remote}/{prefix}",
        ]
    )
    if result.returncode != 0:
        raise ParityError(
            f"rclone lsf {prefix} exited {result.returncode}: {result.stderr.strip()[-300:]}"
        )
    objects = {}
    for line in result.stdout.splitlines():
        path, _, size = line.rpartition("\t")
        if path:
            objects[_key(path)] = S3Object(size=int(size), key=path)
    return objects


def _unreadable(error: OSError) -> None:
    message = f"cannot read {error.filename}: {error.strerror}; no copy ran"
    raise ParityError(message) from error


def walk(root: Path, *, required: bool = False) -> dict[str, int]:
    """Return the size of each regular file below ``root``, by its path below ``root``.

    Args:
        root: The folder to list.
        required: Stop when ``root`` is not a folder. A searched folder may be absent.

    Raises:
        ParityError: A folder or a file could not be read, or a required root is absent.
            Each of its files would otherwise look missing.
    """

    sizes: dict[str, int] = {}
    if not root.is_dir():
        if required:
            raise ParityError(f"{root} is not a folder; no copy ran")
        return sizes
    for folder, _, files in os.walk(root, onerror=_unreadable):
        for name in files:
            path = Path(folder) / name
            try:
                info = path.lstat()
            except FileNotFoundError:
                continue
            except OSError as exc:
                _unreadable(exc)
            if path.is_symlink() or not path.is_file():
                continue
            sizes[_key(path.relative_to(root))] = info.st_size
    return sizes


def compare(
    pairs: Sequence[Pair],
    s3: dict[Pair, dict[str, S3Object]],
    trees: dict[Pair, dict[str, int]],
    elsewhere: set[tuple[str, int]],
    removed: frozenset[str],
) -> Comparison:
    """Sort each S3 object that the archive lacks.

    Args:
        pairs: The prefixes and their trees.
        s3: The S3 listing of each pair.
        trees: The archive listing of each pair.
        elsewhere: The name and size of each file in the searched folders of the archive.
        removed: The archive paths that the removal ledger names, in NFC.

    Returns:
        The missing captures, the other missing objects, the size differences, and the
        ledger paths.
    """

    result = Comparison()
    for pair in pairs:
        local = trees[pair]
        for path, listed in sorted(s3[pair].items()):
            size = listed.size
            if ignored(path):
                continue
            if path in local:
                if local[path] != size:
                    result.size_differs.append(f"{pair.prefix}/{path}")
                continue
            if (path.rsplit("/", 1)[-1], size) in elsewhere:
                continue
            if _key(pair.tree / path) in removed:
                result.ledger.append(f"{pair.prefix}/{path}")
                continue
            missing = Missing(pair=pair, path=path, size=size, key=listed.key)
            (result.captures if is_capture(path) else result.others).append(missing)
    return result


def survey(
    pairs: Sequence[Pair], elsewhere_roots: Iterable[Path]
) -> tuple[dict[Pair, dict[str, int]], set[tuple[str, int]]]:
    """List the archive: each pair's tree, and the name and size of each searched file."""

    trees = {pair: walk(pair.tree, required=True) for pair in pairs}
    names: set[tuple[str, int]] = set()
    for root in elsewhere_roots:
        for path, size in walk(root).items():
            names.add((path.rsplit("/", 1)[-1], size))
    return trees, names


def stage(
    run: Runner,
    rclone: str,
    remote: str,
    captures: Sequence[Missing],
    stage_root: Path,
    logs: Path,
) -> list[Missing]:
    """Copy the captures into ``stage_root`` and return the ones that match S3.

    Raises:
        ParityError: A copy failed.
    """

    good: list[Missing] = []
    for pair in dict.fromkeys(missing.pair for missing in captures):
        wanted = [missing for missing in captures if missing.pair == pair]
        listing = logs / f"{pair.stage_name}.list"
        listing.write_text("".join(f"{m.key}\n" for m in wanted), encoding="utf-8")
        target = stage_root / pair.stage_name
        source = f"{remote}/{pair.prefix}"
        common = ["--files-from-raw", str(listing), "--log-level", "INFO"]
        copy = run(
            [
                rclone,
                "copy",
                source,
                str(target),
                "--no-traverse",
                "--immutable",
                "--transfers",
                "4",
                "--retries",
                "3",
                "--log-file",
                str(logs / f"{pair.stage_name}-copy.log"),
                *common,
            ]
        )
        if copy.returncode != 0:
            raise ParityError(f"rclone copy {pair.prefix} exited {copy.returncode}")
        combined = logs / f"{pair.stage_name}-check.combined"
        run(
            [
                rclone,
                "check",
                source,
                str(target),
                "--one-way",
                "--combined",
                str(combined),
                "--log-file",
                str(logs / f"{pair.stage_name}-check.log"),
                *common,
            ]
        )
        failed = {
            _key(line[2:])
            for line in (
                combined.read_text(encoding="utf-8") if combined.exists() else ""
            ).splitlines()
            if line[:1] in {"*", "+", "!"}
        }
        for missing in wanted:
            staged = target / missing.key
            if (
                missing.path not in failed
                and staged.is_file()
                and staged.stat().st_size == missing.size
            ):
                good.append(missing)
    return good


def place(staged: Sequence[Missing], stage_root: Path, still_missing: set[str]) -> list[str]:
    """Link each staged capture that is still missing to its path, never over a file.

    Args:
        staged: The staged captures that matched S3.
        stage_root: The staging folder of the run.
        still_missing: ``prefix/path`` of each object that a new listing still finds missing.

    Returns:
        The archive path of each placed capture.
    """

    placed = []
    for missing in staged:
        if f"{missing.pair.prefix}/{missing.path}" not in still_missing:
            continue
        source = stage_root / missing.pair.stage_name / missing.key
        target = missing.pair.tree / missing.key
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.link(source, target)
        except FileExistsError:
            continue
        source.unlink()
        placed.append(str(target))
    for folder, _, _ in sorted(os.walk(stage_root), reverse=True):
        try:
            Path(folder).rmdir()
        except OSError:
            pass
    return placed


def reconciled_since(reports_root: Path, stamp: str) -> bool:
    """Tell whether a pre-upload reconcile report has a stamp at or after ``stamp``.

    The nightly reconcile is the one job that moves archive files to new paths, and it holds
    the media-tree lock while it moves them. When no report is newer than the listing, each
    staged path that the listing found missing is still missing, apart from a file that
    landed at the same path, which the link refuses. A report folder that cannot be read
    counts as a new report.
    """

    try:
        names = [entry.name for entry in os.scandir(reports_root) if entry.is_dir()]
    except FileNotFoundError:
        return False
    except OSError:
        return True
    return any(len(name) == len(stamp) and name >= stamp for name in names)


def write_state(path: Path, state: dict[str, Any]) -> None:
    """Replace the state file in one step, readable only by our user."""

    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", dir=path.parent, prefix=f".{path.name}.", delete=False, encoding="utf-8"
    ) as handle:
        json.dump(state, handle, indent=2, sort_keys=True)
        handle.write("\n")
    os.chmod(handle.name, 0o600)
    os.replace(handle.name, path)


def _paths(items: Iterable[Missing], limit: int | None = LISTED_PATHS) -> list[str]:
    return [f"{item.pair.prefix}/{item.path}" for item in items][:limit]


def run(args: argparse.Namespace, command: Runner = run_command) -> int:
    """List, compare, stage, check, and place, then write the state file.

    Returns:
        The exit code that the module docstring describes.
    """

    started = datetime.now(timezone.utc)
    stamp = started.strftime("%Y%m%dT%H%M%SZ")
    pairs: list[Pair] = args.pair
    elsewhere = [Path(root) for root in args.elsewhere]
    state: dict[str, Any] = {
        "version": STATE_VERSION,
        "started_at": started.isoformat(timespec="seconds"),
        "dry_run": args.dry_run,
        "error": "",
        "copied_count": 0,
        "copied": [],
    }
    try:
        # An unmounted drive leaves an empty folder on the internal disk, where each capture
        # would look missing and each copy would land on the wrong disk.
        if not args.archive_volume.is_mount():
            raise ParityError(f"{args.archive_volume} is not a mounted volume; no listing ran")
        removed = frozenset(
            _key(path)
            for path in removal_ledger.removed_paths(removal_ledger.read(args.ledger))
        )
        s3 = {pair: list_s3(command, args.rclone, args.remote, pair.prefix) for pair in pairs}
        listed_at = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        trees, names = survey(pairs, elsewhere)
        found = compare(pairs, s3, trees, names, removed)
        total = sum(missing.size for missing in found.captures)
        state.update(
            s3_objects=sum(len(listing) for listing in s3.values()),
            missing_captures=len(found.captures),
            missing_capture_bytes=total,
            missing_captures_listed=_paths(found.captures),
            missing_others=len(found.others),
            missing_others_listed=_paths(found.others),
            size_differs=len(found.size_differs),
            size_differs_listed=found.size_differs[:LISTED_PATHS],
            ledger_skipped=len(found.ledger),
        )
        if found.captures and not args.dry_run:
            if len(found.captures) > args.max_files or total > args.max_bytes:
                raise ParityError(
                    f"{len(found.captures)} captures ({total} bytes) exceed the limits of "
                    f"{args.max_files} files and {args.max_bytes} bytes; no copy ran"
                )
            args.stage.mkdir(parents=True, exist_ok=True)
            free = shutil.disk_usage(args.stage).free
            if total + FREE_SPACE_MARGIN > free:
                raise ParityError(
                    f"the drive has {free} bytes free for {total} bytes; no copy ran"
                )
            stage_root = args.stage / stamp
            logs = args.logs / stamp
            logs.mkdir(parents=True, exist_ok=True)
            staged = stage(command, args.rclone, args.remote, found.captures, stage_root, logs)
            with hold_lock(args.lock_file, operation="archive-parity"):
                still_missing = set(_paths(found.captures, limit=None))
                if reconciled_since(args.reports_root, listed_at):
                    trees, names = survey(pairs, elsewhere)
                    again = compare(pairs, s3, trees, names, removed)
                    still_missing = set(_paths(again.captures, limit=None))
                    state["listed_again"] = True
                placed = place(staged, stage_root, still_missing)
            state.update(copied_count=len(placed), copied=placed[:LISTED_PATHS])
            state["staged_unplaced"] = len(staged) - len(placed)
            state["failed_checks"] = len(found.captures) - len(staged)
            for path in placed:
                print(f"Copied a capture that the archive lacked: {path}", flush=True)
    except (ParityError, OSError, ValueError) as exc:
        state["error"] = str(exc)
        print(f"ERROR: archive parity: {exc}", flush=True)
    state["finished_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    write_state(args.state_file, state)
    print(
        "archive parity: "
        + ", ".join(
            f"{key} {state.get(key, 0)}"
            for key in ("missing_captures", "copied_count", "missing_others", "size_differs")
        ),
        flush=True,
    )
    if state["error"]:
        return 2
    return 1 if state["copied_count"] else 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--remote", required=True, help="rclone remote of the bucket.")
    parser.add_argument(
        "--pair",
        type=Pair.parse,
        action="append",
        help="PREFIX=TREE, once for each pair. Default: IHV_UPLOAD and IHV/SORTED.",
    )
    parser.add_argument("--elsewhere", action="append", help="A folder to search by name.")
    parser.add_argument("--archive-volume", type=Path, default=ARCHIVE)
    parser.add_argument("--stage", type=Path, default=DEFAULT_STAGE)
    parser.add_argument("--logs", type=Path, required=True)
    parser.add_argument("--ledger", type=Path, default=removal_ledger.DEFAULT_LEDGER)
    parser.add_argument("--state-file", type=Path, required=True)
    parser.add_argument("--lock-file", type=Path, default=DEFAULT_LOCK_FILE)
    parser.add_argument(
        "--reports-root",
        type=Path,
        default=DEFAULT_REPORTS,
        help="Pre-upload reconcile reports. A newer one makes the job list the drive again.",
    )
    parser.add_argument("--rclone", default=os.environ.get("RCLONE_BIN", "rclone"))
    parser.add_argument("--max-files", type=int, default=2_000)
    parser.add_argument("--max-bytes", type=int, default=500 * 1024**3)
    parser.add_argument("--dry-run", action="store_true", help="List and compare only.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run one parity pass.

    Returns:
        The exit code that the module docstring describes.
    """

    args = _parser().parse_args(argv)
    args.pair = args.pair or [Pair.parse(value) for value in DEFAULT_PAIRS]
    args.elsewhere = args.elsewhere or list(DEFAULT_ELSEWHERE)
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
