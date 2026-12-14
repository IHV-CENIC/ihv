"""Copy shared media into a versioned filesystem mirror and verify complete receipts."""

from __future__ import annotations

import argparse
from collections import deque
from collections.abc import Collection, Iterable
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from typing import TYPE_CHECKING, Any, Iterator, NamedTuple, TextIO
from uuid import uuid4


if TYPE_CHECKING or __package__:
    from storage.recovery.mirror import shared_media_proofs as proof_store
    from storage.recovery.mirror import shared_media_verification as verification
else:
    import shared_media_proofs as proof_store
    import shared_media_verification as verification


RUN_ID = verification.RUN_ID
SHA256 = verification.SHA256
CONTROL = verification.CONTROL
safe_path = verification.safe_path
# The West writer reads East across the country, one round trip for each directory. On
# December 10 a probe with 16 workers read every East directory in 206 seconds.
_DESTINATION_INVENTORY_WORKERS = 16
# A failure loses the batch that it stops, so a batch holds about 30 minutes of reads or less.
PROOF_BATCH_SECONDS = 1800
# On December 9, batches of 100,000 files with 1.4 to 1.6 GB took 17 to 18 minutes for both
# reads. Thus each file adds about 10 milliseconds.
_SECONDS_PER_FILE = 0.01
# Batches with 81 to 91 GB took about 2 hours. After 10 milliseconds for each file, they read
# about 12 MB/s.
_BYTES_PER_SECOND = 12_000_000
# The comparison adds about 2 KB of memory for each file in the batch. On December 9 a batch of
# 520,452 small files added 1 GiB, so 100,000 files add about 0.2 GiB.
PROOF_BATCH_FILES = 100_000


def _inventory_directory(mode: int) -> bool:
    if stat.S_ISDIR(mode):
        return True
    if stat.S_ISREG(mode):
        return False
    raise ValueError("The source contains a link or special file.")


def _stage(stage: str, **fields: Any) -> None:
    """Print one progress record, with the stage first, for the Job log."""
    print(json.dumps({"stage": stage, **fields}), flush=True)


def scan_source(root: Path) -> tuple[dict[str, dict[str, int]], list[str]]:
    """Read every regular file and empty directory without following links."""
    if root.is_symlink() or not root.is_dir():
        raise ValueError("The source must be an existing directory.")
    files, directories = {}, []

    def fail(error: OSError) -> None:
        raise error

    for base, dirs, names in os.walk(root, followlinks=False, onerror=fail):
        for name in sorted(dirs + names):
            path = Path(base) / name
            relative = safe_path(path.relative_to(root).as_posix())
            info = path.lstat()
            if _inventory_directory(info.st_mode):
                directories.append(relative)
            else:
                files[relative] = _file_identity(info)
                if len(files) % 10000 == 0:
                    _stage("inventory", files=len(files), directories=len(directories))
    return files, sorted(directories)


def _file_identity(info: os.stat_result) -> dict[str, int]:
    return {
        "size": info.st_size,
        "mtime_ns": info.st_mtime_ns,
        "ctime_ns": info.st_ctime_ns,
        "inode": info.st_ino,
    }


def _identities(root: Path, names: Iterable[str]) -> dict[str, dict[str, int]]:
    """Read the identity of each named file. Leave out a file that is gone or not regular.

    This reads only the named files. The full inventory at the end of each pass finds new
    files and directories, and it rejects a link or special file.
    """
    result = {}
    for name in names:
        try:
            info = (root / name).lstat()
        except (FileNotFoundError, NotADirectoryError):
            continue
        if stat.S_ISREG(info.st_mode):
            result[name] = _file_identity(info)
    return result


def _read_destination_directory(root: Path, directory: Path) -> tuple[list[Path], int]:
    directories: list[Path] = []
    files = 0
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        with os.scandir(fd) as entries:
            for entry in entries:
                if directory == root and entry.name == CONTROL:
                    continue
                path = directory / entry.name
                relative = safe_path(path.relative_to(root).as_posix())
                # The listing gives each entry type. Python calls stat only for an entry
                # whose type the file system does not give.
                if entry.is_dir(follow_symlinks=False):
                    directories.append(path)
                elif entry.is_file(follow_symlinks=False):
                    files += 1
                else:
                    raise ValueError(
                        f"The destination contains a link or special file: {relative}"
                    )
    finally:
        os.close(fd)
    return directories, files


