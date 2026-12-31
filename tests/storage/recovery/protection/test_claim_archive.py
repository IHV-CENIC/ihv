"""Check the claim archive in the Pod: tar, cipher, upload, readback, checks, and receipts."""

from __future__ import annotations

import argparse
import io
import json
import os
from pathlib import Path
import sys
from typing import Any

from botocore.exceptions import ClientError
import pytest

from storage.recovery.protection import claim_archive as archive

# Stand-in cipher: "encrypt" puts one byte before the stream, and "decrypt" takes it off. The
# ciphertext then differs from the tar, as with age, and a test needs no age binary.
ENCRYPT = "import sys; sys.stdout.buffer.write(b'X' + sys.stdin.buffer.read())"
DECRYPT = "import sys; data = sys.stdin.buffer.read(); sys.stdout.buffer.write(data[1:])"
FAIL = "import sys; sys.stdin.buffer.read(); sys.exit(3)"


class FakeS3:
    """Keep objects in memory and answer the calls of the archive like S3."""

    def __init__(self, *, flip_on_read: bool = False, short_head: bool = False) -> None:
        self.objects: dict[str, bytes] = {}
        self.flip_on_read = flip_on_read
        self.short_head = short_head

    def head_object(self, *, Bucket: str, Key: str) -> dict[str, Any]:
        """Return the size of a key, or raise the 404 of S3."""
        assert Bucket == archive.BUCKET
        if Key not in self.objects:
            raise ClientError({"Error": {"Code": "404"}}, "HeadObject")
        return {"ContentLength": len(self.objects[Key]) - self.short_head}

    def get_object(self, *, Bucket: str, Key: str) -> dict[str, Any]:
        """Return the body of a key, with its first byte changed when asked."""
        data = self.objects[Key]
        if self.flip_on_read:
            data = bytes([data[0] ^ 1]) + data[1:]
        return {"Body": io.BytesIO(data)}

    def put_object(self, *, Bucket: str, Key: str, Body: bytes, ACL: str) -> None:
        """Store a small object."""
        assert ACL == "private"
        self.objects[Key] = Body

    def upload_fileobj(
        self, Fileobj: Any, Bucket: str, Key: str, Config: Any = None, ExtraArgs: Any = None
    ) -> None:
        """Read the stream to its end, as the managed upload of boto3 does."""
        assert ExtraArgs == {"ACL": "private"}
        parts = []
        while data := Fileobj.read(7):
            parts.append(data)
        self.objects[Key] = b"".join(parts)


def stand_in_cipher(
    recipients_seen: list[list[str]], encrypt: str = ENCRYPT
) -> archive.Cipher:
    """Return a cipher of small Python commands that records the recipients it gets."""

    def encrypt_command(recipients: Any) -> list[str]:
        recipients_seen.append(list(recipients))
        return [sys.executable, "-c", encrypt]

    def keygen(identity: Path) -> str:
        identity.write_text("readback identity")
        return "age1readback"

    return archive.Cipher(
        encrypt=encrypt_command,
        decrypt=lambda identity: [sys.executable, "-c", DECRYPT],
        keygen=keygen,
    )


@pytest.fixture
def run_environment(monkeypatch) -> None:
    """Set the West endpoint, an age recipient, and stand-in S3 keys.

    Without keys, boto3 asks the cloud metadata service for credentials.
    """
    monkeypatch.setenv("S3_ENDPOINT_URL", "https://s3-west.nrp-nautilus.io")
    monkeypatch.setenv("RECIPIENT", "age1recovery")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test-key")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test-secret")


