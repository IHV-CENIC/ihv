"""Verify the Python packages that the alert-audit backup image installs."""

import ast
from pathlib import Path
import re

ROOT = Path(__file__).parents[2]
DOCKERFILE = ROOT / "storage/recovery/Dockerfile.alert-audit-backup"
REQUIREMENTS = "storage/recovery/alert-audit-backup-requirements.txt"
SOURCES = ROOT / "storage/recovery/alert-audit-backup-sources.list"


def test_backup_image_installs_the_s3transfer_that_alpine_boto3_needs_by_hash():
    """Install s3transfer 0.17.1 by hash, and stop the build on any broken requirement.

    Alpine boto3 1.43.6 requires s3transfer 0.17, but Alpine installs 0.16.0. ``pip check``
    finds that kind of conflict, so the build must run it after the install.
    """
    pins = [
        line
        for line in (ROOT / REQUIREMENTS).read_text().splitlines()
        if line and not line.startswith("#")
    ]
    assert pins == [
        "s3transfer==0.17.1 --hash=sha256:"
        "5b9827d1044159bbb01b86ef8902760ea39281927f5de31de75e1d657177bf4c"
    ]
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

    ``alert_audit_backup.py`` imports ``storage.recovery.anonymous_denial``. The build runs
    the script file the same way, so a missing path stops the build, not a live backup.
    """
    dockerfile = DOCKERFILE.read_text()
    (env,) = [line for line in dockerfile.splitlines() if line.startswith("ENV ")]
    assert " PYTHONPATH=/workspace " in env
    assert dockerfile.index(env) < dockerfile.index("RUN python3 -m storage.recovery")
    script = "/workspace/storage/recovery/alert_audit_backup.py"
    assert f"runpy.run_path('{script}'" in dockerfile
    assert f'ENTRYPOINT ["python3", "{script}"]' in dockerfile


def test_backup_image_ships_each_local_module_that_its_sources_import():
    """A module that the source list leaves out stops the image build at its import check.

    The builder adds the ``k8s.failure_logging`` files from their own asset list, so this
    test reads only ``storage`` and ``common`` imports.
    """
    sources = set(SOURCES.read_text().split())
    missing = set()
    for source in sorted(path for path in sources if path.endswith(".py")):
        for node in ast.walk(ast.parse((ROOT / source).read_text())):
            if isinstance(node, ast.ImportFrom) and node.module:
                names = [f"{node.module}.{alias.name}" for alias in node.names] + [node.module]
            elif isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            else:
                continue
            for name in names:
                path = name.replace(".", "/") + ".py"
                if name.startswith(("storage.", "common.")) and (ROOT / path).is_file():
                    missing |= {path} - sources
    assert not missing