def _validate_destination_inventory(root: Path) -> set[str]:
    """Check the entire destination with bounded reads while the caller owns the lock.

    Return the relative path of each destination directory.
    """
    pending = deque([root])
    active: set[Future[tuple[list[Path], int]]] = set()
    directories: set[str] = set()
    files = 0
    with ThreadPoolExecutor(max_workers=_DESTINATION_INVENTORY_WORKERS) as workers:
        while pending or active:
            while pending and len(active) < _DESTINATION_INVENTORY_WORKERS:
                active.add(
                    workers.submit(_read_destination_directory, root, pending.popleft())
                )
            done, active = wait(active, return_when=FIRST_COMPLETED)
            for result in done:
                children, count = result.result()
                pending.extend(children)
                directories.update(child.relative_to(root).as_posix() for child in children)
                if (files + count) // 10000 > files // 10000:
                    _stage("inventory", files=files + count, directories=len(directories))
                files += count
    return directories


@contextmanager
def destination_lock(destination: Path, *, shared: bool) -> Iterator[TextIO]:
    """Keep writer ownership across inherited native children and independent readers."""
    if destination.is_symlink():
        raise ValueError("The destination must not be a symbolic link.")
    if not shared:
        destination.mkdir(parents=True, exist_ok=True)
    control = destination / CONTROL
    if control.is_symlink():
        raise ValueError("The mirror control directory must not be a symbolic link.")
    if not shared:
        control.mkdir(exist_ok=True)
    path = control / ".copy.lock"
    if path.is_symlink():
        raise ValueError("The mirror lock must not be a symbolic link.")
    with path.open("r" if shared else "a+") as lock:
        fcntl.flock(lock, (fcntl.LOCK_SH if shared else fcntl.LOCK_EX) | fcntl.LOCK_NB)
        # Closing this descriptor preserves an inherited child's lock. Explicit unlock
        # would release the shared open-file description while that child still writes.
        yield lock


def run_rclone(command: list[str], *, lock_fd: int) -> None:
    """Run the installed transfer tool while preserving exclusive file ownership."""
    subprocess.run(
        [
            "rclone",
            *command,
            "--config",
            os.devnull,
            "--stats",
            "60s",
            "--stats-one-line",
            "--log-level",
            "NOTICE",
        ],
        check=True,
        pass_fds=(lock_fd,),
    )


def _space(destination: Path, reserve: int) -> int:
    available = shutil.disk_usage(destination).free - reserve
    if available <= 0:
        raise RuntimeError("The mirror has insufficient free space.")
    return available


def _floor(files: dict[str, dict[str, int]], minimum_files: int, minimum_bytes: int) -> None:
    if (
        len(files) < max(1, minimum_files)
        or sum(f["size"] for f in files.values()) < minimum_bytes
    ):
        raise ValueError("The source inventory is below its required floor.")


def _file_list(path: Path, files: Collection[str]) -> None:
    with path.open("w") as output:
        for name in sorted(files):
            output.write(name + "\n")


def _hashes(path: Path, files: dict[str, dict[str, int]]) -> dict[str, dict[str, Any]]:
    result = {}
    with path.open() as stream:
        for line in stream:
            line = line.removesuffix("\n")
            if len(line) < 66 or line[64:66] != "  " or not SHA256.fullmatch(line[:64]):
                raise RuntimeError("The source checksum receipt is invalid.")
            name = safe_path(line[66:])
            if name not in files or name in result:
                raise RuntimeError("The source checksum receipt has unexpected paths.")
            result[name] = {"size": files[name]["size"], "sha256": line[:64]}
    return result


class _StagedPaths(NamedTuple):
    """Identity of the checksum manifest written from an authenticated receipt."""

    file_count: int
    digest: bytes


def _checksum_lines(files: dict[str, Any]) -> Iterator[str]:
    for name in sorted(files):
        yield files[name]["sha256"] + "  " + name + "\n"


def _write_hashes(path: Path, files: dict[str, Any]) -> None:
    with path.open("w") as output:
        output.writelines(_checksum_lines(files))


def _stage_readback_hashes(path: Path, files: dict[str, Any]) -> _StagedPaths:
    checksum = hashlib.sha256()
    with path.open("wb") as output:
        for line in _checksum_lines(files):
            encoded = line.encode("utf-8")
            output.write(encoded)
            checksum.update(encoded)
    return _StagedPaths(len(files), checksum.digest())