@pytest.fixture
def claims(tmp_path: Path) -> Path:
    """Return a claim root with one claim of a folder, a file, a link, and lost+found."""
    root = tmp_path / "claims"
    claim = root / "data-a-0"
    (claim / "pgdata" / "base").mkdir(parents=True)
    (claim / "pgdata" / "base" / "1").write_bytes(b"x" * 3000)
    (claim / "pgdata" / "PG_VERSION").write_text("18\n")
    (claim / "pgdata" / "current").symlink_to("base")
    (claim / "pgdata" / "latest").symlink_to("PG_VERSION")
    (claim / "lost+found").mkdir()
    (root / "data-b-0").mkdir()
    (root / "data-b-0" / "dump.rdb").write_bytes(b"valkey")
    return root


def settings(root: Path, *claims: str) -> archive.Run:
    """Return the settings of one run over the claims."""
    return archive.Run(
        set_name="tb",
        prefix="_backups/retained",
        claim_uids={claim: f"uid-{claim}" for claim in claims},
        recipient="age1recovery",
        readback="age1readback",
        stamp="20261224T050000Z",
        root=root,
    )


def test_archive_proves_each_claim_and_writes_its_receipt(claims, tmp_path, capsys):
    """Both claims pass, lost+found stays out, and each receipt sits beside its archive."""
    s3, seen = FakeS3(), []
    run = settings(claims, "data-a-0", "data-b-0")
    status = archive.archive_claims(s3, None, run, stand_in_cipher(seen), tmp_path / "id")
    assert status == 0
    assert seen == [["age1recovery", "age1readback"]] * 2
    key = "_backups/retained/tb/data-a-0-20261224T050000Z.tar.age"
    assert s3.objects[key].startswith(b"X")
    receipt = json.loads(s3.objects[key.removesuffix(".tar.age") + ".json"])
    assert receipt["passed"] is True
    assert set(receipt["checks"].values()) == {True}
    assert receipt["members"] == ["pgdata"]
    assert receipt["skipped"] == ["lost+found"]
    # pgdata, base, base/1, PG_VERSION, and the links current and latest.
    assert receipt["entries"] == receipt["listed_entries"] == 6
    assert receipt["file_bytes"] == 3003
    assert receipt["encrypted_bytes"] == receipt["tar_bytes"] + 1
    assert receipt["claim_uid"] == "uid-data-a-0"
    out = capsys.readouterr().out
    lines = [line for line in out.splitlines() if line.startswith("RECEIPT")]
    assert [json.loads(line.removeprefix("RECEIPT "))["claim"] for line in lines] == [
        "data-a-0",
        "data-b-0",
    ]
    assert "tb: 2 of 2 claims passed" in out


def test_a_changed_readback_fails_the_claim_and_the_run(claims, tmp_path, capsys):
    """A first byte that changes in S3 fails the ciphertext check, and the run exits 1."""
    s3 = FakeS3(flip_on_read=True)
    run = settings(claims, "data-a-0")
    assert archive.archive_claims(s3, None, run, stand_in_cipher([]), tmp_path / "id") == 1
    receipt = json.loads(s3.objects["_backups/retained/tb/data-a-0-20261224T050000Z.json"])
    assert receipt["passed"] is False
    assert receipt["checks"]["ciphertext_sha256"] is False
    assert receipt["checks"]["tar_sha256"] is True
    assert "tb: 0 of 1 claims passed" in capsys.readouterr().out


PADDED = "import sys; d = sys.stdin.buffer.read(); sys.stdout.buffer.write(d[1:] + bytes(512))"
EMPTY = "import sys; sys.stdin.buffer.read(); sys.stdout.buffer.write(bytes(1024))"


@pytest.mark.parametrize(
    ("decrypt", "failed"),
    [(PADDED, {"tar_sha256", "tar_bytes"}), (EMPTY, {"tar_sha256", "tar_bytes", "entries"})],
    ids=["padded-tar", "empty-tar"],
)
def test_a_readback_with_another_tar_fails_its_checks(claims, tmp_path, decrypt, failed):
    """A decrypted tar with other bytes or other entries fails those checks alone."""
    s3 = FakeS3()
    cipher = archive.Cipher(
        encrypt=lambda recipients: [sys.executable, "-c", ENCRYPT],
        decrypt=lambda identity: [sys.executable, "-c", decrypt],
    )
    run = settings(claims, "data-b-0")
    assert archive.archive_claims(s3, None, run, cipher, tmp_path / "id") == 1
    receipt = json.loads(s3.objects["_backups/retained/tb/data-b-0-20261224T050000Z.json"])
    assert {name for name, passed in receipt["checks"].items() if not passed} == failed


