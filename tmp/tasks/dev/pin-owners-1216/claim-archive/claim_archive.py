"""Archive retained PostgreSQL claims to West S3 and prove each copy by readback.

Each claim mounted read-only under /claims/<claim> becomes one tar stream of its top-level
entries. The ext4 lost+found folder is root-only and holds no PostgreSQL file, so it stays
out. age encrypts the stream to the recovery recipient and to a readback identity that exists
only in this Pod.
After the upload, the Pod reads the object back from S3, decrypts it with the readback
identity, and requires the same ciphertext hash, the same tar hash, and the same entry count.
A JSON receipt beside each archive records the result. The script never prints credentials.
"""

import datetime
import hashlib
import json
import os
import subprocess
import sys
import threading
import time

CHUNK = 1 << 20
BUCKET = "ihv-cenic"
WEST_ENDPOINTS = {"http://rook-ceph-rgw-nautiluss3.rook", "https://s3-west.nrp-nautilus.io"}
READBACK_IDENTITY = "/work/readback-identity.txt"
CLAIMS_ROOT = "/claims"
SKIPPED = {"lost+found"}


class Digest:
    """Count and hash the bytes that pass one point of a stream."""

    def __init__(self):
        self.sha = hashlib.sha256()
        self.size = 0

    def add(self, data):
        self.sha.update(data)
        self.size += len(data)


class DigestReader:
    """Give boto3 a file object that hashes each byte it reads."""

    def __init__(self, stream):
        self.stream = stream
        self.digest = Digest()

    def read(self, size=-1):
        data = self.stream.read(size if size and size > 0 else CHUNK)
        self.digest.add(data)
        return data


def pump(source, sink, digest, errors, sink_can_stop=False):
    """Copy source to sink and hash it; a listing sink may stop before the stream ends."""
    try:
        while True:
            data = source.read(CHUNK)
            if not data:
                break
            digest.add(data)
            if sink is not None:
                try:
                    sink.write(data)
                except BrokenPipeError:
                    if not sink_can_stop:
                        raise
                    sink = None
    except Exception as exc:  # reported by the caller, which then fails the claim
        errors.append(repr(exc))
    finally:
        if sink is not None:
            try:
                sink.close()
            except BrokenPipeError:
                pass


def tree_counts(root, members):
    """Return the tar entry count of the members and the bytes of their regular files."""
    entries, file_bytes = 0, 0

    def fail(exc):
        raise exc

    for member in members:
        top = os.path.join(root, member)
        entries += 1
        if os.path.isdir(top) and not os.path.islink(top):
            for dirpath, dirnames, filenames in os.walk(top, onerror=fail):
                entries += len(dirnames) + len(filenames)
                for name in filenames:
                    path = os.path.join(dirpath, name)
                    if not os.path.islink(path):
                        file_bytes += os.lstat(path).st_size
        elif not os.path.islink(top):
            file_bytes += os.lstat(top).st_size
    return entries, file_bytes


def require_absent(s3, key):
    """Stop when the key exists, so a run never replaces an archive."""
    from botocore.exceptions import ClientError

    try:
        s3.head_object(Bucket=BUCKET, Key=key)
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") in {"404", "NoSuchKey", "NotFound"}:
            return
        raise
    sys.exit(f"{key} already exists.")