def _read_staged_paths(path: Path, staged: _StagedPaths) -> set[str]:
    checksum = hashlib.sha256()
    paths = set()
    with path.open("rb") as stream:
        for line in stream:
            checksum.update(line)
            paths.add(line[66:].removesuffix(b"\n").decode("utf-8"))
    if len(paths) != staged.file_count or checksum.digest() != staged.digest:
        raise RuntimeError("The destination comparison is incomplete.")
    return paths


def _capture_source_hashes(
    source: Path, selection: Path, hashes: Path, lock_fd: int
) -> subprocess.CalledProcessError | None:
    hashes.unlink(missing_ok=True)
    try:
        run_rclone(
            [
                "hashsum",
                "SHA256",
                str(source),
                "--files-from-raw",
                str(selection),
                "--output-file",
                str(hashes),
                "--checkers",
                "8",
            ],
            lock_fd=lock_fd,
        )
    except subprocess.CalledProcessError as error:
        # File-open failures can leave usable output for the other paths.
        if error.returncode not in {1, 3, 4, 5, 6} or not hashes.is_file():
            raise
        return error
    return None


def _batches(
    files: dict[str, dict[str, int]],
    verified: Collection[str],
    max_seconds: float | None,
    max_files: int | None,
) -> list[list[str]]:
    """Split the unverified files in path order.

    A batch ends before a file that would make its estimated read time pass `max_seconds`, or
    when it holds `max_files` files. A file whose estimate alone passes `max_seconds` is a
    batch by itself.
    """
    batches: list[list[str]] = []
    seconds = 0.0
    for name in sorted(files.keys() - verified):
        cost = _SECONDS_PER_FILE + files[name]["size"] / _BYTES_PER_SECOND
        if (
            not batches
            or (max_seconds is not None and seconds + cost > max_seconds)
            or (max_files is not None and len(batches[-1]) >= max_files)
        ):
            batches.append([])
            seconds = 0.0
        batches[-1].append(name)
        seconds += cost
    return batches


def _unchanged(
    proofs: dict[str, dict[str, Any]],
    before: dict[str, dict[str, int]],
    after: dict[str, dict[str, int]],
) -> dict[str, dict[str, Any]]:
    return {name: proof for name, proof in proofs.items() if before[name] == after.get(name)}


def _compare(
    current: Path,
    hashes: Path,
    expected_paths: Collection[str] | _StagedPaths,
    workspace: Path,
    lock_fd: int,
    *,
    allow_repair: bool = False,
) -> list[str]:
    report = workspace / "comparison.txt"
    report.unlink(missing_ok=True)
    command = [
        "checksum",
        "SHA256",
        str(hashes),
        str(current),
        "--one-way",
        "--download",
        "--combined",
        str(report),
    ]
    if isinstance(expected_paths, _StagedPaths):
        # The readback runs on an East node and writes no list. Its staged paths stay out of
        # memory, and there one listing for each directory costs less than one lookup for each
        # file.
        command += ["--checkers", "8"]
    else:
        # The West writer reads East across the country. List only the directories that hold
        # batch paths, because each directory costs one round trip. One stream reads about
        # 5 MB/s, and 32 checkers read 1.4 to 2 times faster than 8.
        listing = workspace / "comparison-files.txt"
        _file_list(listing, expected_paths)
        command += ["--checkers", "32", "--files-from-raw", str(listing)]
    failed = False
    try:
        run_rclone(command, lock_fd=lock_fd)
    except subprocess.CalledProcessError:
        if not allow_repair:
            raise
        failed = True
    if not report.is_file():
        raise RuntimeError("The destination comparison is incomplete.")
    report_encoding = None
    if isinstance(expected_paths, _StagedPaths):
        expected_paths = _read_staged_paths(hashes, expected_paths)
        report_encoding = "utf-8"
    seen = set()
    repairs = []
    with report.open(encoding=report_encoding) as stream:
        for line in stream:
            status, name = line[:2], line[2:].removesuffix("\n")
            if status not in {"= ", "* ", "+ "} or name not in expected_paths or name in seen:
                raise RuntimeError("The destination comparison is incomplete.")
            seen.add(name)
            if status != "= ":
                repairs.append(name)
    if len(seen) != len(expected_paths):
        raise RuntimeError("The destination comparison is incomplete.")
    if (failed and not repairs) or (repairs and not allow_repair):
        raise RuntimeError("The destination comparison failed.")
    return repairs