def test_an_existing_key_stops_the_run_before_any_upload(claims, tmp_path, capsys):
    """A run never replaces an archive, and the claims after a failure are not read."""
    s3 = FakeS3()
    taken = "_backups/retained/tb/data-a-0-20261224T050000Z.tar.age"
    s3.objects[taken] = b"old"
    run = settings(claims, "data-a-0", "data-b-0")
    assert archive.archive_claims(s3, None, run, stand_in_cipher([]), tmp_path / "id") == 1
    assert s3.objects == {taken: b"old"}
    captured = capsys.readouterr()
    assert f"{taken} already exists." in captured.err
    assert "tb: 0 of 2 claims passed" in captured.out


def test_a_receipt_key_that_exists_also_stops_the_claim(claims, tmp_path):
    """The receipt key is checked before the upload, like the archive key."""
    s3 = FakeS3()
    s3.objects["_backups/retained/tb/data-a-0-20261224T050000Z.json"] = b"{}"
    run = settings(claims, "data-a-0")
    assert archive.archive_claims(s3, None, run, stand_in_cipher([]), tmp_path / "id") == 1
    assert len(s3.objects) == 1


def test_a_stored_size_that_differs_fails_the_claim(claims, tmp_path, capsys):
    """S3 must hold the bytes that the upload sent."""
    run = settings(claims, "data-b-0")
    s3 = FakeS3(short_head=True)
    assert archive.archive_claims(s3, None, run, stand_in_cipher([]), tmp_path / "id") == 1
    assert "The upload sent" in capsys.readouterr().err


def test_a_cipher_that_fails_fails_the_claim(claims, tmp_path, capsys):
    """A cipher command that exits 3 stops the claim with its exit codes."""
    run = settings(claims, "data-b-0")
    cipher = stand_in_cipher([], encrypt=FAIL)
    assert archive.archive_claims(FakeS3(), None, run, cipher, tmp_path / "id") == 1
    assert "exit (0, 3)" in capsys.readouterr().err


def test_a_claim_of_only_lost_and_found_has_nothing_to_archive(tmp_path, capsys):
    """An empty claim fails, so a receipt never proves an empty archive."""
    (tmp_path / "data-c-0" / "lost+found").mkdir(parents=True)
    run = settings(tmp_path, "data-c-0")
    assert (
        archive.archive_claims(FakeS3(), None, run, stand_in_cipher([]), tmp_path / "id") == 1
    )
    assert "data-c-0 has no entry to archive." in capsys.readouterr().err


def test_age_commands_name_each_recipient_and_the_identity():
    """The default cipher encrypts to each recipient and decrypts with the identity file."""
    assert archive.age_encrypt(["age1a", "age1b"]) == ["age", "-r", "age1a", "-r", "age1b"]
    assert archive.age_decrypt(Path("/work/id")) == ["age", "-d", "-i", "/work/id"]


def test_run_needs_the_west_endpoint_and_an_age_recipient(monkeypatch, capsys):
    """Another endpoint or a recipient that is not age stops the run before any S3 call."""
    args = archive.parse_args(["--set", "tb", "--prefix", "_backups/x", "--claim", "a-0=u"])
    monkeypatch.setenv("S3_ENDPOINT_URL", "https://s3-east.nrp-nautilus.io")
    monkeypatch.setenv("RECIPIENT", "age1recovery")
    assert archive.run_main(args) == 2
    monkeypatch.setenv("S3_ENDPOINT_URL", "https://s3-west.nrp-nautilus.io")
    monkeypatch.setenv("RECIPIENT", "ssh-ed25519 AAAA")
    assert archive.run_main(args) == 2
    err = capsys.readouterr().err
    assert "West S3 endpoint" in err
    assert "age recipient" in err


