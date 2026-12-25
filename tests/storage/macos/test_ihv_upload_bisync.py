"""Regression coverage for the backup-Mac IHV-UPLOAD bidirectional sync agent."""

from pathlib import Path
from collections.abc import Iterator
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

import pytest
from storage.scripts.removals import removal_ledger
from tests.support.shell_script_test_support import write_executable


SCRIPT = Path(__file__).parents[3] / "storage/macos/run-ihv-upload-bisync.sh"
PLIST = Path(__file__).parents[3] / "storage/macos/com.ihv.ihv-upload-bisync.plist.tpl"
MIRROR = Path(__file__).parents[3] / "storage/macos/mirror_backup_volume.sh"
GUARDS = Path(__file__).parents[3] / "storage/macos/volume_guards.sh"
REPO = Path(__file__).parents[3]
HOLD_GUARD_MODULES = (
    "storage/scripts/__init__.py",
    "storage/scripts/removals/bisync_hold_guard.py",
    "storage/scripts/removals/removal_ledger.py",
)
INSTALLER = Path(__file__).parents[3] / "storage/macos/install_macos_support.sh"


@pytest.fixture
def bisync_root() -> Iterator[Path]:
    """Keep rclone's combined state filename below the filesystem name limit."""
    scratch = SCRIPT.parents[2] / "tmp"
    scratch.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="bs-", dir=scratch) as directory:
        yield Path(directory)


def _stage_wrapper(root: Path, fake_bin: Path | None = None) -> Path:
    """Copy the wrapper and its helpers into ``root`` with each volume under ``root/Volumes``.

    Args:
        root: Scratch directory that the wrapper runs from.
        fake_bin: Optional directory of test doubles to put first on the wrapper's PATH.

    Returns:
        The staged wrapper path.
    """
    scripts = root / "scripts"
    scripts.mkdir()
    wrapper = scripts / SCRIPT.name
    text = SCRIPT.read_text(encoding="utf-8").replace('"/Volumes/', '"Volumes/')
    if fake_bin is not None:
        text = text.replace('export PATH="', f'export PATH="{fake_bin}:', 1)
    wrapper.write_text(text, encoding="utf-8")
    shutil.copyfile(GUARDS, scripts / GUARDS.name)
    lock = scripts / "storage/scripts/locks/local_operation_lock.py"
    lock.parent.mkdir(parents=True)
    lock.touch()
    for module in HOLD_GUARD_MODULES:
        (scripts / module).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO / module, scripts / module)
    return wrapper


def _run_wrapper(wrapper: Path, cwd: Path, **env: str) -> subprocess.CompletedProcess[str]:
    """Run a staged wrapper with stub volume identities and the media lock already held.

    Args:
        wrapper: Wrapper path from ``_stage_wrapper``.
        cwd: Scratch directory that holds the ``Volumes`` tree.
        **env: Extra environment values for this run.

    Returns:
        The completed wrapper process with text output.
    """
    return subprocess.run(
        [
            "bash",
            "-c",
            'diskutil() { printf "Volume Name: %s\\n" "${2##*/}"; }; source "$1"',
            "bash",
            str(wrapper),
        ],
        env={
            **os.environ,
            "RCLONE_CONFIG": os.devnull,
            "IHV_LOCAL_MEDIA_OPERATION_LOCK_HELD": "1",
            "IHV_UPLOAD_BISYNC_MIN_AGE": "0s",
            "IHV_UPLOAD_BISYNC_STATE_FILE": str(cwd / "upload-bisync-state.json"),
            **env,
        },
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
        cwd=cwd,
    )


def _run_stamp(result: subprocess.CompletedProcess[str]) -> str:
    """Return the UTC run stamp from the wrapper's start line."""
    match = re.search(r"IHV-UPLOAD bisync started at (\d{8}T\d{6}Z)\.", result.stderr)
    assert match, result.stderr
    return match.group(1)