def _atomic_json(path: Path, value: dict[str, Any]) -> str:
    temporary = path.with_name(path.name + "." + uuid4().hex + ".incoming")
    with temporary.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, sort_keys=True, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    with temporary.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    os.replace(temporary, path)
    return digest


def _source_inventory(
    source: Path, minimum_files: int, minimum_bytes: int
) -> tuple[dict[str, dict[str, int]], list[str]]:
    """Scan the source and check its roots, its reserved path, and its floor."""
    try:
        files, directories = scan_source(source)
    except FileNotFoundError:
        # A file or directory can disappear between listing and inspection.
        files, directories = scan_source(source)
    if CONTROL in files or CONTROL in directories:
        raise ValueError("The source uses the reserved mirror control path.")
    if not {"IHV", "IHV_UPLOAD"}.issubset(directories):
        raise ValueError("The shared-media source roots are missing.")
    _floor(files, minimum_files, minimum_bytes)
    return files, directories


class _BatchCheck(NamedTuple):
    """What one batch check learned about its source files and their destination copies.

    Attributes:
        checked: Proof rows for the source versions that stayed the same during the check.
        repairs: Paths whose destination bytes differ from their proof rows.
        identities: Source identities read after the checksums.
    """

    checked: dict[str, dict[str, Any]]
    repairs: list[str]
    identities: dict[str, dict[str, int]]


