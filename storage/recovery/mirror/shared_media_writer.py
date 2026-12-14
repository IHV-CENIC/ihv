"""Copy shared media into a versioned filesystem mirror and publish a complete receipt."""

from __future__ import annotations

from collections import deque
from collections.abc import Collection, Iterable
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass
from datetime import UTC, datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
from typing import TYPE_CHECKING, Any, NamedTuple
from uuid import uuid4


if TYPE_CHECKING or __package__:
    from storage.recovery.mirror import shared_media_destination as dest
    from storage.recovery.mirror import shared_media_proofs as proof_store
    from storage.recovery.mirror import shared_media_verification as verification
    from storage.recovery.mirror.shared_media_verification import CONTROL, SHA256, safe_path
else:
    import shared_media_destination as dest
    import shared_media_proofs as proof_store
    import shared_media_verification as verification
    from shared_media_verification import CONTROL, SHA256, safe_path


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


def _capture_source_hashes(
    source: Path, selection: Path, hashes: Path, lock_fd: int
) -> subprocess.CalledProcessError | None:
    hashes.unlink(missing_ok=True)
    try:
        dest.run_rclone(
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
        dest.write_file_list(self.selection, files)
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
        dest.run_rclone(command, lock_fd=self.lock_fd)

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
        dest.write_file_list(self.selection, pending)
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
                dest.write_checksums(self.hashes, checked)
            _stage("destination-checksums", run_id=self.run_id, files=len(checked))
            repairs = dest.compare_checksums(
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
            dest.write_checksums(self.hashes, subset)
            mismatches = dest.compare_checksums(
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
        dest.destination_lock(destination, shared=False) as lock,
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