@pytest.mark.parametrize("initialize", [False, True])
def test_bisync_preserves_links_and_quarantines_link_conflicts(
    bisync_root: Path, initialize: bool
) -> None:
    """Run the real wrapper and rclone against synthetic mounted-volume paths."""
    tmp_path = bisync_root
    rclone = shutil.which("rclone")
    if rclone is None:
        pytest.skip("rclone is required for the local bisync integration test")

    wrapper = _stage_wrapper(tmp_path)
    external = tmp_path / "Volumes/ihv-studio-ext/IHV-UPLOAD"
    nvme = tmp_path / "Volumes/ihv-cenic-nvme/IHV-UPLOAD"
    state = external.parent / ".ihv-upload-bisync-state"
    for root in (external, nvme):
        root.mkdir(parents=True)
        (root / "keep.txt").write_text("keep both trees nonempty")
        (root / "target.zip").write_bytes(b"runtime fixture")
        for path in root.iterdir():
            os.utime(path, (1_700_000_000, 1_700_000_000))

    def run_rclone(*args: str) -> subprocess.CompletedProcess[str]:
        result = subprocess.run(
            [rclone, "--config", os.devnull, *args],
            check=False,
            capture_output=True,
            text=True,
            timeout=30,
            cwd=tmp_path,
        )
        assert result.returncode == 0, result.stderr
        return result

    if not initialize:
        # Reuse an existing baseline made before links were tracked.
        run_rclone(
            "bisync",
            str(external.relative_to(tmp_path)),
            str(nvme.relative_to(tmp_path)),
            "--workdir",
            str(state.relative_to(tmp_path)),
            "--resync",
        )
        (state / "initialized").touch()

    runtime = nvme / "OTA_Update.app/Contents/Resources/OTA_Runtime"
    runtime.mkdir(parents=True)
    (runtime.parent / "base_library.zip").write_bytes(b"library fixture")
    (runtime / "base_library.zip").symlink_to("../base_library.zip")
    (external / "broken-link").symlink_to("missing-target")
    (external / "directory-link").symlink_to(".", target_is_directory=True)
    (external / "loser.ihv-conflict1").symlink_to("target.zip")
    if initialize:
        # Initialization uses the external tree, and must retain displaced NVMe links.
        shutil.copytree(nvme / "OTA_Update.app", external / "OTA_Update.app", symlinks=True)
        (nvme / "nvme-only-link").symlink_to("target.zip")

    result = _run_wrapper(
        wrapper,
        tmp_path,
        IHV_UPLOAD_BISYNC_CHECK_SYNC="true",
        INITIALIZE="1" if initialize else "0",
    )
    assert result.returncode == 0, result.stderr
    assert "Can't follow symlink" not in result.stderr
    stamp = _run_stamp(result)
    completed = r"IHV-UPLOAD bisync completed at \d{8}T\d{6}Z, \d+ s after its start"
    assert re.search(rf"{completed} at {stamp}\.", result.stderr), result.stderr
    for root in (external, nvme):
        link = root / "OTA_Update.app/Contents/Resources/OTA_Runtime/base_library.zip"
        assert link.is_symlink()
        assert os.readlink(link) == "../base_library.zip"
        assert link.read_bytes() == b"library fixture"
        assert os.readlink(root / "broken-link") == "missing-target"
        assert os.readlink(root / "directory-link") == "."
        assert not (root / "loser.ihv-conflict1").is_symlink()
        assert not list(root.rglob("*.rclonelink"))
    quarantine = external.parent / "IHV-UPLOAD-BISYNC-QUARANTINE"
    losers = list(quarantine.rglob("loser.ihv-conflict1"))
    assert len(losers) == 2
    assert all(path.is_symlink() and os.readlink(path) == "target.zip" for path in losers)
    if initialize:
        displaced = list(quarantine.rglob("nvme-only-link*.nvme-before-external-*"))
        assert len(displaced) == 1
        assert os.readlink(displaced[0]) == "target.zip"


