"""Keep source-derived ConfigMap names consistent with the bytes sent for deployment."""

import hashlib
from pathlib import Path
import shutil
import subprocess

import pytest

from tests.support.cvat_backup_packaging_support import render_backup_code

ROOT = Path(__file__).resolve().parents[2]


def _copied_checkout(tmp_path: Path, kind: str) -> tuple[Path, list[Path]]:
    """Copy only the declared code inputs and deploy entrypoint into an isolated checkout."""
    script = Path(f"storage/recovery/deploy_cvat_{kind}_backup.sh")
    body = (ROOT / script).read_text().split("source_paths=(\n", 1)[1].split("\n)", 1)[0]
    sources = []
    for line in body.splitlines():
        assert line.strip().startswith('"$repo_root/')
        source = Path(line.strip().removeprefix('"$repo_root/').removesuffix('"'))
        assert not source.is_absolute() and ".." not in source.parts
        sources.append(source)
    assets = Path("k8s/failure_logging/failure_logging_asset_paths.sh")
    if kind == "coordinated":
        declared = subprocess.check_output(
            [
                "bash",
                "-c",
                'source "$1"; failure_logging_asset_paths',
                "bash",
                str(ROOT / assets),
            ],
            text=True,
            timeout=5,
        ).splitlines()
        sources.extend(Path(path) for path in declared if Path(path) not in sources)
    files = [*sources, script, Path(f"storage/k8s/cvat-{kind}-backup.yaml")]
    if kind == "coordinated":
        files.append(assets)
    renderer = Path("k8s/runtime/immutable_code_configmap.py")
    if (ROOT / renderer).exists():
        files.append(renderer)
    checkout = tmp_path / "checkout"
    for relative in files:
        destination = checkout / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / relative, destination)
    return checkout / script, [checkout / source for source in sources]


@pytest.mark.parametrize("kind", ["backend", "coordinated"])
def test_source_edit_before_first_api_call_keeps_payload_identity(tmp_path, monkeypatch, kind):
    """Require the sent bytes to match the name after a private source edit."""
    script, sources = _copied_checkout(tmp_path, kind)
    original = sources[0].read_bytes()
    monkeypatch.setenv("IHV_TEST_CONFIGMAP_MUTATION_TARGET", str(sources[0]))
    arguments = ("--suspended",) if kind == "backend" else ()
    configmap, *_jobs = render_backup_code(tmp_path, monkeypatch, str(script), *arguments)
    assert sources[0].read_bytes() != original
    digest = hashlib.sha256()
    for source in sources:
        content = configmap["data"][source.name].encode("utf-8")
        digest.update(source.name.encode() + b"\0" + content + b"\0")
    assert configmap["metadata"]["name"] == f"cvat-{kind}-backup-code-{digest.hexdigest()}"
    assert configmap["immutable"] is True
