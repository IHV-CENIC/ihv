"""The recovery transfer must reject silent short reads and wrong ciphertext."""

import hashlib
import os
import subprocess

import pytest

from storage.scripts.chirpstack_readback.stream_k8s_file_verified import (
    BLOCK_BYTES,
    copy_verified,
)


def test_retries_short_success_and_publishes_only_verified_file(tmp_path):
    """Retry a short chunk that exited 0, and publish only the verified file as 0600."""
    payload = b"a" * BLOCK_BYTES + b"b" * 29
    calls = []

    def run(command, **_kwargs):
        calls.append(command)
        skip = int(next(value[5:] for value in command if value.startswith("skip=")))
        data = payload[skip * BLOCK_BYTES : (skip + 1) * BLOCK_BYTES]
        if len(calls) == 1:
            data = data[:-1]
        return subprocess.CompletedProcess(command, 0, data, b"")

    destination = tmp_path / "backup.age"
    result = copy_verified(
        namespace="ihv-cenic",
        pod="east-readback",
        source="/archive/backup.age",
        destination=destination,
        expected_size=len(payload),
        expected_sha256=hashlib.sha256(payload).hexdigest(),
        blocks_per_chunk=1,
        run=run,
    )

    assert result["bytes"] == len(payload)
    assert destination.read_bytes() == payload
    assert len(calls) == 3
    assert not (tmp_path / "backup.age.partial").exists()
    assert os.stat(destination).st_mode & 0o777 == 0o600


def test_hash_mismatch_leaves_no_output_or_partial(tmp_path):
    """Leave no output or partial file when the SHA-256 differs from the expected one."""

    def run(command, **_kwargs):
        return subprocess.CompletedProcess(command, 0, b"wrong", b"")

    destination = tmp_path / "backup.age"
    with pytest.raises(RuntimeError, match="SHA-256"):
        copy_verified(
            namespace="ihv-cenic",
            pod="east-readback",
            source="/archive/backup.age",
            destination=destination,
            expected_size=5,
            expected_sha256=hashlib.sha256(b"right").hexdigest(),
            run=run,
        )

    assert not destination.exists()
    assert not (tmp_path / "backup.age.partial").exists()