@pytest.mark.parametrize("initialize", [False, True])
def test_bisync_command_holds_displaced_files_on_their_own_volume(
    tmp_path: Path, initialize: bool
) -> None:
    """Every bisync run holds displaced files in a dated folder on their own volume."""
    calls = tmp_path / "rclone-calls"
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    write_executable(
        fake_bin / "rclone",
        f"#!{sys.executable}\nimport json, sys\n"
        f"with open({str(calls)!r}, 'a') as f: f.write(json.dumps(sys.argv[1:]) + '\\n')\n"
        # The hold guard lists the holds of the run, which this fake leaves empty.
        "if sys.argv[1] == 'lsjson': print('[]')\n",
    )
    wrapper = _stage_wrapper(tmp_path, fake_bin)
    for volume in ("ihv-studio-ext", "ihv-cenic-nvme"):
        (tmp_path / "Volumes" / volume / "IHV-UPLOAD").mkdir(parents=True)

    result = _run_wrapper(wrapper, tmp_path, INITIALIZE="1" if initialize else "0")

    assert result.returncode == 0, result.stderr
    stamp = _run_stamp(result)
    records = [json.loads(line) for line in calls.read_text().splitlines()]
    bisyncs = [record for record in records if record[0] == "bisync"]
    assert len(bisyncs) == 1
    bisync = bisyncs[0]
    for flag, volume in (
        ("--backup-dir1", "ihv-studio-ext"),
        ("--backup-dir2", "ihv-cenic-nvme"),
    ):
        hold_root = f"Volumes/{volume}/IHV-UPLOAD-HOLD/bisync"
        assert bisync.count(flag) == 1
        assert bisync[bisync.index(flag) + 1] == f"{hold_root}/{stamp}"
        # rclone holds the removable-volume grant, so it makes the hold root before the run.
        assert records.index(["mkdir", hold_root]) < records.index(bisync)


def test_bisync_run_keeps_deleted_and_replaced_files_in_volume_holds(
    bisync_root: Path,
) -> None:
    """A real rclone run moves each displaced file into the hold on its own volume."""
    rclone = shutil.which("rclone")
    if rclone is None:
        pytest.skip("rclone is required for the local bisync integration test")
    wrapper = _stage_wrapper(bisync_root)
    volumes = bisync_root / "Volumes"
    external = volumes / "ihv-studio-ext/IHV-UPLOAD"
    nvme = volumes / "ihv-cenic-nvme/IHV-UPLOAD"
    only_copy = "only copy after the external delete"
    for root in (external, nvme):
        (root / "sub").mkdir(parents=True)
        (root / "sub/gone.mp4").write_text(only_copy)
        (root / "edited.srt").write_text("old caption")
        (root / "keep.txt").write_text("keep both trees nonempty")
        for path in root.rglob("*"):
            os.utime(path, (1_700_000_000, 1_700_000_000))
    assert _run_wrapper(wrapper, bisync_root, INITIALIZE="1").returncode == 0

    # The removal ledger explains the external delete, so the guard keeps the NVMe copy held.
    _record_removal(volumes, external / "sub/gone.mp4")
    (external / "sub/gone.mp4").unlink()
    (nvme / "edited.srt").write_text("new caption text")
    os.utime(nvme / "edited.srt", (1_700_000_100, 1_700_000_100))
    result = _run_wrapper(wrapper, bisync_root, IHV_UPLOAD_BISYNC_MAX_DELETE="50")

    assert result.returncode == 0, result.stderr
    stamp = _run_stamp(result)
    assert not (nvme / "sub/gone.mp4").exists()
    assert (external / "edited.srt").read_text() == "new caption text"
    held = {
        str(path.relative_to(volumes)): path.read_text()
        for path in volumes.glob("*/IHV-UPLOAD-HOLD/**/*")
        if path.is_file()
    }
    assert held == {
        f"ihv-studio-ext/IHV-UPLOAD-HOLD/bisync/{stamp}/edited.srt": "old caption",
        f"ihv-cenic-nvme/IHV-UPLOAD-HOLD/bisync/{stamp}/sub/gone.mp4": only_copy,
    }
    state = json.loads((bisync_root / "upload-bisync-state.json").read_text())
    assert state["reasons"] == {"ledger": 1, "replaced": 1}
    assert state["restored_count"] == 0


def _record_removal(volumes: Path, path: Path) -> None:
    """Write the ledger line that the removal tool writes before it removes ``path``."""
    removal_ledger.append(
        volumes / "ihv-studio-ext/.ihv-removal-ledger/removals.jsonl",
        removal_ledger.Removal(
            path=str(path),
            size=path.stat().st_size,
            sha256="0" * 64,
            kept="/elsewhere",
            s3_key="IHV/x",
            plan_sha256="1" * 64,
            removed_at="2026-12-25T00:00:00+00:00",
        ),
    )