@pytest.mark.usefixtures("run_environment")
def test_run_removes_the_readback_identity(monkeypatch, tmp_path):
    """The identity file goes when the run ends, and the run gets the claims in order."""
    identity = tmp_path / "readback-identity.txt"
    monkeypatch.setattr(archive, "READBACK_IDENTITY", identity)
    seen: list[archive.Run] = []

    def fake_archive(s3: Any, transfer: Any, run: archive.Run, cipher: Any, path: Path) -> int:
        assert path.read_text() == "readback identity"
        seen.append(run)
        return 0

    monkeypatch.setattr(archive, "archive_claims", fake_archive)
    argv = ["--set", "tb", "--prefix", "_backups/x", "--claim", "b-0=u2", "--claim", "a-0=u1"]
    assert archive.run_main(archive.parse_args(argv), stand_in_cipher([])) == 0
    assert not identity.exists()
    assert list(seen[0].claim_uids.items()) == [("b-0", "u2"), ("a-0", "u1")]
    assert seen[0].readback == "age1readback"


@pytest.mark.usefixtures("run_environment")
def test_run_stops_when_the_readback_identity_fails(monkeypatch, tmp_path, capsys):
    """An age-keygen failure ends the run with status 1 and no archive."""
    monkeypatch.setattr(archive, "READBACK_IDENTITY", tmp_path / "id")

    def broken(identity: Path) -> str:
        raise OSError("age-keygen: not found")

    cipher = archive.Cipher(keygen=broken)
    args = archive.parse_args(["--set", "tb", "--prefix", "_backups/x", "--claim", "a-0=u"])
    assert archive.run_main(args, cipher) == 1
    assert "The readback identity failed" in capsys.readouterr().err


@pytest.mark.parametrize(
    "argv",
    [
        ["--claim", "a-0=u", "--claim", "a-0=v"],
        ["--claim", "a-0"],
        ["--claim", "A_0=u"],
        ["--claim", "a-0=u", "--prefix", "backups/x"],
        ["--claim", "a-0=u", "--prefix", "_backups/../x"],
        ["--claim", "a-0=u", "--prefix", "_backups/x/"],
    ],
    ids=["twice", "no-uid", "not-dns", "outside-backups", "dot-dot", "end-slash"],
)
def test_run_refuses_a_bad_command_line(argv, capsys):
    """Each claim comes once with its UID, and the prefix stays below _backups/."""
    base = ["--set", "tb", "--prefix", "_backups/x"]
    with pytest.raises(SystemExit) as stopped:
        archive.parse_args(base + argv)
    assert stopped.value.code == 2


def test_tree_counts_match_the_entries_that_tar_lists(claims):
    """A link counts as one entry with no bytes, and a folder counts with its contents."""
    entries, file_bytes = archive.tree_counts(claims / "data-a-0", ["pgdata"])
    assert (entries, file_bytes) == (6, 3003)
    assert archive.tree_counts(claims / "data-a-0" / "pgdata", ["latest"]) == (1, 0)
    assert os.path.islink(claims / "data-a-0" / "pgdata" / "current")


def test_main_parses_and_runs(monkeypatch):
    """main gives the parsed command line to the run."""
    got: list[argparse.Namespace] = []

    def fake_run(args: argparse.Namespace) -> int:
        got.append(args)
        return 0

    monkeypatch.setattr(archive, "run_main", fake_run)
    assert archive.main(["--set", "tb", "--prefix", "_backups/x", "--claim", "a-0=u"]) == 0
    assert got[0].claim == [("a-0", "u")]
