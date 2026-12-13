"""Exchange and verify checksum receipts for one locked mirror copy."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager, suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import partial
from hashlib import sha256
from heapq import merge
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
from tempfile import NamedTemporaryFile, TemporaryDirectory
from time import monotonic, sleep
from typing import Any, BinaryIO
from uuid import uuid4

RUN_ID = re.compile(r"\d{8}T\d{6}Z-[a-f0-9]{32}\Z")
SHA256 = re.compile(r"[a-f0-9]{64}\Z")
CONTROL = ".ihv-mirror"
MAX_VERIFICATION_PASSES = 3


def scheduled_session(job_name: str, cronjob: str, namespace: str, east_claim: str) -> str:
    """Derive a shared session from the native CronJob minute and destination identity."""
    prefix = f"{cronjob}-"
    minute = job_name.removeprefix(prefix)
    # The v1.34 CronJob controller names its Jobs with epoch minutes.
    if (
        not cronjob
        or not namespace
        or not east_claim
        or minute == job_name
        or not re.fullmatch(r"[1-9][0-9]{6,9}", minute)
    ):
        raise ValueError("The scheduled mirror Job identity is invalid.")
    scheduled_minute = int(minute)
    scheduled = datetime.fromtimestamp(scheduled_minute * 60, UTC)
    identity = json.dumps([namespace, east_claim, scheduled_minute]).encode()
    return f"{scheduled:%Y%m%dT%H%M%SZ}-{sha256(identity).hexdigest()[:32]}"


def safe_path(name: str) -> str:
    """Reject paths that checksum files cannot represent without ambiguity."""
    path = PurePosixPath(name)
    if (
        not path.parts
        or path.parts[0] == CONTROL
        or path.is_absolute()
        or any(p in {"", ".", ".."} for p in name.split("/"))
        or any(c in name for c in "\n\r\\")
        or path.as_posix() != name
    ):
        raise ValueError("The mirror path is unsafe or unsupported.")
    return name


type Fingerprint = tuple[int, int, int, int]
type InventoryRow = tuple[str, Fingerprint]
type ProofRow = tuple[str, Fingerprint, str, str | None, Fingerprint | None]
type PairedProof = tuple[InventoryRow, ProofRow, ProofRow]

# A supported filesystem path is bounded. This leaves room for JSON escapes.
_MAX_RECORD_BYTES = 65536
# A West Pod waits one round trip across the country for each East file identity that its
# client does not cache. On December 10 a probe read 120 identities each second with 8
# workers and 390 to 510 with 32. With 64 workers the rate varied from 460 to 800.
EAST_METADATA_WORKERS = 32


@dataclass(frozen=True)
class Shard:
    """Identify one report and its expected input manifest."""

    role: str
    slot: int
    claim: str
    plan: Path
    plan_sha256: str
    report: Path


def _read(path: Path) -> BinaryIO:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError("The proof input must be a regular file.")
        return os.fdopen(fd, "rb")
    except BaseException:
        os.close(fd)
        raise


def _lines(stream: BinaryIO) -> Iterator[bytes]:
    while block := stream.readline(_MAX_RECORD_BYTES):
        if not block.endswith(b"\n"):
            raise ValueError("The proof contains an incomplete or oversized row.")
        yield block


def _fields(value: Any, count: int) -> list[Any]:
    if not isinstance(value, list) or len(value) != count:
        raise ValueError("The proof row has the wrong shape.")
    return value


def _fingerprint(value: Any) -> Fingerprint:
    size, mtime, ctime, inode = _fields(value, 4)
    if (
        any(type(item) is not int for item in (size, mtime, ctime, inode))
        or min(size, inode) < 0
    ):
        raise ValueError("The proof fingerprint is invalid.")
    return size, mtime, ctime, inode


def _name(value: Any) -> str:
    if not isinstance(value, str):
        raise ValueError("The proof path must be a string.")
    return safe_path(value)


def _inventory(lines: Iterator[bytes]) -> Iterator[InventoryRow]:
    previous = ""
    for line in lines:
        name, fingerprint = _fields(json.loads(line), 2)
        name = _name(name)
        if name <= previous:
            raise ValueError("Inventory paths must have unique sorted names.")
        yield name, _fingerprint(fingerprint)
        previous = name


def _shard_rows(
    run: str, attempt: int, shard: Shard, manifest: BinaryIO, report: BinaryIO
) -> Iterator[ProofRow]:
    lines = _lines(report)
    first = next(lines, None)
    if first is None:
        raise ValueError("The shard report is empty.")
    header = _fields(json.loads(first), 7)
    identity = [1, run, attempt, shard.role, shard.slot, shard.claim, shard.plan_sha256]
    if header != identity or any(
        type(a) is not type(b) for a, b in zip(header, identity, strict=True)
    ):
        raise ValueError("The shard report and plan identity differ.")
    digest = sha256()

    def plan_lines() -> Iterator[bytes]:
        for line in _lines(manifest):
            digest.update(line)
            yield line

    for (name, expected), line in zip(_inventory(plan_lines()), lines, strict=True):
        path, state, checksum, observed = _fields(json.loads(line), 4)
        if _name(path) != name:
            raise ValueError("The report paths differ from the shard plan.")
        if state == "hashed":
            if not isinstance(checksum, str) or not SHA256.fullmatch(checksum):
                raise ValueError("The file checksum is invalid.")
            seen = _fingerprint(observed)
        elif state in ("missing", "changed") and checksum is None and observed is None:
            seen = None
        else:
            raise ValueError("The file proof outcome is invalid.")
        yield name, expected, state, checksum, seen
    if digest.hexdigest() != shard.plan_sha256:
        raise ValueError("The shard plan digest differs.")


def _roles(shards: Sequence[Shard], role: str) -> str:
    if not shards or {shard.slot for shard in shards} != set(range(len(shards))):
        raise ValueError("The shard slots are incomplete or duplicated.")
    claim = shards[0].claim
    if not claim or any(
        shard.role != role or shard.claim != claim or not SHA256.fullmatch(shard.plan_sha256)
        for shard in shards
    ):
        raise ValueError("The planned shard role, claim or digest is invalid.")
    return claim


def _check_destination(destination_root: Path, paired: PairedProof) -> PairedProof:
    (name, expected), source, destination = paired
    if source[:2] != (name, expected) or destination[:2] != (name, expected):
        raise ValueError("The shard reports do not cover the exact planned inventory.")
    if source[2] == "hashed" and source[4] != expected:
        raise ValueError("The source hash describes a different file identity.")
    if destination[2] == "changed":
        raise ValueError("The destination changed during verification.")
    if _identity(destination_root, name) != destination[4]:
        raise ValueError("The destination proof differs from the writer's file identity.")
    return paired


def _actions(
    proofs: Iterator[PairedProof],
    current: Iterator[InventoryRow],
) -> Iterator[tuple[str, str, int | None, str | None]]:
    latest = next(current, None)
    for (name, expected), source, destination in proofs:
        while latest is not None and latest[0] < name:
            yield latest[0], "recheck", None, None
            latest = next(current, None)
        if latest is None or latest[0] != name:
            yield name, "removed", None, None
            continue

        _, observed = latest
        latest = next(current, None)
        if observed != expected:
            yield name, "recheck", None, None
            continue
        if source[2] != "hashed" or source[3] is None:
            raise ValueError("An unchanged source path lacks a complete hash.")

        destination_id = destination[4]
        matches = (
            destination[2] == "hashed"
            and destination_id is not None
            and destination_id[0] == expected[0]
            and destination[3] == source[3]
        )
        yield name, "verified" if matches else "repair", expected[0], source[3]

    if latest is not None:
        yield latest[0], "recheck", None, None
    for name, _ in current:
        yield name, "recheck", None, None


def merge_proofs(
    run: str,
    attempt: int,
    planned: Path,
    current: Path,
    west: Sequence[Shard],
    east: Sequence[Shard],
    output: Path,
    destination_root: Path,
) -> dict[str, int]:
    """Write only a fully validated reconciliation result.

    The caller owns the destination lock during inventory and proof collection.
    The output contains actions for every path. The caller applies repairs and
    verifies them before publishing a mirror receipt.
    """
    if not RUN_ID.fullmatch(run) or type(attempt) is not int or attempt < 1:
        raise ValueError("Run or verification attempt is invalid.")
    if _roles(west, "west") == _roles(east, "east"):
        raise ValueError("The source and mirror claim must be distinct.")
    sources = [
        planned,
        current,
        *(path for shard in (*west, *east) for path in (shard.plan, shard.report)),
    ]
    if output.resolve() in {path.resolve() for path in sources}:
        raise ValueError("The result must not replace a proof input.")

    totals = dict(verified=0, repair=0, recheck=0, removed=0)
    temporary = None
    try:
        with (
            ExitStack() as stack,
            ThreadPoolExecutor(max_workers=EAST_METADATA_WORKERS) as workers,
            NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                newline="\n",
                dir=output.parent,
                suffix=".incoming",
                delete=False,
            ) as stream,
        ):
            temporary = Path(stream.name)

            def source_rows(shards: Sequence[Shard]) -> Iterator[ProofRow]:
                return merge(
                    *(
                        _shard_rows(
                            run,
                            attempt,
                            shard,
                            stack.enter_context(_read(shard.plan)),
                            stack.enter_context(_read(shard.report)),
                        )
                        for shard in shards
                    ),
                    key=lambda row: row[0],
                )

            paired = zip(
                _inventory(_lines(stack.enter_context(_read(planned)))),
                source_rows(west),
                source_rows(east),
                strict=True,
            )
            checked = workers.map(
                partial(_check_destination, destination_root),
                paired,
                buffersize=EAST_METADATA_WORKERS,
            )
            current_rows = _inventory(_lines(stack.enter_context(_read(current))))
            for row in _actions(checked, current_rows):
                totals[row[1]] += 1
                stream.write(json.dumps(row, ensure_ascii=True, separators=(",", ":")) + "\n")
            stream.flush()
            os.fsync(stream.fileno())

        os.replace(temporary, output)
        return totals
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


@dataclass(frozen=True)
class RelayConfig:
    """Bind a copy and its readers to a unique session, claims, and slot counts."""

    run: str
    west_claim: str
    east_claim: str
    west_readers: int
    east_readers: int
    timeout: float
    writer_uid: str | None = None

    def __post_init__(self) -> None:
        if (
            not RUN_ID.fullmatch(self.run)
            or not self.west_claim
            or not self.east_claim
            or self.west_claim == self.east_claim
            or min(self.west_readers, self.east_readers) < 1
            or not 0 < self.timeout < float("inf")
        ):
            raise ValueError("The verification relay configuration is invalid.")


def _row(name: str, info: Mapping[str, int]) -> tuple[str, Fingerprint]:
    return name, (info["size"], info["mtime_ns"], info["ctime_ns"], info["inode"])


def _encode(row: object) -> str:
    return json.dumps(row, ensure_ascii=True, separators=(",", ":")) + "\n"


def _digest(path: Path) -> str:
    digest = sha256()
    with _read(path) as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _publish(path: Path, rows: Iterable[object]) -> None:
    private = path.with_name(f".{path.name}-{uuid4().hex}.incoming")
    try:
        with private.open("x", encoding="utf-8", newline="\n") as stream:
            for row in rows:
                stream.write(_encode(row))
            stream.flush()
            os.fsync(stream.fileno())
        os.link(private, path, follow_symlinks=False)
    finally:
        private.unlink(missing_ok=True)
    fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _wait(deadline: float, message: str) -> None:
    remaining = deadline - monotonic()
    if remaining <= 0:
        raise TimeoutError(message)
    sleep(min(0.25, remaining))


def _partition(directory: Path, role: str, slot: int, claim: str, pin: str) -> Shard:
    prefix = f"{role}-{slot}"
    return Shard(
        role, slot, claim, directory / f"{prefix}.plan", pin, directory / f"{prefix}.report"
    )


class VerificationRelay:
    """Coordinate read-only workers while the copy holds the destination lock."""

    def __init__(self, destination: Path, config: RelayConfig) -> None:
        directory = destination / CONTROL / "verification"
        self.destination = destination
        self.directory = directory.resolve() / config.run
        self.config = config
        self.deadline = monotonic() + config.timeout
        if directory.is_symlink():
            raise ValueError("The verification relay must be a directory.")
        directory.mkdir(exist_ok=True)
        self.directory.mkdir()
        binding: tuple[str, ...] = (config.run, config.east_claim, uuid4().hex)
        if config.writer_uid is not None:
            binding += (config.writer_uid,)
        _publish(self.directory / "binding.json", (binding,))

    def collect(
        self, pending: Mapping[str, Mapping[str, int]], attempt: int, available_bytes: int
    ) -> tuple[Path, list[Shard], list[Shard]]:
        """Publish the frozen assignments and wait for every identified report."""
        # Bound three input rows and two report rows per path. Each row also
        # carries up to four filesystem integers, a checksum, and punctuation.
        budget = sum(5 * len(_encode(name).encode("utf-8")) + 640 for name in pending)
        if budget >= available_bytes:
            raise RuntimeError("The verification relay has insufficient free space.")
        directory = self.directory / str(attempt)
        directory.mkdir()
        planned = directory / "planned.jsonl"
        roles = {
            "west": (self.config.west_readers, self.config.west_claim),
            "east": (self.config.east_readers, self.config.east_claim),
        }
        assigned = {}
        slots: dict[str, list[Shard]] = {}
        with ExitStack() as stack:
            all_rows = stack.enter_context(planned.open("x", encoding="utf-8", newline="\n"))
            totals = {role: [0] * count for role, (count, _) in roles.items()}
            for role, (count, claim) in roles.items():
                assigned[role] = [
                    stack.enter_context(
                        _partition(directory, role, slot, claim, "").plan.open(
                            "x", encoding="utf-8", newline="\n"
                        )
                    )
                    for slot in range(count)
                ]
            for name in sorted(pending):
                encoded = _encode(_row(name, pending[name]))
                all_rows.write(encoded)
                size = pending[name]["size"]
                for role, sizes in totals.items():
                    slot = min(range(len(sizes)), key=sizes.__getitem__)
                    assigned[role][slot].write(encoded)
                    sizes[slot] += size

        ready: dict[str, list[dict[str, str]]] = {}
        for role, (count, claim) in roles.items():
            slots[role] = []
            for slot in range(count):
                manifest = _partition(directory, role, slot, claim, "").plan
                slots[role].append(_partition(directory, role, slot, claim, _digest(manifest)))
            ready[role] = [
                {"claim": part.claim, "pin": part.plan_sha256} for part in slots[role]
            ]
        _publish(directory / "ready.json", (ready,))
        reports = [part.report for parts in slots.values() for part in parts]
        while not all(report.exists() for report in reports):
            _wait(
                self.deadline, "The verification relay did not receive all checksum reports."
            )
        if monotonic() > self.deadline:
            raise TimeoutError("The checksum reports arrived after the relay deadline.")
        return planned, slots["west"], slots["east"]

    def finish(self) -> None:
        """Release the readers after all required proofs have been consumed."""
        _publish(self.directory / "finished.json", (True,))


@contextmanager
def relay_session(
    destination: Path, config: RelayConfig | None
) -> Iterator[VerificationRelay | None]:
    """Close the selected relay on success or failure without reusing a session."""
    if config is None:
        yield None
        return
    relay = VerificationRelay(destination, config)
    try:
        yield relay
    except BaseException:
        with suppress(OSError):
            _publish(relay.directory / "finished.json", (False,))
        raise


def reconcile(
    relay: VerificationRelay,
    plan: tuple[Path, list[Shard], list[Shard]],
    attempt: int,
    current: Mapping[str, Mapping[str, int]],
    workspace: Path,
) -> tuple[dict[str, dict[str, str | int]], list[str]]:
    """Return stable West checksums and the paths the writer must repair."""
    planned, west, east = plan
    latest, actions = workspace / "current.jsonl", workspace / "actions.jsonl"
    with latest.open("w", encoding="utf-8", newline="\n") as stream:
        for name in sorted(current):
            stream.write(_encode(_row(name, current[name])))
    merge_proofs(
        relay.config.run, attempt, planned, latest, west, east, actions, relay.destination
    )
    checked: dict[str, dict[str, str | int]] = {}
    repairs = []
    with _read(actions) as stream:
        for line in _lines(stream):
            name, action, size, checksum = json.loads(line)
            if action in ("verified", "repair"):
                checked[name] = {"size": size, "sha256": checksum}
                if action == "repair":
                    repairs.append(name)
    return checked, repairs


def _identity(root: Path, name: str) -> Fingerprint | None:
    path = root / name
    try:
        if path.resolve(strict=True) != path:
            raise ValueError("A verification path passes through a symbolic link.")
        info = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("A verification path is not a regular file.")
    return info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_ino


def _reader_fingerprints(
    root: Path, expected: Mapping[str, Fingerprint], role: str
) -> Iterator[tuple[str, Fingerprint | None]]:
    """Read in plan order with limited concurrent East metadata requests."""
    if role != "east":
        for name in expected:
            yield name, _identity(root, name)
        return

    with ThreadPoolExecutor(max_workers=EAST_METADATA_WORKERS) as workers:
        checks = workers.map(
            partial(_identity, root), expected, buffersize=EAST_METADATA_WORKERS
        )
        yield from zip(expected, checks, strict=True)


def _hash_report(root: Path, run: str, attempt: int, shard: Shard, deadline: float) -> None:
    if _digest(shard.plan) != shard.plan_sha256:
        raise ValueError("The reader's assignment digest differs.")
    with _read(shard.plan) as plan_stream:
        expected = dict(_inventory(_lines(plan_stream)))
    fingerprints = {}
    for name, actual in _reader_fingerprints(root, expected, shard.role):
        if actual is not None and (shard.role == "east" or actual == expected[name]):
            fingerprints[name] = actual

    observed: dict[str, str] = {}
    if fingerprints:
        with TemporaryDirectory(prefix="mirror-proof-reader-") as path:
            scratch = Path(path)
            selection, report = scratch / "selection.txt", scratch / "hashes.txt"
            with selection.open("x", encoding="utf-8", newline="\n") as selection_stream:
                for name in fingerprints:
                    selection_stream.write(name + "\n")
            outcome = subprocess.run(
                [
                    "rclone",
                    "hashsum",
                    "SHA256",
                    str(root),
                    "--files-from-raw",
                    str(selection),
                    "--output-file",
                    str(report),
                    "--checkers",
                    "32",
                    "--config",
                    os.devnull,
                ],
                check=False,
                timeout=max(0.01, deadline - monotonic()),
            )
            if outcome.returncode not in {0, 1, 3, 4, 5, 6} or not report.is_file():
                outcome.check_returncode()
                raise ValueError("The reader did not produce a checksum report.")
            with report.open(encoding="utf-8") as report_stream:
                for line in report_stream:
                    checksum, separator, name = line.removesuffix("\n").partition("  ")
                    if (
                        not separator
                        or not SHA256.fullmatch(checksum)
                        or name not in fingerprints
                        or name in observed
                    ):
                        raise ValueError("The reader checksum rows are invalid.")
                    observed[name] = checksum
            if outcome.returncode and observed.keys() == fingerprints.keys():
                outcome.check_returncode()

    def proofs() -> Iterator[object]:
        yield [1, run, attempt, shard.role, shard.slot, shard.claim, shard.plan_sha256]
        for name, actual in _reader_fingerprints(root, expected, shard.role):
            if name not in fingerprints:
                yield [name, "missing" if actual is None else "changed", None, None]
            elif actual != fingerprints[name]:
                yield [name, "changed", None, None]
            elif name in observed:
                yield [name, "hashed", observed[name], actual]
            else:
                raise ValueError("An unchanged reader path lacks a checksum.")

    _publish(shard.report, proofs())


def read_shards(
    root: Path,
    relay: Path,
    run: str,
    role: str,
    claim: str,
    slot: int,
    *,
    timeout: float,
    proof_round: int | None = None,
) -> None:
    """Publish assigned proofs until the copy closes or the requested round is ready."""
    if (
        not RUN_ID.fullmatch(run)
        or role not in {"west", "east"}
        or not claim
        or slot < 0
        or not 0 < timeout < float("inf")
        or (proof_round is not None and (type(proof_round) is not int or proof_round < 1))
    ):
        raise ValueError("The reader identity is invalid.")
    root = root.resolve(strict=True)
    session = relay.resolve(strict=True) / run
    deadline = monotonic() + timeout
    attempt = 1
    while True:
        if session.is_symlink():
            raise ValueError("The relay session must not be a symbolic link.")
        closed = session / "finished.json"
        writer_closed = closed.exists()
        if writer_closed:
            with _read(closed) as stream:
                if json.load(stream) is not True:
                    raise RuntimeError(
                        "The mirror writer closed without completing verification."
                    )
            if proof_round is None:
                return
        directory = session / str(attempt)
        request = directory / "ready.json"
        if not request.exists():
            if writer_closed:
                raise RuntimeError(
                    "The mirror writer closed before publishing this assignment."
                )
            _wait(deadline, "The verification relay did not publish an assignment.")
            continue
        if directory.is_symlink():
            raise ValueError("The verification attempt must be a directory.")
        if role == "east":
            marker = root / CONTROL / "verification" / run / "binding.json"
            try:
                matches = _digest(marker) == _digest(session / "binding.json")
            except FileNotFoundError:
                matches = False
            if not matches:
                raise ValueError("The East reader did not mount the writer's destination.")
        with _read(request) as stream:
            entries = json.load(stream)[role]
        identity = entries[slot]
        pin = identity["pin"]
        if identity["claim"] != claim or not SHA256.fullmatch(pin):
            raise ValueError("The reader claim or assignment digest differs.")
        shard = _partition(directory, role, slot, claim, pin)
        if not shard.report.exists():
            if writer_closed:
                raise RuntimeError("The closed relay is missing a checksum report.")
            if proof_round is not None and attempt < proof_round:
                raise RuntimeError("An earlier checksum report is missing.")
            _hash_report(root, run, attempt, shard, deadline)
        else:
            with _read(shard.plan) as manifest, _read(shard.report) as report:
                for _ in _shard_rows(run, attempt, shard, manifest, report):
                    pass
        if attempt == proof_round:
            return
        attempt += 1