def upload_archive(s3, transfer, root, members, key, recipients):
    """Stream tar through age into S3 and return the tar and ciphertext digests."""
    age_args = ["age"]
    for recipient in recipients:
        age_args += ["-r", recipient]
    tar = subprocess.Popen(["tar", "-C", root, "-cf", "-", *members], stdout=subprocess.PIPE)
    age = subprocess.Popen(age_args, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    plain, errors = Digest(), []
    feeder = threading.Thread(target=pump, args=(tar.stdout, age.stdin, plain, errors))
    feeder.start()
    cipher = DigestReader(age.stdout)
    try:
        s3.upload_fileobj(cipher, BUCKET, key, Config=transfer, ExtraArgs={"ACL": "private"})
    except BaseException:
        tar.kill()
        age.kill()
        feeder.join()
        raise
    feeder.join()
    codes = (tar.wait(), age.wait())
    if codes != (0, 0) or errors:
        sys.exit(f"Archive of {key} failed: tar and age exit {codes}, errors {errors}.")
    return plain, cipher.digest


def read_back(s3, key):
    """Read the object from S3, decrypt it, list it, and return the three results."""
    body = s3.get_object(Bucket=BUCKET, Key=key)["Body"]
    decrypt = subprocess.Popen(
        ["age", "-d", "-i", READBACK_IDENTITY], stdin=subprocess.PIPE, stdout=subprocess.PIPE
    )
    listing = subprocess.Popen(
        ["tar", "-tf", "-"], stdin=subprocess.PIPE, stdout=subprocess.PIPE
    )
    cipher, plain, errors = Digest(), Digest(), []
    threads = [
        threading.Thread(target=pump, args=(body, decrypt.stdin, cipher, errors)),
        threading.Thread(
            target=pump, args=(decrypt.stdout, listing.stdin, plain, errors, True)
        ),
    ]
    for thread in threads:
        thread.start()
    entries = sum(1 for _ in listing.stdout)
    for thread in threads:
        thread.join()
    codes = (decrypt.wait(), listing.wait())
    if codes != (0, 0) or errors:
        sys.exit(f"Readback of {key} failed: age and tar exit {codes}, errors {errors}.")
    return cipher, plain, entries


def archive_claim(s3, transfer, context, claim):
    """Archive one claim, prove it by readback, and write its receipt."""
    root = f"{CLAIMS_ROOT}/{claim}"
    key = f"{context['prefix']}/{claim}-{context['stamp']}.tar.age"
    receipt_key = f"{context['prefix']}/{claim}-{context['stamp']}.json"
    require_absent(s3, key)
    require_absent(s3, receipt_key)
    stats = os.statvfs(root)
    used_bytes = (stats.f_blocks - stats.f_bfree) * stats.f_frsize
    names = sorted(os.listdir(root))
    members = [name for name in names if name not in SKIPPED]
    skipped = [name for name in names if name in SKIPPED]
    if not members:
        sys.exit(f"{claim} has no entry to archive.")
    entries, file_bytes = tree_counts(root, members)
    print(
        f"{claim}: {entries} entries, {file_bytes} file bytes, {used_bytes} used bytes",
        flush=True,
    )
    started = time.monotonic()
    plain, cipher = upload_archive(
        s3, transfer, root, members, key, [context["recipient"], context["readback_recipient"]]
    )
    upload_seconds = round(time.monotonic() - started, 1)
    stored = s3.head_object(Bucket=BUCKET, Key=key)["ContentLength"]
    if stored != cipher.size:
        sys.exit(f"{key} holds {stored} bytes; the upload sent {cipher.size}.")
    print(f"{claim}: uploaded {cipher.size} bytes in {upload_seconds} s", flush=True)
    started = time.monotonic()
    back_cipher, back_plain, listed = read_back(s3, key)
    readback_seconds = round(time.monotonic() - started, 1)
    checks = {
        "ciphertext_sha256": back_cipher.sha.hexdigest() == cipher.sha.hexdigest(),
        "ciphertext_bytes": back_cipher.size == cipher.size,
        "tar_sha256": back_plain.sha.hexdigest() == plain.sha.hexdigest(),
        "tar_bytes": back_plain.size == plain.size,
        "entries": listed == entries,
    }
    receipt = {
        "cluster": context["cluster"],
        "claim": claim,
        "claim_uid": context["claim_uids"][claim],
        "key": key,
        "created": context["stamp"],
        "pod": os.environ.get("POD_NAME", ""),
        "node": os.environ.get("NODE_NAME", ""),
        "used_bytes": used_bytes,
        "file_bytes": file_bytes,
        "entries": entries,
        "members": members,
        "skipped": skipped,
        "listed_entries": listed,
        "tar_bytes": plain.size,
        "tar_sha256": plain.sha.hexdigest(),
        "encrypted_bytes": cipher.size,
        "encrypted_sha256": cipher.sha.hexdigest(),
        "recipient": context["recipient"],
        "upload_seconds": upload_seconds,
        "readback_seconds": readback_seconds,
        "checks": checks,
        "passed": all(checks.values()),
    }
    encoded = json.dumps(receipt, indent=2, sort_keys=True).encode()
    s3.put_object(Bucket=BUCKET, Key=receipt_key, Body=encoded, ACL="private")
    print("RECEIPT " + json.dumps(receipt, sort_keys=True), flush=True)
    return receipt["passed"]


def main():
    """Archive each claim in CLAIMS for CLUSTER, and exit 1 when one check fails."""
    import boto3
    from boto3.s3.transfer import TransferConfig
    from botocore.config import Config

    endpoint = os.environ["S3_ENDPOINT_URL"]
    if endpoint not in WEST_ENDPOINTS:
        sys.exit("Expected the West S3 endpoint.")
    s3 = boto3.client(
        "s3",
        endpoint_url=endpoint,
        config=Config(
            connect_timeout=10,
            read_timeout=120,
            retries={"max_attempts": 5},
            s3={"addressing_style": "path"},
        ),
    )
    transfer = TransferConfig(multipart_chunksize=64 * CHUNK, max_concurrency=4)
    with open("/backup-recipient/recipient.txt") as handle:
        recipient = handle.read().strip()
    subprocess.run(["age-keygen", "-o", READBACK_IDENTITY], check=True, capture_output=True)
    readback_recipient = subprocess.run(
        ["age-keygen", "-y", READBACK_IDENTITY], check=True, capture_output=True, text=True
    ).stdout.strip()
    cluster = os.environ["CLUSTER"]
    context = {
        "cluster": cluster,
        "claim_uids": json.loads(os.environ["CLAIM_UIDS"]),
        "prefix": f"_backups/map-postgis-retained-claims/{cluster}",
        "recipient": recipient,
        "readback_recipient": readback_recipient,
        "stamp": datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
    }
    try:
        results = [
            archive_claim(s3, transfer, context, claim)
            for claim in os.environ["CLAIMS"].split()
        ]
    finally:
        os.remove(READBACK_IDENTITY)
    print(f"{cluster}: {sum(results)} of {len(results)} claims passed", flush=True)
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
