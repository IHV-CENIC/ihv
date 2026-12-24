"""Archive retained claims to West S3 in a Pod, and prove each copy by readback.

A Job of ``storage/recovery/protection/claim_archive_job.py`` runs it in the image
``ihv-alert-audit-backup``, with each claim mounted read-only at ``/claims/CLAIM``::

    python3 -m storage.recovery.protection.claim_archive --set NAME --prefix PREFIX
        --claim CLAIM=UID [--claim CLAIM=UID ...]

For each claim in order:

1. tar streams the top-level entries of the claim. The ext4 ``lost+found`` folder is root-only
   and holds no data, so it stays out.
2. age encrypts the stream to the recovery recipient in ``RECIPIENT`` and to a readback
   identity that exists only in the memory volume of the Pod.
3. The object goes to ``PREFIX/NAME/CLAIM-STAMP.tar.age`` in West S3, from the S3 keys of the
   environment. A key that exists stops the claim, so a run never replaces an archive.
4. The Pod reads the object back, decrypts it with the readback identity, and lists it.
5. The ciphertext hash and size, the tar hash and size, and the entry count must agree.
6. A JSON receipt goes beside the archive, and a ``RECEIPT`` line goes to the log.

A claim that fails stops the run. The module archives and verifies only. It never deletes a
claim or an S3 object, and it never prints a credential. It imports only the standard library
and boto3, so the image stages this one file.

Exit status: 0 when each claim passes, 1 when a check or a call fails, and 2 for a usage error,
an endpoint that is not West, or a recipient that is not age.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time
from typing import IO, Any, Protocol, cast

MODULE = "storage.recovery.protection.claim_archive"
BUCKET = "ihv-cenic"
WEST_ENDPOINTS = {"http://rook-ceph-rgw-nautiluss3.rook", "https://s3-west.nrp-nautilus.io"}
CLAIMS_ROOT = Path("/claims")
READBACK_IDENTITY = Path("/work/readback-identity.txt")
SKIPPED = {"lost+found"}
CHUNK = 1 << 20
PREFIX = re.compile(r"_backups(/[a-z0-9][a-z0-9._-]*)+")
DNS_LABEL = re.compile(r"[a-z0-9]([-a-z0-9]{0,61}[a-z0-9])?")
RECEIPT_MARK = "RECEIPT "


class S3Client(Protocol):
    """The calls of a boto3 S3 client that the archive uses."""

    def head_object(self, *, Bucket: str, Key: str) -> dict[str, Any]: ...

    def get_object(self, *, Bucket: str, Key: str) -> dict[str, Any]: ...

    def put_object(self, *, Bucket: str, Key: str, Body: bytes, ACL: str) -> Any: ...

    def upload_fileobj(
        self, Fileobj: Any, Bucket: str, Key: str, Config: Any = None, ExtraArgs: Any = None
    ) -> None: ...


class ArchiveError(RuntimeError):
    """A claim that cannot be archived, or a stream that failed."""


class Digest:
    """Count and hash the bytes that pass one point of a stream."""

    def __init__(self) -> None:
        self.sha = hashlib.sha256()
        self.size = 0

    def add(self, data: bytes) -> None:
        """Add the bytes of one read."""

        self.sha.update(data)
        self.size += len(data)

    def hexdigest(self) -> str:
        """Return the SHA-256 of the bytes so far."""

        return self.sha.hexdigest()


class DigestReader:
    """Give boto3 a file object that hashes each byte that it reads."""

    def __init__(self, stream: IO[bytes]) -> None:
        self.stream = stream
        self.digest = Digest()

    def read(self, size: int = -1) -> bytes:
        """Read at most ``size`` bytes, or one chunk, and hash them."""

        data = self.stream.read(size if size and size > 0 else CHUNK)
        self.digest.add(data)
        return data


def age_encrypt(recipients: Sequence[str]) -> list[str]:
    """Return the age command that encrypts standard input to each recipient."""

    return ["age", *(word for recipient in recipients for word in ("-r", recipient))]


def age_decrypt(identity: Path) -> list[str]:
    """Return the age command that decrypts standard input with the identity file."""

    return ["age", "-d", "-i", str(identity)]


def age_identity(identity: Path) -> str:
    """Write a new age identity to ``identity``, and return its public recipient."""

    subprocess.run(["age-keygen", "-o", str(identity)], check=True, capture_output=True)
    return subprocess.run(
        ["age-keygen", "-y", str(identity)], check=True, capture_output=True, text=True
    ).stdout.strip()


@dataclass(frozen=True)
class Cipher:
    """The commands that encrypt, decrypt, and make the readback identity.

    The defaults run age. Tests give other commands, so they need no age binary.
    """

    encrypt: Callable[[Sequence[str]], list[str]] = age_encrypt
    decrypt: Callable[[Path], list[str]] = age_decrypt
    keygen: Callable[[Path], str] = age_identity


def pump(
    source: IO[bytes],
    sink: IO[bytes] | None,
    digest: Digest,
    errors: list[str],
    sink_can_stop: bool = False,
) -> None:
    """Copy source to sink and hash each byte. A listing sink can stop before the end."""

    try:
        while data := source.read(CHUNK):
            digest.add(data)
            if sink is None:
                continue
            try:
                sink.write(data)
            except BrokenPipeError:
                if not sink_can_stop:
                    raise
                sink = None
    except Exception as error:  # The caller reports it and fails the claim.
        errors.append(repr(error))
    finally:
        if sink is not None:
            try:
                sink.close()
            except BrokenPipeError:
                pass


def tree_counts(root: Path, members: Iterable[str]) -> tuple[int, int]:
    """Return the tar entry count of the members and the bytes of their regular files."""

    entries, file_bytes = 0, 0

    def fail(error: OSError) -> None:
        raise error

    for member in members:
        top = root / member
        entries += 1
        if top.is_dir() and not top.is_symlink():
            for folder, folders, files in os.walk(top, onerror=fail):
                entries += len(folders) + len(files)
                for name in files:
                    path = Path(folder) / name
                    if not path.is_symlink():
                        file_bytes += path.lstat().st_size
        elif not top.is_symlink():
            file_bytes += top.lstat().st_size
    return entries, file_bytes


def require_absent(s3: S3Client, key: str) -> None:
    """Raise when the key exists, so a run never replaces an archive."""

    from botocore.exceptions import ClientError

    try:
        s3.head_object(Bucket=BUCKET, Key=key)
    except ClientError as error:
        if error.response.get("Error", {}).get("Code") in {"404", "NoSuchKey", "NotFound"}:
            return
        raise
    raise ArchiveError(f"{key} already exists.")


def upload(
    s3: S3Client,
    transfer: Any,
    root: Path,
    members: Sequence[str],
    key: str,
    encrypt: list[str],
) -> tuple[Digest, Digest]:
    """Stream tar through the cipher into S3, and return the tar and ciphertext digests."""

    tar = subprocess.Popen(
        ["tar", "-C", str(root), "-cf", "-", *members], stdout=subprocess.PIPE
    )
    cipher = subprocess.Popen(encrypt, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    assert tar.stdout and cipher.stdin and cipher.stdout
    plain = Digest()
    errors: list[str] = []
    feeder = threading.Thread(target=pump, args=(tar.stdout, cipher.stdin, plain, errors))
    feeder.start()
    sent = DigestReader(cipher.stdout)
    try:
        s3.upload_fileobj(sent, BUCKET, key, Config=transfer, ExtraArgs={"ACL": "private"})
    except BaseException:
        tar.kill()
        cipher.kill()
        raise
    finally:
        feeder.join()
        codes = (tar.wait(), cipher.wait())
        tar.stdout.close()
        cipher.stdout.close()
    if codes != (0, 0) or errors:
        raise ArchiveError(f"The archive of {key} failed: exit {codes}, errors {errors}.")
    return plain, sent.digest


def read_back(s3: S3Client, key: str, decrypt: list[str]) -> tuple[Digest, Digest, int]:
    """Read the object, decrypt it, and list it. Return both digests and the entry count."""

    body = s3.get_object(Bucket=BUCKET, Key=key)["Body"]
    plain_out = subprocess.Popen(decrypt, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    listing = subprocess.Popen(
        ["tar", "-tf", "-"], stdin=subprocess.PIPE, stdout=subprocess.PIPE
    )
    assert plain_out.stdin and plain_out.stdout and listing.stdin and listing.stdout
    cipher, plain = Digest(), Digest()
    errors: list[str] = []
    threads = [
        threading.Thread(target=pump, args=(body, plain_out.stdin, cipher, errors)),
        threading.Thread(
            target=pump, args=(plain_out.stdout, listing.stdin, plain, errors, True)
        ),
    ]
    for thread in threads:
        thread.start()
    entries = sum(1 for _ in listing.stdout)
    for thread in threads:
        thread.join()
    codes = (plain_out.wait(), listing.wait())
    plain_out.stdout.close()
    listing.stdout.close()
    if codes != (0, 0) or errors:
        raise ArchiveError(f"The readback of {key} failed: exit {codes}, errors {errors}.")
    return cipher, plain, entries


@dataclass(frozen=True)
class Run:
    """The settings of one ``run`` in the Pod.

    Attributes:
        set_name: Name of the set, a folder below the prefix, such as the database cluster.
        prefix: S3 prefix below the bucket, such as ``_backups/thingsboard-retained-claims``.
        claim_uids: UID of each claim, by claim name.
        recipient: age recipient of the recovery key.
        readback: age recipient of the readback identity.
        stamp: UTC time of the run, in each key.
        root: Folder that holds one mount of each claim.
    """

    set_name: str
    prefix: str
    claim_uids: dict[str, str]
    recipient: str
    readback: str
    stamp: str
    root: Path = CLAIMS_ROOT


def archive_claim(
    s3: S3Client,
    transfer: Any,
    settings: Run,
    claim: str,
    cipher: Cipher,
    identity: Path,
) -> dict[str, Any]:
    """Archive one claim, prove it by readback, write its receipt, and return the receipt."""

    root = settings.root / claim
    base = f"{settings.prefix}/{settings.set_name}/{claim}-{settings.stamp}"
    key, receipt_key = f"{base}.tar.age", f"{base}.json"
    require_absent(s3, key)
    require_absent(s3, receipt_key)
    stats = os.statvfs(root)
    used_bytes = (stats.f_blocks - stats.f_bfree) * stats.f_frsize
    names = sorted(os.listdir(root))
    members = [name for name in names if name not in SKIPPED]
    if not members:
        raise ArchiveError(f"{claim} has no entry to archive.")
    entries, file_bytes = tree_counts(root, members)
    print(f"{claim}: {entries} entries, {file_bytes} file bytes, {used_bytes} used bytes")
    started = time.monotonic()
    encrypt = cipher.encrypt([settings.recipient, settings.readback])
    plain, sent = upload(s3, transfer, root, members, key, encrypt)
    upload_seconds = round(time.monotonic() - started, 1)
    stored = s3.head_object(Bucket=BUCKET, Key=key)["ContentLength"]
    if stored != sent.size:
        raise ArchiveError(f"{key} holds {stored} bytes. The upload sent {sent.size}.")
    print(f"{claim}: uploaded {sent.size} bytes in {upload_seconds} s")
    started = time.monotonic()
    back_cipher, back_plain, listed = read_back(s3, key, cipher.decrypt(identity))
    readback_seconds = round(time.monotonic() - started, 1)
    checks = {
        "ciphertext_sha256": back_cipher.hexdigest() == sent.hexdigest(),
        "ciphertext_bytes": back_cipher.size == sent.size,
        "tar_sha256": back_plain.hexdigest() == plain.hexdigest(),
        "tar_bytes": back_plain.size == plain.size,
        "entries": listed == entries,
    }
    receipt = {
        "set": settings.set_name,
        "claim": claim,
        "claim_uid": settings.claim_uids[claim],
        "key": key,
        "created": settings.stamp,
        "pod": os.environ.get("POD_NAME", ""),
        "node": os.environ.get("NODE_NAME", ""),
        "used_bytes": used_bytes,
        "file_bytes": file_bytes,
        "entries": entries,
        "members": members,
        "skipped": [name for name in names if name in SKIPPED],
        "listed_entries": listed,
        "tar_bytes": plain.size,
        "tar_sha256": plain.hexdigest(),
        "encrypted_bytes": sent.size,
        "encrypted_sha256": sent.hexdigest(),
        "recipient": settings.recipient,
        "upload_seconds": upload_seconds,
        "readback_seconds": readback_seconds,
        "checks": checks,
        "passed": all(checks.values()),
    }
    body = json.dumps(receipt, indent=2, sort_keys=True).encode()
    s3.put_object(Bucket=BUCKET, Key=receipt_key, Body=body, ACL="private")
    print(RECEIPT_MARK + json.dumps(receipt, sort_keys=True))
    return receipt


def archive_claims(
    s3: S3Client,
    transfer: Any,
    settings: Run,
    cipher: Cipher,
    identity: Path,
) -> int:
    """Archive each claim in order, and return 0 when each passes, else 1.

    A claim that fails stops the run, so the claims after it keep no partial state.
    """

    from botocore.exceptions import BotoCoreError, ClientError

    passed = 0
    for claim in settings.claim_uids:
        try:
            receipt = archive_claim(s3, transfer, settings, claim, cipher, identity)
        except (ArchiveError, OSError, BotoCoreError, ClientError) as error:
            print(f"{claim}: {error}", file=sys.stderr)
            break
        passed += receipt["passed"]
    total = len(settings.claim_uids)
    print(f"{settings.set_name}: {passed} of {total} claims passed")
    return 0 if passed == total else 1


def run_main(args: argparse.Namespace, cipher: Cipher | None = None) -> int:
    """Archive the claims of ``args`` with the S3 keys and recipient of the environment."""

    import boto3
    from boto3.s3.transfer import TransferConfig
    from botocore.config import Config

    cipher = cipher or Cipher()
    endpoint = os.environ.get("S3_ENDPOINT_URL", "")
    if endpoint not in WEST_ENDPOINTS:
        print("S3_ENDPOINT_URL must name the West S3 endpoint.", file=sys.stderr)
        return 2
    recipient = os.environ.get("RECIPIENT", "").strip()
    if not recipient.startswith("age1"):
        print("RECIPIENT must hold an age recipient.", file=sys.stderr)
        return 2
    s3 = cast(
        S3Client,
        boto3.client(
            "s3",
            endpoint_url=endpoint,
            config=Config(
                connect_timeout=10,
                read_timeout=120,
                retries={"max_attempts": 5},
                s3={"addressing_style": "path"},
            ),
        ),
    )
    transfer = TransferConfig(multipart_chunksize=64 * CHUNK, max_concurrency=4)
    identity = READBACK_IDENTITY
    try:
        try:
            readback = cipher.keygen(identity)
        except (OSError, subprocess.CalledProcessError) as error:
            print(f"The readback identity failed: {error}", file=sys.stderr)
            return 1
        settings = Run(
            set_name=args.set_name,
            prefix=args.prefix,
            claim_uids=dict(args.claim),
            recipient=recipient,
            readback=readback,
            stamp=datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ"),
        )
        return archive_claims(s3, transfer, settings, cipher, identity)
    finally:
        identity.unlink(missing_ok=True)


def dns_label(text: str) -> str:
    """Return a name that is a DNS label, the form of each claim name."""

    if DNS_LABEL.fullmatch(text) is None:
        raise argparse.ArgumentTypeError(
            f"{text} must be lowercase letters, digits, and hyphens, at most 63 characters."
        )
    return text


def claim_pair(text: str) -> tuple[str, str]:
    """Return the claim and the UID of a ``CLAIM=UID`` option."""

    claim, sep, uid = text.partition("=")
    if not sep or not uid:
        raise argparse.ArgumentTypeError(f"{text} is not CLAIM=UID.")
    return dns_label(claim), uid


def prefix(text: str) -> str:
    """Return an S3 prefix below ``_backups/``, without a slash at the end."""

    # Each folder starts with a letter or a digit, so no folder is . or ..
    if PREFIX.fullmatch(text) is None:
        raise argparse.ArgumentTypeError(f"{text} must be _backups/NAME, in lowercase.")
    return text


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    """Parse the command line of one archive run."""

    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--set", dest="set_name", required=True, type=dns_label)
    parser.add_argument("--prefix", required=True, type=prefix)
    parser.add_argument("--claim", action="append", required=True, type=claim_pair)
    args = parser.parse_args(argv)
    names = [claim for claim, _ in args.claim]
    if len(set(names)) != len(names):
        parser.error("Give each claim once.")
    return args


def main(argv: Sequence[str] | None = None) -> int:
    """Archive the claims of the command line, and return the exit status."""

    return run_main(parse_args(sys.argv[1:] if argv is None else argv))


if __name__ == "__main__":
    raise SystemExit(main())