@dataclass(frozen=True)
class _WriterRun:
    """The state that the steps of one copy share while the writer holds the lock.

    A batch check has two adapters. With a relay, East and West readers hash their shards
    and the relay compares them. Without one, this writer hashes the source and compares
    the destination itself. Both adapters give a `_BatchCheck`, and `prove` repairs and
    rechecks the same way for each.

    Attributes:
        lock_fd: Descriptor of the exclusive writer lock that each rclone child inherits.
        workspace: Temporary folder for file lists, checksums, and comparison reports.
        relay: Verification relay of this run, or `None` for a local check.
        destination_directories: Destination directories that exist. The run adds each one
            that it creates.
    """

    source: Path
    destination: Path
    run_id: str
    lock_fd: int
    workspace: Path
    relay: verification.VerificationRelay | None
    bwlimit: str
    reserve_bytes: int
    minimum_files: int
    minimum_bytes: int
    destination_directories: set[str]

    @property
    def selection(self) -> Path:
        """File list that the next rclone command reads."""
        return self.workspace / "files.txt"

    @property
    def hashes(self) -> Path:
        """Checksum list that the next comparison reads."""
        return self.workspace / "files.sha256"

    def space(self) -> int:
        """Return the bytes that a copy can write and still keep the reserve."""
        return _space(self.destination, self.reserve_bytes)

    def inventory(self) -> tuple[dict[str, dict[str, int]], list[str]]:
        """Read the full source inventory again."""
        return _source_inventory(self.source, self.minimum_files, self.minimum_bytes)

    def transfer(self, files: dict[str, Any], suffix: str, *, force: bool) -> None:
        """Copy the named files and keep each replaced file under this run's suffix."""
        _file_list(self.selection, files)
        budget = self.space()
        _stage(
            suffix,
            files=len(files),
            bytes=sum(f["size"] for f in files.values()),
            run_id=self.run_id,
        )
        command = [
            "copy",
            str(self.source),
            str(self.destination),
            "--files-from-raw",
            str(self.selection),
            "--backup-dir",
            str(self.destination / CONTROL / "versions" / (self.run_id + suffix)),
            "--transfers",
            "4",
            "--checkers",
            "8",
            "--bwlimit",
            self.bwlimit,
            "--max-transfer",
            str(budget),
            "--cutoff-mode",
            "cautious",
        ]
        if force:
            command.append("--ignore-times")
        run_rclone(command, lock_fd=self.lock_fd)

    def create_directories(self, names: list[str]) -> None:
        """Create the source directories that the destination does not have yet."""
        # A cold East lookup costs one metadata round trip for each directory.
        for directory in names:
            if directory not in self.destination_directories:
                (self.destination / directory).mkdir(parents=True, exist_ok=True)
                self.destination_directories.add(directory)

    def check(
        self, files: dict[str, dict[str, int]], batch: list[str], attempt: int
    ) -> _BatchCheck:
        """Hash one batch of source files and find the destination copies that differ."""
        # Each adapter owns the only reference to its batch rows, so it can free them before
        # the comparison.
        relay = self.relay
        if relay is None:
            return self._local_check({name: files[name] for name in batch})
        return self._relay_check(relay, {name: files[name] for name in batch}, attempt)

    def _relay_check(
        self,
        relay: verification.VerificationRelay,
        pending: dict[str, dict[str, int]],
        attempt: int,
    ) -> _BatchCheck:
        _stage("distributed-checksums", run_id=self.run_id, files=len(pending))
        plan = relay.collect(pending, attempt, self.space())
        identities, _ = self.inventory()
        checked, repairs = verification.reconcile(
            relay, plan, attempt, identities, self.workspace
        )
        return _BatchCheck(checked, repairs, identities)

    def _local_check(self, pending: dict[str, dict[str, int]]) -> _BatchCheck:
        _file_list(self.selection, pending)
        # The bytes and the stage times give the read rates for the estimate.
        _stage(
            "source-checksums",
            run_id=self.run_id,
            files=len(pending),
            bytes=sum(row["size"] for row in pending.values()),
        )
        failure = _capture_source_hashes(
            self.source, self.selection, self.hashes, self.lock_fd
        )
        observed = _hashes(self.hashes, pending)
        identities = _identities(self.source, pending)
        missing = pending.keys() - observed.keys()
        unexplained = any(identities.get(name) == pending[name] for name in missing)
        if failure is not None and (not missing or unexplained):
            raise failure
        if unexplained:
            raise RuntimeError("The source checksum receipt is incomplete.")
        # Keep proofs only for the same source file versions.
        checked = _unchanged(observed, pending, identities)
        rewrite_hashes = len(checked) != len(observed)
        del observed, missing, pending
        repairs: list[str] = []
        if checked:
            if rewrite_hashes:
                _write_hashes(self.hashes, checked)
            _stage("destination-checksums", run_id=self.run_id, files=len(checked))
            repairs = _compare(
                self.destination,
                self.hashes,
                checked,
                self.workspace,
                self.lock_fd,
                allow_repair=True,
            )
        return _BatchCheck(checked, repairs, identities)

    def prove(
        self, check: _BatchCheck, files: dict[str, dict[str, int]], attempt: int
    ) -> dict[str, dict[str, Any]]:
        """Repair the differing copies, then return the proofs whose source stayed the same.

        Raises:
            RuntimeError: If a repaired copy still differs while its source stayed the same.
        """
        mismatches: list[str] = []
        if check.checked and check.repairs:
            self.transfer(
                {name: files[name] for name in check.repairs},
                f"reconcile-{attempt}",
                force=True,
            )
            subset = {name: check.checked[name] for name in check.repairs}
            _write_hashes(self.hashes, subset)
            mismatches = _compare(
                self.destination,
                self.hashes,
                subset,
                self.workspace,
                self.lock_fd,
                allow_repair=True,
            )
        latest = _identities(self.source, check.checked)
        if any(check.identities[name] == latest.get(name) for name in mismatches):
            raise RuntimeError("The destination comparison failed.")
        return _unchanged(check.checked, check.identities, latest)

    def publish(
        self,
        contents: dict[str, dict[str, Any]],
        directories: list[str],
        source_files: int,
        source_bytes: int,
    ) -> dict[str, Any]:
        """Write the receipt, then point the success record at it."""
        receipt = {
            "schema": 1,
            "run_id": self.run_id,
            "completed_at": datetime.now(UTC).isoformat(),
            "files": contents,
            "directories": directories,
            "source_files": source_files,
            "source_bytes": source_bytes,
            "source_deletions_propagated": False,
            "replaced_files_retained": True,
        }
        relative = f"{CONTROL}/receipts/{self.run_id}.json"
        digest = _atomic_json(self.destination / relative, receipt)
        result = {
            "schema": 1,
            "run_id": self.run_id,
            "receipt": relative,
            "receipt_sha256": digest,
            "files": source_files,
            "bytes": source_bytes,
            "completed_at": receipt["completed_at"],
        }
        _atomic_json(self.destination / CONTROL / "latest-success.json", result)
        print(json.dumps(result, sort_keys=True), flush=True)
        return result


