"""Run one shared-media mirror copy, one proof reader, or one independent readback.

`shared_media_writer` copies and proves the files. This module reads a published receipt
back from the destination alone, and its command line starts each role.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import UTC, datetime
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
from typing import TYPE_CHECKING, Any


if TYPE_CHECKING or __package__:
    from storage.recovery.mirror import shared_media_destination as dest
    from storage.recovery.mirror import shared_media_verification as verification
    from storage.recovery.mirror.shared_media_records import (
        CONTROL,
        RUN_ID,
        SHA256,
        safe_path,
        scheduled_session,
    )
    from storage.recovery.mirror import shared_media_writer as writer
else:
    import shared_media_destination as dest
    import shared_media_verification as verification
    from shared_media_records import CONTROL, RUN_ID, SHA256, safe_path, scheduled_session
    import shared_media_writer as writer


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
    with dest.destination_lock(destination, shared=True) as lock:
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
                staged = dest.stage_checksums(hashes, files)
                # Reload the authenticated paths after rclone releases its memory.
                del files
                dest.compare_checksums(destination, hashes, staged, workspace, lock.fileno())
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
    parser.add_argument(
        "--proof-batch-seconds", type=float, default=writer.PROOF_BATCH_SECONDS
    )
    parser.add_argument("--proof-batch-files", type=int, default=writer.PROOF_BATCH_FILES)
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
            session = scheduled_session(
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
        writer.copy_media(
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