def _synced_pair(bisync_root: Path, names: tuple[str, ...]) -> tuple[Path, Path, Path, Path]:
    """Stage the wrapper and give both trees the same old files, then initialize bisync."""
    wrapper = _stage_wrapper(bisync_root)
    volumes = bisync_root / "Volumes"
    external = volumes / "ihv-studio-ext/IHV-UPLOAD"
    nvme = volumes / "ihv-cenic-nvme/IHV-UPLOAD"
    for root in (external, nvme):
        for name in names:
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(f"capture {name}")
            os.utime(root / name, (1_700_000_000, 1_700_000_000))
    assert _run_wrapper(wrapper, bisync_root, INITIALIZE="1").returncode == 0
    return wrapper, volumes, external, nvme


def test_hold_guard_puts_back_a_copy_that_bisync_held_without_a_reason(
    bisync_root: Path,
) -> None:
    """An unexplained external delete does not cost the NVMe copy: both trees get it back."""
    if shutil.which("rclone") is None:
        pytest.skip("rclone is required for the local bisync integration test")
    names = ("sub/gone.mp4", "keep.txt", "keep2.txt")
    wrapper, volumes, external, nvme = _synced_pair(bisync_root, names)

    (external / "sub/gone.mp4").unlink()
    result = _run_wrapper(wrapper, bisync_root, IHV_UPLOAD_BISYNC_MAX_DELETE="50")

    assert result.returncode == 1, result.stderr
    assert "Restored a held file without a reason" in result.stdout
    assert (nvme / "sub/gone.mp4").read_text() == "capture sub/gone.mp4"
    assert not [p for p in volumes.glob("*/IHV-UPLOAD-HOLD/**/*") if p.is_file()]
    state = json.loads((bisync_root / "upload-bisync-state.json").read_text())
    assert state["bisync_status"] == 0
    assert state["restored_count"] == 1
    assert state["last_restored"] == [
        str(Path("Volumes/ihv-cenic-nvme/IHV-UPLOAD/sub/gone.mp4"))
    ]
    assert state["last_restore_at"] == state["finished_at"]

    # The next run copies the restored file to the external tree again and restores nothing.
    again = _run_wrapper(wrapper, bisync_root)
    assert again.returncode == 0, again.stderr
    assert (external / "sub/gone.mp4").read_text() == "capture sub/gone.mp4"
    state = json.loads((bisync_root / "upload-bisync-state.json").read_text())
    assert state["restored_count"] == 0
    assert state["last_restore_at"]


def test_hold_guard_keeps_a_copy_that_a_reconcile_moved(bisync_root: Path) -> None:
    """A reconcile move with a destination of the same size explains the held NVMe copy."""
    if shutil.which("rclone") is None:
        pytest.skip("rclone is required for the local bisync integration test")
    names = ("_unsorted/clip.mp4", "keep.txt", "keep2.txt")
    wrapper, volumes, external, nvme = _synced_pair(bisync_root, names)
    sorted_path = volumes / "ihv-studio-ext/IHV/SORTED/BLOCKS/B/clip.mp4"
    sorted_path.parent.mkdir(parents=True)
    (external / "_unsorted/clip.mp4").rename(sorted_path)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    report = volumes / f"ihv-studio-ext/.ihv-preupload-reconcile/reports/{stamp}"
    report.mkdir(parents=True)
    (report / "preupload-reconcile-report.json").write_text(
        json.dumps(
            {
                "dry_run": False,
                "moves": [
                    {
                        "action": "moved",
                        "source": str(external / "_unsorted/clip.mp4"),
                        "destination": str(sorted_path),
                        "hold_path": "",
                        "reason": "processed source moved",
                    }
                ],
            }
        )
    )

    result = _run_wrapper(wrapper, bisync_root, IHV_UPLOAD_BISYNC_MAX_DELETE="50")

    assert result.returncode == 0, result.stderr
    assert not (nvme / "_unsorted/clip.mp4").exists()
    held = [p for p in volumes.glob("ihv-cenic-nvme/IHV-UPLOAD-HOLD/**/clip.mp4")]
    assert len(held) == 1
    state = json.loads((bisync_root / "upload-bisync-state.json").read_text())
    assert state["reasons"] == {"reconcile": 1}
    assert state["restored_count"] == 0