def copy_media(
    source: Path,
    destination: Path,
    *,
    minimum_files: int,
    minimum_bytes: int,
    reserve_bytes: int,
    bwlimit: str,
    verification_relay: verification.RelayConfig | None = None,
    proof_batch_seconds: float = PROOF_BATCH_SECONDS,
    proof_batch_files: int = PROOF_BATCH_FILES,
) -> dict[str, Any]:
    """Publish a complete stable file cohort only after every destination hash passes."""
    if source.is_symlink() or destination.is_symlink():
        raise ValueError("Mirror roots must not be symbolic links.")
    source, destination = source.resolve(strict=True), destination.resolve()
    if source == destination or source in destination.parents or destination in source.parents:
        raise ValueError("The source and destination must not overlap.")
    if min(minimum_files, minimum_bytes, reserve_bytes) < 0:
        raise ValueError("Mirror limits must not be negative.")
    # The comparison is false for NaN, which would turn off the time limit.
    if not proof_batch_seconds > 0 or proof_batch_files < 1:
        raise ValueError("The proof batch must allow some read time and at least one file.")

    files, _ = _source_inventory(source, minimum_files, minimum_bytes)
    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex
    with (
        destination_lock(destination, shared=False) as lock,
        verification.relay_session(destination, verification_relay) as relay,
    ):
        for name in ("versions", "receipts"):
            path = destination / CONTROL / name
            if path.is_symlink():
                raise ValueError("Mirror directories must not be symbolic links.")
            path.mkdir(exist_ok=True)
        # List the destination directories once. Only this writer changes them under the lock.
        destination_directories = _validate_destination_inventory(destination)
        _space(destination, reserve_bytes)
        with tempfile.TemporaryDirectory(prefix="ihv-media-mirror-") as temporary:
            run = _WriterRun(
                source=source,
                destination=destination,
                run_id=run_id,
                lock_fd=lock.fileno(),
                workspace=Path(temporary),
                relay=relay,
                bwlimit=bwlimit,
                reserve_bytes=reserve_bytes,
                minimum_files=minimum_files,
                minimum_bytes=minimum_bytes,
                destination_directories=destination_directories,
            )
            run.transfer(files, "initial", force=False)
            # Capture the complete current cohort after the potentially long seed. New
            # arrivals during seeding join this receipt rather than being silently omitted.
            files, directories = run.inventory()
            run.create_directories(directories)
            # Load proofs after the seed, because the seed can replace destination files.
            contents = proof_store.load_proofs(destination, files)
            _stage(
                "reused-proofs",
                run_id=run_id,
                files=len(contents),
                bytes=sum(row["size"] for row in contents.values()),
            )
            # The relay plans its own shards, so it checks a whole pass at once.
            max_seconds, max_files = (
                (proof_batch_seconds, proof_batch_files) if relay is None else (None, None)
            )
            for attempt in range(1, verification.MAX_VERIFICATION_PASSES + 1):
                # Without a relay, a batch reads the identities of its own files only. One full
                # inventory at the end of the pass finds the new, changed, and removed files.
                for batch in _batches(files, contents, max_seconds, max_files):
                    check = run.check(files, batch, attempt)
                    proven = run.prove(check, files, attempt)
                    # A relay proof can cover a newer version than the pass started with.
                    files.update({name: check.identities[name] for name in proven})
                    contents.update(proven)
                    # Keep each finished batch if the run stops at its deadline.
                    proof_store.record_proofs(destination, proven, files)
                    del check, proven
                latest_files, directories = run.inventory()
                contents = _unchanged(contents, files, latest_files)
                files = latest_files
                del latest_files
                run.create_directories(directories)
                if len(contents) == len(files):
                    break
            else:
                raise RuntimeError("Source changed during checksum verification.")
            run.space()
            source_files = len(files)
            source_bytes = sum(f["size"] for f in files.values())
            del files
            if relay is not None:
                relay.finish()
            return run.publish(contents, directories, source_files, source_bytes)


def _verified_receipt_bytes(path: Path, digest: str, expected: str | None) -> bytes:
    """Read the exact bytes covered by both receipt checksums."""
    encoded = path.read_bytes()
    actual = hashlib.sha256(encoded).hexdigest()
    if actual != digest or (expected is not None and actual != expected):
        raise ValueError("The receipt checksum differs.")
    return encoded


@dataclass(frozen=True)
class ReadbackShard:
    """One share of a readback: the receipt paths whose SHA-256 gives this index.

    The shares of one count hold each path once, so an Indexed Job with one Pod for each
    index reads the whole receipt, and a failed Pod repeats only its share. A NamedTuple
    cannot have these field names, because they hide the tuple methods `index` and `count`.
    """

    index: int
    count: int

    def holds(self, name: str) -> bool:
        """Tell whether this share reads the receipt path."""
        digest = hashlib.sha256(name.encode("utf-8")).digest()
        return int.from_bytes(digest[:8], "big") % self.count == self.index


