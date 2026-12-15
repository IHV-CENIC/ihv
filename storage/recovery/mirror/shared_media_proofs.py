"""Keep verified file proofs so that a later mirror run reads only changed files.

A proof says that one source file version and one destination file version had the same
SHA-256 digest. Each proof holds both file identities (size, mtime, ctime, and inode). A
later run reuses a proof only while both identities stay the same. A write changes the ctime,
so a rewrite with the same bytes and a restored mtime still makes the proof invalid. The
independent reader still reads every destination file against the published receipt.

The store is `.ihv-mirror/proofs.jsonl`. Only the writer changes it, while it holds the
exclusive destination lock. Each load rewrites the store with only the proofs that are still
current. Each verified batch then adds its proofs, so a run that stops at its deadline keeps
the finished batches.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import stat
from typing import TYPE_CHECKING, Any
from uuid import uuid4


if TYPE_CHECKING or __package__:
    from storage.recovery.mirror import shared_media_records as records
    from storage.recovery.mirror import shared_media_verification as verification
else:
    import shared_media_records as records
    import shared_media_verification as verification


STORE = f"{records.CONTROL}/proofs.jsonl"
_HEADER = b'{"schema":1}\n'
_MAX_LINE_BYTES = 65536

type _Proof = tuple[str, str, records.Fingerprint, bytes]


def _source_identity(row: Mapping[str, int]) -> records.Fingerprint:
    return row["size"], row["mtime_ns"], row["ctime_ns"], row["inode"]


def _destination_identity(destination: Path, name: str) -> records.Fingerprint | None:
    try:
        info = (destination / name).lstat()
    except (FileNotFoundError, NotADirectoryError):
        return None
    if not stat.S_ISREG(info.st_mode):
        return None
    return info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_ino


def _parse(line: bytes) -> tuple[str, str, records.Fingerprint, records.Fingerprint]:
    if not line.endswith(b"\n"):
        raise ValueError("The proof line is incomplete or oversized.")
    name, digest, source, destination = records.fields(json.loads(line), 4)
    if not isinstance(digest, str) or not records.SHA256.fullmatch(digest):
        raise ValueError("The proof digest is invalid.")
    source = records.fingerprint(source)
    destination = records.fingerprint(destination)
    if source[0] != destination[0]:
        raise ValueError("The proof sizes differ.")
    return records.path_field(name), digest, source, destination


def _stored(store: Path, files: Mapping[str, Mapping[str, int]]) -> Iterator[_Proof]:
    """Yield the stored proofs for the current source files, up to the first damaged line."""
    with records.open_regular(store) as stream:
        if stream.readline(len(_HEADER)) != _HEADER:
            raise ValueError("The proof store header is invalid.")
        while line := stream.readline(_MAX_LINE_BYTES):
            try:
                name, digest, source, destination = _parse(line)
            except (ValueError, RecursionError):
                # A stopped run can leave part of its last append, and a node failure can
                # leave zero bytes. Later runs check the files of the lost lines again.
                return
            row = files.get(name)
            if row is not None and _source_identity(row) == source:
                yield name, digest, destination, line


def _current(
    destination: Path, store: Path, files: Mapping[str, Mapping[str, int]]
) -> Iterator[_Proof]:
    """Yield stored proofs whose destination file also has the same identity."""

    def keep(proof: _Proof) -> _Proof | None:
        return proof if _destination_identity(destination, proof[0]) == proof[2] else None

    with ThreadPoolExecutor(max_workers=verification.EAST_METADATA_WORKERS) as workers:
        checked = workers.map(
            keep, _stored(store, files), buffersize=verification.EAST_METADATA_WORKERS * 8
        )
        yield from (proof for proof in checked if proof is not None)


def load_proofs(
    destination: Path, files: Mapping[str, Mapping[str, int]]
) -> dict[str, dict[str, Any]]:
    """Return the stored proofs that still describe the same source and destination files.

    The store keeps only these proofs after the call. A damaged line ends the store, and the
    proofs before it stay. An invalid header, or two digests for one file version, gives no
    proofs, so the run reads every file again. Call this under the exclusive destination
    lock, after the run has copied its changed files.
    """
    store = destination / STORE
    if store.is_symlink():
        raise ValueError("The proof store must not be a symbolic link.")
    temporary = store.with_name(f".{store.name}-{uuid4().hex}.incoming")
    proofs: dict[str, dict[str, Any]] = {}
    try:
        with temporary.open("xb") as output:
            output.write(_HEADER)
            try:
                if store.exists():
                    for name, digest, _, line in _current(destination, store, files):
                        known = proofs.get(name)
                        if known is not None:
                            if known["sha256"] != digest:
                                raise ValueError("The proof store has conflicting proofs.")
                            continue
                        proofs[name] = {"size": files[name]["size"], "sha256": digest}
                        output.write(line)
            except ValueError:
                proofs = {}
                output.seek(len(_HEADER))
                output.truncate()
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, store)
    finally:
        temporary.unlink(missing_ok=True)
    return proofs


def record_proofs(
    destination: Path,
    proofs: Mapping[str, Mapping[str, Any]],
    files: Mapping[str, Mapping[str, int]],
) -> None:
    """Add new proofs with the current identity of each destination file.

    Call this under the exclusive destination lock, after the destination comparison and
    while `files` still describes the hashed source versions. Call `load_proofs` first in
    the same run, because it creates the store.
    """
    names = sorted(proofs)
    fd = os.open(destination / STORE, os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW)
    with (
        os.fdopen(fd, "ab") as output,
        ThreadPoolExecutor(verification.EAST_METADATA_WORKERS) as workers,
    ):
        identities = workers.map(
            lambda name: _destination_identity(destination, name),
            names,
            buffersize=verification.EAST_METADATA_WORKERS * 8,
        )
        for name, identity in zip(names, identities, strict=True):
            # A file that changed after its comparison gets no proof.
            if identity is None or identity[0] != files[name]["size"]:
                continue
            row = [name, proofs[name]["sha256"], _source_identity(files[name]), identity]
            output.write(records.encode(row).encode("ascii"))
        output.flush()
        os.fsync(output.fileno())