def test_hold_guard_moves_nothing_when_the_ledger_cannot_be_read(bisync_root: Path) -> None:
    """A broken ledger stops the guard before any move, and the state names the error."""
    if shutil.which("rclone") is None:
        pytest.skip("rclone is required for the local bisync integration test")
    names = ("sub/gone.mp4", "keep.txt", "keep2.txt")
    wrapper, volumes, external, nvme = _synced_pair(bisync_root, names)
    ledger = volumes / "ihv-studio-ext/.ihv-removal-ledger/removals.jsonl"
    ledger.parent.mkdir(parents=True)
    ledger.write_text("not a record\n")

    (external / "sub/gone.mp4").unlink()
    result = _run_wrapper(wrapper, bisync_root, IHV_UPLOAD_BISYNC_MAX_DELETE="50")

    assert result.returncode == 2, result.stderr
    assert not (nvme / "sub/gone.mp4").exists()
    assert len([p for p in volumes.glob("ihv-cenic-nvme/IHV-UPLOAD-HOLD/**/gone.mp4")]) == 1
    state = json.loads((bisync_root / "upload-bisync-state.json").read_text())
    assert "is not a removal record" in state["error"]
    assert state["restored_count"] == 0


def test_failed_bisync_run_reports_its_status_to_the_state_file(bisync_root: Path) -> None:
    """A brake stop exits with the bisync status, and the state file keeps it."""
    if shutil.which("rclone") is None:
        pytest.skip("rclone is required for the local bisync integration test")
    names = tuple(f"clip-{index:03d}.mp4" for index in range(200))
    wrapper, volumes, external, nvme = _synced_pair(bisync_root, names)
    for index in range(3):
        (external / f"clip-{index:03d}.mp4").unlink()

    result = _run_wrapper(wrapper, bisync_root)

    assert result.returncode != 0
    assert f"IHV-UPLOAD bisync failed with status {result.returncode}." in result.stderr
    state = json.loads((bisync_root / "upload-bisync-state.json").read_text())
    assert state["bisync_status"] == result.returncode
    assert len(list(nvme.glob("clip-*.mp4"))) == 200
    assert state["held_count"] == 0


def test_bisync_default_brake_stops_deletes_above_one_percent(bisync_root: Path) -> None:
    """The default brake is a percent: 3 deletes of 200 files stop the run, none applied."""
    if shutil.which("rclone") is None:
        pytest.skip("rclone is required for the local bisync integration test")
    wrapper = _stage_wrapper(bisync_root)
    volumes = bisync_root / "Volumes"
    external = volumes / "ihv-studio-ext/IHV-UPLOAD"
    nvme = volumes / "ihv-cenic-nvme/IHV-UPLOAD"
    for root in (external, nvme):
        root.mkdir(parents=True)
        for index in range(200):
            path = root / f"clip-{index:03d}.mp4"
            path.write_text(f"clip {index}")
            os.utime(path, (1_700_000_000, 1_700_000_000))
    assert _run_wrapper(wrapper, bisync_root, INITIALIZE="1").returncode == 0

    for index in range(3):
        (external / f"clip-{index:03d}.mp4").unlink()
    result = _run_wrapper(wrapper, bisync_root)

    assert result.returncode != 0
    assert "too many deletes" in result.stdout + result.stderr
    assert len(list(nvme.glob("clip-*.mp4"))) == 200
    assert not list(volumes.glob("*/IHV-UPLOAD-HOLD/**/*.mp4"))