FULL_READBACK = ReadbackShard(0, 1)
# Kubernetes copies this file into the Pod status, which outlasts the node's container log.
TERMINATION_MESSAGE = Path("/dev/termination-log")


def _report(result: dict[str, Any]) -> None:
    """Print the result line and keep it in the Pod termination message.

    Outside a Pod the file does not exist, and nothing is written. A failed write leaves the
    printed result as the only record, so it does not fail a verified run.
    """
    line = json.dumps(result)
    print(line, flush=True)
    if not TERMINATION_MESSAGE.exists():
        return
    try:
        TERMINATION_MESSAGE.write_text(line + "\n", encoding="utf-8")
    except OSError as error:
        print(f"Could not write the termination message: {error}", file=sys.stderr, flush=True)


def verify_media(
    destination: Path,
    *,
    expected_receipt_sha256: str | None = None,
    shard: ReadbackShard = FULL_READBACK,
) -> dict[str, Any]:
    """Read one share of the mirror through its receipt without accessing the source.

    Every share checks the whole receipt format. It checks the identity and bytes of its own
    files and its own directories only.
    """
    if not 0 <= shard.index < shard.count:
        raise ValueError("The readback shard is invalid.")
    with destination_lock(destination, shared=True) as lock:
        pointer_path = destination / CONTROL / "latest-success.json"
        if pointer_path.is_symlink():
            raise ValueError("The success pointer must not be a symbolic link.")
        pointer = json.loads(pointer_path.read_text())
        run_id = pointer["run_id"]
        if (
            not RUN_ID.fullmatch(run_id)
            or pointer["receipt"] != f"{CONTROL}/receipts/{run_id}.json"
        ):
            raise ValueError("The success pointer is invalid.")
        path = destination / pointer["receipt"]
        if path.is_symlink():
            raise ValueError("The receipt must not be a symbolic link.")
        digest = pointer["receipt_sha256"]
        receipt = json.loads(_verified_receipt_bytes(path, digest, expected_receipt_sha256))
        if receipt["schema"] != 1 or receipt["run_id"] != run_id or not receipt["files"]:
            raise ValueError("The receipt is invalid.")
        files = {}
        for name, row in receipt["files"].items():
            safe_path(name)
            if not SHA256.fullmatch(row["sha256"]) or row["size"] < 0:
                raise ValueError("The file receipt is invalid.")
            if not shard.holds(name):
                continue
            info = (destination / name).lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_size != row["size"]:
                raise ValueError("The destination file identity differs.")
            files[name] = row
        for directory in receipt["directories"]:
            safe_path(directory)
            if shard.holds(directory) and not (destination / directory).is_dir(
                follow_symlinks=False
            ):
                raise ValueError("The destination directory differs.")
        del receipt
        verified_bytes = sum(row["size"] for row in files.values())
        verified_files = 0
        if files:
            with tempfile.TemporaryDirectory(prefix="ihv-media-readback-") as temporary:
                workspace = Path(temporary)
                hashes = workspace / "files.sha256"
                staged = _stage_readback_hashes(hashes, files)
                # Reload the authenticated paths after rclone releases its memory.
                del files
                _compare(destination, hashes, staged, workspace, lock.fileno())
                verified_files = staged.file_count
        return {
            "verified_files": verified_files,
            "verified_bytes": verified_bytes,
            "receipt_sha256": digest,
            "shard": f"{shard.index}/{shard.count}",
            "source_access": False,
            "writes": 0,
        }


