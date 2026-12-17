"""Verify the Python packages that the alert-audit backup image installs."""

from pathlib import Path
import re

ROOT = Path(__file__).parents[4]
DOCKERFILE = ROOT / "storage/recovery/protection/Dockerfile.alert-audit-backup"
REQUIREMENTS = "storage/recovery/protection/alert-audit-backup-requirements.txt"
SOURCES = ROOT / "storage/recovery/protection/alert-audit-backup-sources.list"


def test_backup_image_installs_the_s3transfer_that_alpine_boto3_needs_by_hash():
    """Install s3transfer by hash, and stop the build on any broken requirement.

    Alpine boto3 1.43.6 requires s3transfer 0.17, but Alpine installs 0.16.0. ``pip check``
    finds that kind of conflict, so the build must run it after the install.
    """
    pins = [
        line
        for line in (ROOT / REQUIREMENTS).read_text().splitlines()
        if line and not line.startswith("#")
    ]
    assert len(pins) == 1
    assert re.fullmatch(r"s3transfer==\d+\.\d+\.\d+ --hash=sha256:[0-9a-f]{64}", pins[0])
    assert REQUIREMENTS in SOURCES.read_text().splitlines()
    dockerfile = DOCKERFILE.read_text()
    assert f"COPY runtime/{REQUIREMENTS} " in dockerfile
    install = re.search(r"python3 -m pip install [^&]*", dockerfile)
    assert install is not None
    for option in ("--no-deps", "--require-hashes", "--no-cache-dir"):
        assert option in install.group(0)
    assert install.start() < dockerfile.index("python3 -m pip check")
    assert "apk del" in dockerfile


def test_backup_image_entrypoint_finds_its_shared_modules():
    """The entrypoint runs a script by path, so only PYTHONPATH reaches the package root.

    ``alert_audit_backup.py`` imports ``storage.recovery.protection.anonymous_denial``. The
    build runs the script file the same way, so a missing path stops the build, not a live
    backup.
    """
    dockerfile = DOCKERFILE.read_text()
    (env,) = [line for line in dockerfile.splitlines() if line.startswith("ENV ")]
    assert " PYTHONPATH=/workspace " in env
    assert dockerfile.index(env) < dockerfile.index("RUN python3 -m storage.recovery")
    script = "/workspace/storage/recovery/protection/alert_audit_backup.py"
    assert f"runpy.run_path('{script}'" in dockerfile
    assert f'ENTRYPOINT ["python3", "{script}"]' in dockerfile