def test_bisync_agent_is_guarded_and_quarantines_conflicts_on_external() -> None:
    """The scheduled two-way sync protects both mounted volumes and conflict losers."""

    result = subprocess.run(
        ["bash", "-n", str(SCRIPT)], check=False, capture_output=True, text=True
    )

    assert result.returncode == 0, result.stderr
    script = SCRIPT.read_text(encoding="utf-8")
    assert 'readonly EXTERNAL_UPLOAD="${EXTERNAL_VOLUME}/IHV-UPLOAD"' in script
    assert 'readonly NVME_UPLOAD="${NVME_VOLUME}/IHV-UPLOAD"' in script
    assert (
        'readonly QUARANTINE_ROOT="${EXTERNAL_VOLUME}/IHV-UPLOAD-BISYNC-QUARANTINE"' in script
    )
    assert "--conflict-resolve path1" in script
    assert "--conflict-loser num" in script
    assert "--resilient" in script
    assert "--recover" in script
    # bisync reads the value as a percent of each side, so the default stays at 1.
    assert '--max-delete "${IHV_UPLOAD_BISYNC_MAX_DELETE:-1}"' in script
    assert "--track-renames" in script
    assert "--stats 10m\n    --stats-one-line\n    --stats-log-level NOTICE" in script
    assert (
        'rclone bisync "${EXTERNAL_UPLOAD}" "${NVME_UPLOAD}" "${bisync_args[@]}" \\\n'
        "        --track-renames"
    ) in script
    assert '--min-age "${FILE_SETTLE_AGE}"' in script
    assert 'readonly FILE_SETTLE_AGE="${IHV_UPLOAD_BISYNC_MIN_AGE:-30m}"' in script
    assert 'readonly CHECK_SYNC="${IHV_UPLOAD_BISYNC_CHECK_SYNC:-false}"' in script
    assert '--check-sync="${CHECK_SYNC}"' in script
    assert "--exclude '*-chunking-*-*-*'" in script
    assert "--exclude '**/*-chunking-*-*-*'" in script
    assert "--check-sync=true" not in script
    assert '"${INITIALIZE:-0}" == "1"' in script
    assert "--resync --resync-mode path1" in script
    assert "nvme-before-initialize" in script
    assert "quarantine_conflicts" in script
    assert 'rclone lsf "${source_root}"' in script
    assert '--include "*${marker}*"' in script
    assert 'rclone moveto "${source_root}/${relative_path}"' in script
    assert "--immutable" in script
    assert 'rclone mkdir "${STATE_ROOT}"' in script
    assert 'rclone mkdir "${QUARANTINE_ROOT}"' in script
    assert 'rclone touch "${INITIALIZED_MARKER}"' in script
    assert 'rclone_path_exists "${INITIALIZED_MARKER}"' in script
    assert 'mkdir -p "${STATE_ROOT}" "${QUARANTINE_ROOT}"' not in script
    assert 'find "${source_root}"' not in script
    assert 'mv "${conflict_path}"' not in script
    assert "rclone must be readable for macOS privacy attribution" in script
    assert "python3 is required for conflict quarantine parsing" in script
    assert "storage/scripts/locks/local_operation_lock.py" in script
    assert "-m storage.scripts.locks.local_operation_lock" in script
    assert 'export PYTHONPATH="${payload_root}${PYTHONPATH:+:${PYTHONPATH}}"' in script
    assert "IHV_LOCAL_MEDIA_OPERATION_LOCK_HELD:-0" in script
    assert '--operation "ihv-upload-bisync"' in script
    assert '--wait-seconds "${IHV_LOCAL_MEDIA_OPERATION_LOCK_WAIT_SECONDS:-43200}"' in script


def test_bisync_launchagent_runs_on_a_bounded_interval() -> None:
    """launchd owns the recurring local-folder sync rather than an interactive shell."""

    plist = PLIST.read_text(encoding="utf-8")
    assert "com.ihv.ihv-upload-bisync" in plist
    assert "run-ihv-upload-bisync.sh" in plist
    assert "<integer>900</integer>" in plist


def test_destructive_volume_workflows_share_one_installed_identity_guard() -> None:
    """Both volume workflows source the guard, and the installed agent ships a copy of it."""

    guards = GUARDS.read_text(encoding="utf-8")
    installer = INSTALLER.read_text(encoding="utf-8")

    assert "verify_volume() {" in guards
    assert "diskutil info" in guards
    for script_path in (SCRIPT, MIRROR):
        script = script_path.read_text(encoding="utf-8")
        assert 'source "${macos_volume_guards_dir}/volume_guards.sh"' in script
        assert "verify_volume() {" not in script
        assert "die() {" not in script

    # launchd runs the installed copy from MACOS_INSTALL_SCRIPTS_DIR, so the sourced guard has
    # to land beside it or the agent cannot start.
    assert 'cp "${MACOS_INSTALL_SOURCE_DIR}/volume_guards.sh" "${guards}"' in installer
    assert 'local guards="${MACOS_INSTALL_SCRIPTS_DIR}/volume_guards.sh"' in installer
    assert 'macos_install_source_list "upload-bisync"' in installer