def main() -> None:
    """Run one copy or independent destination-only verification."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("copy", "verify", "read-shards"))
    parser.add_argument("--destination", type=Path, default=Path("/mirror"))
    parser.add_argument("--source", type=Path, default=Path("/source"))
    parser.add_argument("--minimum-files", type=int, default=1)
    parser.add_argument("--minimum-bytes", type=int, default=7 * 1024**4)
    parser.add_argument("--reserve-bytes", type=int, default=256 * 1024**3)
    parser.add_argument("--bwlimit", default="200M")
    parser.add_argument("--proof-batch-seconds", type=float, default=PROOF_BATCH_SECONDS)
    parser.add_argument("--proof-batch-files", type=int, default=PROOF_BATCH_FILES)
    parser.add_argument("--expected-receipt-sha256")
    parser.add_argument("--shard-count", type=int, default=1)
    identity = parser.add_mutually_exclusive_group()
    identity.add_argument("--verification-session")
    identity.add_argument("--verification-cronjob")
    parser.add_argument("--west-claim")
    parser.add_argument("--east-claim")
    parser.add_argument("--west-readers", type=int, default=2)
    parser.add_argument("--east-readers", type=int, default=3)
    parser.add_argument("--verification-timeout", type=float, default=66_000)
    parser.add_argument("--relay-root", type=Path, default=Path("/verification"))
    parser.add_argument("--proof-role", choices=("west", "east"))
    parser.add_argument("--proof-round", type=int)
    parser.add_argument("--proof-deadline", type=datetime.fromisoformat)
    parser.add_argument("--reader-slot", type=int)
    parser.add_argument("--claim-uid")
    args = parser.parse_args()
    shard = FULL_READBACK
    if args.shard_count != 1:
        # An Indexed Job gives each Pod its completion index in this variable.
        index = os.environ.get("JOB_COMPLETION_INDEX", "")
        if (
            args.action != "verify"
            or args.shard_count < 2
            or not re.fullmatch(r"0|[1-9][0-9]{0,5}", index)
            or int(index) >= args.shard_count
        ):
            parser.error(
                "--shard-count requires verify, a count of 2 or more, and an Indexed Job "
                "completion index below that count."
            )
        shard = ReadbackShard(int(index), args.shard_count)
    if args.proof_round is not None and (args.action != "read-shards" or args.proof_round < 1):
        parser.error("--proof-round requires read-shards and a positive round number.")
    timeout = args.verification_timeout
    if args.proof_deadline is not None:
        if args.proof_round is None or args.proof_deadline.tzinfo is None:
            parser.error("--proof-deadline requires a proof round and a time zone.")
        timeout = min(timeout, (args.proof_deadline - datetime.now(UTC)).total_seconds())
        if timeout <= 0:
            parser.error("The proof deadline has expired.")
    session = args.verification_session
    slot = args.reader_slot if args.reader_slot is not None else 0
    if args.verification_cronjob is not None:
        if args.action == "verify" or not args.east_claim:
            parser.error(
                "A scheduled session requires a copy or reader and the destination claim UID."
            )
        try:
            session = verification.scheduled_session(
                os.environ.get("IHV_MIRROR_JOB_NAME", ""),
                args.verification_cronjob,
                os.environ.get("IHV_MIRROR_NAMESPACE", ""),
                args.east_claim,
            )
        except (ValueError, OverflowError, OSError) as error:
            parser.error(str(error))
        if args.action == "read-shards":
            index = os.environ.get("IHV_MIRROR_READER_INDEX", "")
            if args.reader_slot is not None or not re.fullmatch(r"0|[1-9][0-9]{0,5}", index):
                parser.error("A scheduled reader requires its Kubernetes completion index.")
            slot = int(index)
    if args.action == "read-shards":
        if not session or not args.proof_role or not args.claim_uid:
            parser.error("A proof reader requires a verification session, role and claim UID.")
        if not os.statvfs(args.source).f_flag & os.ST_RDONLY:
            parser.error("A proof reader requires a read-only data mount.")
        verification.read_shards(
            args.source,
            args.relay_root,
            session,
            args.proof_role,
            args.claim_uid,
            slot,
            timeout=timeout,
            proof_round=args.proof_round,
        )
    elif args.action == "copy":
        config = None
        if session is not None:
            if not args.west_claim or not args.east_claim:
                parser.error("A verification session requires both claim UIDs.")
            config = verification.RelayConfig(
                session,
                args.west_claim,
                args.east_claim,
                args.west_readers,
                args.east_readers,
                args.verification_timeout,
                writer_uid=(os.environ.get("IHV_MIRROR_JOB_UID") or None)
                if args.verification_cronjob is not None
                else None,
            )
        copy_media(
            args.source,
            args.destination,
            minimum_files=args.minimum_files,
            minimum_bytes=args.minimum_bytes,
            reserve_bytes=args.reserve_bytes,
            bwlimit=args.bwlimit,
            verification_relay=config,
            proof_batch_seconds=args.proof_batch_seconds,
            proof_batch_files=args.proof_batch_files,
        )
    else:
        _report(
            verify_media(
                args.destination,
                expected_receipt_sha256=args.expected_receipt_sha256,
                shard=shard,
            )
        )


if __name__ == "__main__":
    main()
