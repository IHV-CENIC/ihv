"""Regression tests for direct COLMAP preset and reconstruction ownership."""

from __future__ import annotations

import functools
import os
import shutil
import sqlite3
import subprocess
import sys
import time
from contextlib import closing
from pathlib import Path

import pytest

from tests.support.shell_script_test_support import run_shell, write_executable


REPO_ROOT = Path(__file__).resolve().parents[3]
RUNNER_ROOT = REPO_ROOT / "splat" / "images" / "colmap-runner"
PIPELINE_COMMON = REPO_ROOT / "splat" / "images" / "splat-trainer" / "pipeline_common.sh"
OUTPUT_HELPERS = RUNNER_ROOT / "colmap_output_helpers.sh"
RECONSTRUCTION_HELPERS = RUNNER_ROOT / "colmap_reconstruction_helpers.sh"
COLMAP_ENV_NAMES = (
    "COLMAP_CONFIG_PATH",
    "COLMAP_FEATURE_CHECKPOINT_PATH",
    "COLMAP_EXPECTED_IMAGE_COUNT",
    "COLMAP_IMAGE",
    "COLMAP_MATCHING",
    "COLMAP_PRESET",
    "COLMAP_SFM_MODE",
    "COLMAP_CAMERA_PARAMS",
    "COLMAP_MASK_PATH",
    "COLMAP_RIG_CONFIG",
    "COLMAP_EXTRA_PAIRS",
    "COLMAP_GPU_COUNT",
    "COLMAP_MAPPER_USE_GPU",
    "COLMAP_MAPPER_INPUT_PATH",
    "COLMAP_MAPPER_IMAGE_LIST",
    "COLMAP_MAPPER_NUM_THREADS",
    "COLMAP_MAPPER_FIX_INTRINSICS",
    "COLMAP_SNAPSHOT_FRAMES_FREQ",
    "COLMAP_SNAPSHOT_PATH",
    "COLMAP_MAPPER_TIMEOUT_SECONDS",
    "COLMAP_MAPPING_HANDOFF",
    "WORK_DIR",
    "RUN_UNDISTORT",
)


def write_preset(path: Path) -> None:
    """Write one deterministic CPU-only COLMAP preset for shell tests."""

    path.write_text(
        """presets:
  test:
    matching: sequential
    sift_max_image_size: 1234
    sift_max_num_features: 2345
    sift_max_num_matches: 3456
    sift_num_threads: 2
    match_num_threads: 3
    sift_use_gpu: false
    match_use_gpu: false
    single_camera: false
    camera_model: SIMPLE_RADIAL
""",
        encoding="utf-8",
    )


@functools.cache
def reconstruction_bash() -> str:
    """Return a bash from PATH that has the features of the bash 5 COLMAP image.

    The GPU mapper reads its output through a process substitution and stops it through its
    PID. Bash 4.4 is the first release that sets ``$!`` for a process substitution. macOS
    ``/bin/bash`` is 3.2, so install a newer bash, for example ``brew install bash``.
    """
    shell = shutil.which("bash")
    assert shell, "The COLMAP helper tests need bash on PATH."
    version = subprocess.run(
        [shell, "-c", 'printf "%s %s" "${BASH_VERSINFO[0]}" "${BASH_VERSINFO[1]}"'],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split()
    assert tuple(map(int, version)) >= (4, 4), (
        f"{shell} is bash {'.'.join(version)}. The COLMAP helper tests need bash 4.4 or later."
    )
    return shell


def run_reconstruction_shell(
    script: str,
    *,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run a shell snippet with all COLMAP reconstruction dependencies loaded."""

    runtime_env = os.environ.copy()
    for name in COLMAP_ENV_NAMES:
        runtime_env.pop(name, None)
    runtime_env.update(env or {})
    runtime_env["WORK_DIR"] = str(Path(runtime_env["COLMAP_CONFIG_PATH"]).parent)
    runtime_env["PATH"] = f"{REPO_ROOT / '.venv/bin'}:{runtime_env['PATH']}"
    command = "\n".join(
        (
            # Preset resolution probes the CLI. Avoid depending on host COLMAP.
            'colmap() { if [[ "${2:-}" == "-h" ]]; then printf "legacy CLI\\n"; '
            'elif [[ "$1" == "--version" ]]; then printf "COLMAP test\\n"; '
            "else return 1; fi; }",
            script,
        )
    )
    return run_shell(
        command,
        runtime_env,
        sources=[PIPELINE_COMMON, OUTPUT_HELPERS, RECONSTRUCTION_HELPERS],
        timeout=60,
        bash=reconstruction_bash(),
    )


def process_exists(pid: int) -> bool:
    """Tell whether a process with this PID still exists."""

    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


@pytest.mark.parametrize("descriptor_image_id, existing", [(1, False), (2, False), (1, True)])
def test_feature_stage_preserves_database_before_validation(
    tmp_path: Path, descriptor_image_id: int, existing: bool
) -> None:
    """Expose the handoff only if the feature rows belong to the staged images."""
    config = tmp_path / "colmap.yaml"
    write_preset(config)
    fixture = tmp_path / "feature-fixture.db"
    with closing(sqlite3.connect(fixture)) as database, database:
        database.executescript(
            """
            CREATE TABLE images (image_id INTEGER PRIMARY KEY);
            CREATE TABLE keypoints (image_id INTEGER PRIMARY KEY, rows INTEGER);
            CREATE TABLE descriptors (image_id INTEGER PRIMARY KEY, rows INTEGER);
            INSERT INTO images VALUES (1);
            INSERT INTO keypoints VALUES (1, 4);
            """
        )
        database.execute("INSERT INTO descriptors VALUES (?, 4)", (descriptor_image_id,))

    checkpoint = tmp_path / "durable" / "features.db"
    proc = run_reconstruction_shell(
        "configure_colmap_reconstruction\n"
        "colmap() {\n"
        '  cp "$FIXTURE" "$3"\n'
        '  if [[ "$EXISTING" == 1 ]]; then\n'
        '    mkdir -p "$(dirname "$COLMAP_FEATURE_CHECKPOINT_PATH")"\n'
        '    printf existing > "$COLMAP_FEATURE_CHECKPOINT_PATH"\n'
        "  fi\n"
        "}\n"
        'run_colmap_feature_extraction "$WORK_DIR/scratch/features.db" "$WORK_DIR/images"\n',
        env={
            "COLMAP_CONFIG_PATH": str(config),
            "COLMAP_PRESET": "test",
            "COLMAP_FEATURE_CHECKPOINT_PATH": str(checkpoint),
            "COLMAP_EXPECTED_IMAGE_COUNT": "1",
            "FIXTURE": str(fixture),
            "EXISTING": str(int(existing)),
        },
    )
    pending = checkpoint.with_suffix(".db.pending")
    if existing:
        assert proc.returncode != 0
        assert checkpoint.read_text() == "existing"
        assert not pending.exists()
    elif descriptor_image_id == 1:
        assert proc.returncode == 0, proc.stderr
        assert checkpoint.exists()
        assert not pending.exists()
        with closing(sqlite3.connect(checkpoint)) as database:
            assert database.execute("SELECT image_id FROM descriptors").fetchall() == [(1,)]
    else:
        assert proc.returncode != 0
        assert "Feature rows are incomplete" in proc.stderr
        assert not checkpoint.exists()
        with closing(sqlite3.connect(f"{pending.as_uri()}?mode=ro", uri=True)) as database:
            assert database.execute("SELECT image_id FROM descriptors").fetchall() == [(2,)]


def test_feature_stage_rejects_partial_checkpoint_configuration(tmp_path: Path) -> None:
    """Invalid checkpoint settings fail during preset configuration."""
    config = tmp_path / "colmap.yaml"
    write_preset(config)
    proc = run_reconstruction_shell(
        "configure_colmap_reconstruction",
        env={
            "COLMAP_CONFIG_PATH": str(config),
            "COLMAP_PRESET": "test",
            "COLMAP_FEATURE_CHECKPOINT_PATH": str(tmp_path / "features.db"),
        },
    )
    assert proc.returncode != 0
    assert "COLMAP_EXPECTED_IMAGE_COUNT" in proc.stderr


def test_configure_colmap_reconstruction_decodes_all_settings_once(tmp_path: Path) -> None:
    """Resolve preset scalars plus valid matching and mapper overrides in one owner."""

    config_path = tmp_path / "colmap.yaml"
    write_preset(config_path)
    proc = run_reconstruction_shell(
        "configure_colmap_reconstruction\n"
        "printf '%s\\n' "
        '"$COLMAP_RECONSTRUCTION_MATCHING" "$COLMAP_RECONSTRUCTION_SFM_MODE" '
        '"$COLMAP_RECONSTRUCTION_SIFT_MAX_IMAGE_SIZE" '
        '"$COLMAP_RECONSTRUCTION_SIFT_MAX_NUM_FEATURES" '
        '"$COLMAP_RECONSTRUCTION_SIFT_MAX_NUM_MATCHES" '
        '"$COLMAP_RECONSTRUCTION_SINGLE_CAMERA" '
        '"$COLMAP_RECONSTRUCTION_CAMERA_MODEL" '
        '"$COLMAP_RECONSTRUCTION_SIFT_USE_GPU" '
        '"$COLMAP_RECONSTRUCTION_MATCH_USE_GPU" '
        '"$COLMAP_RECONSTRUCTION_SIFT_NUM_THREADS" '
        '"$COLMAP_RECONSTRUCTION_MATCH_NUM_THREADS"\n',
        env={
            "COLMAP_CONFIG_PATH": str(config_path),
            "COLMAP_PRESET": "test",
            "COLMAP_MATCHING": "exhaustive",
            "COLMAP_SFM_MODE": "global",
        },
    )

    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.splitlines() == [
        "exhaustive",
        "global",
        "1234",
        "2345",
        "3456",
        "false",
        "SIMPLE_RADIAL",
        "0",
        "0",
        "2",
        "3",
    ]


def test_reconstruction_owner_runs_incremental_phases_in_order(tmp_path: Path) -> None:
    """Execute feature, sequential-match, and incremental mapper phases in order."""

    config_path = tmp_path / "colmap.yaml"
    command_log = tmp_path / "commands.log"
    images_dir = tmp_path / "images"
    colmap_root = tmp_path / "colmap"
    images_dir.mkdir()
    write_preset(config_path)
    proc = run_reconstruction_shell(
        "colmap() {\n"
        '  if [[ "${2:-}" == "-h" ]]; then printf \'legacy CLI\\n\'; return; fi\n'
        '  if [[ "$1" == "--version" ]]; then printf \'COLMAP test\\n\'; return; fi\n'
        '  printf \'%s\\n\' "$1" >>"$COMMAND_LOG"\n'
        "}\n"
        "tee() { command cat; }\n"
        "timing_log() { :; }\n"
        "maybe_checkpoint_after_phase() { :; }\n"
        f"run_colmap_reconstruction '{colmap_root / 'database.db'}' "
        f"'{images_dir}' '{colmap_root}'\n",
        env={
            "COLMAP_CONFIG_PATH": str(config_path),
            "COLMAP_PRESET": "test",
            "COMMAND_LOG": str(command_log),
        },
    )

    assert proc.returncode == 0, proc.stderr
    assert command_log.read_text(encoding="utf-8").splitlines() == [
        "feature_extractor",
        "sequential_matcher",
        "mapper",
    ]


def test_additional_pairs_can_match_cached_features_without_reconstruction(tmp_path):
    """Repair chronological links without extracting features or running a mapper."""
    config = tmp_path / "colmap.yaml"
    write_preset(config)
    pairs = tmp_path / "pairs.txt"
    pairs.write_text("capture-1.jpg capture-2.jpg\n")
    commands = tmp_path / "commands.log"
    result = run_reconstruction_shell(
        'colmap() { if [[ "${2:-}" == "-h" || "$1" == "--version" ]]; then return; fi; '
        'printf "%s\\n" "$@" >>"$COMMAND_LOG"; }\n'
        "timing_log() { :; }; maybe_checkpoint_after_phase() { :; }\n"
        f"run_colmap_pair_matching '{tmp_path / 'database.db'}' '{pairs}'\n",
        env={
            "COLMAP_CONFIG_PATH": str(config),
            "COLMAP_PRESET": "test",
            "COMMAND_LOG": str(commands),
            "COLMAP_GPU_COUNT": "0",
        },
    )
    assert result.returncode == 0, result.stderr
    args = commands.read_text().splitlines()
    assert args[0] == "matches_importer"
    assert args[args.index("--match_list_path") + 1] == str(pairs)
    assert args[args.index("--match_type") + 1] == "pairs"
    assert args[args.index("--SiftMatching.max_num_matches") + 1] == "3456"
    assert not {"feature_extractor", "sequential_matcher", "mapper"} & set(args)


@pytest.mark.parametrize("use_gpu", ["0", "1"])
def test_mapping_can_resume_without_repeating_features_or_matches(
    tmp_path: Path, use_gpu: str
) -> None:
    """Run a separately allocated mapping stage from a retained pose snapshot."""
    config = tmp_path / "colmap.yaml"
    write_preset(config)
    snapshot = tmp_path / "saved-model"
    snapshot.mkdir()
    commands = tmp_path / "commands.log"
    proc = run_reconstruction_shell(
        'colmap() { if [[ "${2:-}" == "-h" || "$1" == "--version" ]]; '
        'then echo "--Mapper.ba_use_gpu"; return; fi; '
        'printf "%s\\n" "$@" >>"$COMMAND_LOG"; }\n'
        'gpu_solver_capabilities() { printf "GPU capabilities checked\\n"; }\n'
        "tee() { command cat; }\n"
        "timing_log() { :; }; maybe_checkpoint_after_phase() { :; }\n"
        f"run_colmap_mapping '{tmp_path / 'database.db'}' "
        f"'{tmp_path / 'images'}' '{tmp_path / 'colmap'}'\n",
        env={
            "COLMAP_CONFIG_PATH": str(config),
            "COLMAP_PRESET": "test",
            "COMMAND_LOG": str(commands),
            "COLMAP_GPU_COUNT": use_gpu,
            "COLMAP_MAPPER_USE_GPU": use_gpu,
            "COLMAP_MAPPER_INPUT_PATH": str(snapshot),
            "COLMAP_MAPPER_NUM_THREADS": "8",
            "COLMAP_SNAPSHOT_FRAMES_FREQ": "100",
        },
    )
    assert proc.returncode == 0, proc.stderr
    args = commands.read_text().splitlines()
    assert args[0] == "mapper"
    assert "feature_extractor" not in args
    assert "sequential_matcher" not in args
    assert args[args.index("--Mapper.ba_use_gpu") + 1] == use_gpu
    assert args[args.index("--input_path") + 1] == str(snapshot)
    assert args[args.index("--Mapper.snapshot_frames_freq") + 1] == "100"
    assert args[args.index("--Mapper.num_threads") + 1] == "8"
    assert "--Mapper.image_list_path" not in args
    assert ("GPU capabilities checked" in proc.stdout) == (use_gpu == "1")


@pytest.mark.parametrize("resumed", [True, False])
def test_resumed_model_moves_to_the_first_model_folder(tmp_path: Path, resumed: bool) -> None:
    """Give a resumed model the numbered layout that the registration screen reads."""
    config = tmp_path / "colmap.yaml"
    write_preset(config)
    sparse = tmp_path / "sparse"
    model = sparse if resumed else sparse / "0"
    model.mkdir(parents=True)
    names = ("cameras.bin", "frames.bin", "images.bin", "points3D.bin", "rigs.bin")
    for name in names:
        (model / name).write_text(name)
    proc = run_reconstruction_shell(
        f"number_resumed_colmap_model '{sparse}'\n",
        env={"COLMAP_CONFIG_PATH": str(config)},
    )
    assert proc.returncode == 0, proc.stderr
    assert sorted(path.name for path in sparse.iterdir()) == ["0"]
    assert {path.name: path.read_text() for path in (sparse / "0").iterdir()} == {
        name: name for name in names
    }


def _timed_mapping(
    tmp_path: Path, status: int, **env: str
) -> subprocess.CompletedProcess[str]:
    """Run CPU mapping with a stubbed handoff module that records its arguments."""
    config = tmp_path / "colmap.yaml"
    write_preset(config)
    return run_reconstruction_shell(
        'colmap() { if [[ "${2:-}" == "-h" || "$1" == "--version" ]]; '
        'then echo "--Mapper.ba_use_gpu"; return; fi; return 9; }\n'
        # The preset decoder also runs python3, so only the handoff module is stubbed.
        'python3() { if [[ "${2:-}" != splat.scripts.colmap_mapping_handoff ]]; then '
        'command python3 "$@"; return; fi; printf "%s\\n" "$@" >"$COMMAND_LOG"; '
        f'echo "handoff output"; return {status}; }}\n'
        "timing_log() { :; }; maybe_checkpoint_after_phase() { :; }\n"
        f"run_colmap_mapping '{tmp_path / 'database.db'}' "
        f"'{tmp_path / 'images'}' '{tmp_path / 'colmap'}'\n",
        env={
            "COLMAP_CONFIG_PATH": str(config),
            "COLMAP_PRESET": "test",
            "COMMAND_LOG": str(tmp_path / "commands.log"),
            "COLMAP_GPU_COUNT": "0",
            "COLMAP_MAPPER_USE_GPU": "0",
            **env,
        },
    )


def test_timed_cpu_mapping_runs_under_the_handoff_module(tmp_path: Path) -> None:
    """Stop the CPU mapper inside its budget and resume from the given input model."""
    handoff, snapshot = tmp_path / "handoff", tmp_path / "attempt-1"
    proc = _timed_mapping(
        tmp_path,
        0,
        COLMAP_MAPPER_TIMEOUT_SECONDS="600",
        COLMAP_MAPPING_HANDOFF=str(handoff),
        COLMAP_SNAPSHOT_FRAMES_FREQ="50",
        COLMAP_MAPPER_INPUT_PATH=str(snapshot.parent),
    )
    assert proc.returncode == 0, proc.stderr
    args = (tmp_path / "commands.log").read_text().splitlines()
    split = args.index("--")
    assert args[:3] == ["-m", "splat.scripts.colmap_mapping_handoff", "run"]
    assert 590 <= int(args[args.index("--timeout") + 1]) <= 600
    assert args[args.index("--snapshots") + 1] == str(tmp_path / "colmap/snapshots")
    assert args[args.index("--handoff") + 1] == str(handoff)
    assert args[args.index("--input") + 1] == str(snapshot.parent)
    mapper = args[split + 1 :]
    assert mapper[:2] == ["colmap", "mapper"]
    assert mapper[mapper.index("--Mapper.snapshot_frames_freq") + 1] == "50"
    assert mapper[mapper.index("--input_path") + 1] == str(snapshot.parent)
    assert mapper[mapper.index("--Mapper.ba_use_gpu") + 1] == "0"
    assert (tmp_path / "logs/colmap_mapper.log").read_text() == "handoff output\n"


def test_timed_mapping_keeps_the_handoff_status(tmp_path: Path) -> None:
    """Exit with status 4 after a handoff, so the owner can start the next attempt."""
    proc = _timed_mapping(
        tmp_path,
        4,
        COLMAP_MAPPER_TIMEOUT_SECONDS="600",
        COLMAP_MAPPING_HANDOFF=str(tmp_path / "handoff"),
        COLMAP_SNAPSHOT_FRAMES_FREQ="50",
    )
    assert proc.returncode == 4
    assert "--input" not in (tmp_path / "commands.log").read_text().splitlines()


@pytest.mark.parametrize(
    "env, message",
    [
        ({"COLMAP_MAPPER_TIMEOUT_SECONDS": "10m"}, "must be a positive integer"),
        ({}, "requires COLMAP_MAPPING_HANDOFF"),
        ({"COLMAP_MAPPING_HANDOFF": "h", "COLMAP_SNAPSHOT_FRAMES_FREQ": "0"}, "FRAMES_FREQ"),
    ],
)
def test_timed_mapping_rejects_an_incomplete_handoff_setup(
    tmp_path: Path, env: dict[str, str], message: str
) -> None:
    """Refuse a timed mapper without a budget, a handoff root or periodic snapshots."""
    settings = {
        "COLMAP_MAPPER_TIMEOUT_SECONDS": "600",
        "COLMAP_SNAPSHOT_FRAMES_FREQ": "50",
        **env,
    }
    proc = _timed_mapping(tmp_path, 0, **settings)
    assert proc.returncode != 0
    assert message in proc.stderr
    assert not (tmp_path / "commands.log").exists()


@pytest.mark.parametrize("selection", ["valid", "missing", "empty", "whitespace", "global"])
def test_mapping_restricts_reconstruction_to_selected_images(
    tmp_path: Path, selection: str
) -> None:
    """Use native image selection for independent models without repeating matching."""
    config = tmp_path / "colmap.yaml"
    write_preset(config)
    image_list = tmp_path / "selected images.txt"
    if selection != "missing":
        image_list.write_text(
            ""
            if selection == "empty"
            else " \n\t\n"
            if selection == "whitespace"
            else "scan/train_0001.jpg\n"
        )
    commands = tmp_path / "commands.log"
    proc = run_reconstruction_shell(
        'colmap() { if [[ "${2:-}" == "-h" || "$1" == "--version" ]]; '
        'then echo "legacy CLI"; return; fi; '
        'printf "%s\\n" "$@" >>"$COMMAND_LOG"; }\n'
        "timing_log() { :; }; maybe_checkpoint_after_phase() { :; }\n"
        f"run_colmap_mapping '{tmp_path / 'database.db'}' "
        f"'{tmp_path / 'images'}' '{tmp_path / 'colmap'}'\n",
        env={
            "COLMAP_CONFIG_PATH": str(config),
            "COLMAP_PRESET": "test",
            "COMMAND_LOG": str(commands),
            "COLMAP_MAPPER_IMAGE_LIST": str(image_list),
            "COLMAP_SFM_MODE": "global" if selection == "global" else "incremental",
        },
    )
    if selection != "valid":
        assert proc.returncode != 0
        assert not commands.exists()
        assert (
            "Image selection requires incremental mapping"
            if selection == "global"
            else "COLMAP image list is missing or empty"
        ) in proc.stderr
        return
    assert proc.returncode == 0, proc.stderr
    args = commands.read_text().splitlines()
    assert args[0] == "mapper"
    assert args[args.index("--Mapper.image_list_path") + 1] == str(image_list)
    assert "feature_extractor" not in args
    assert "matches_importer" not in args


@pytest.mark.parametrize(
    "allocation,capabilities,fallback,expected",
    [
        ("0", "0", False, "requires COLMAP_GPU_COUNT"),
        ("1", "2", False, "Ceres CUDA and cuDSS support is required"),
        ("1", "0", True, "GPU mapping used a CPU fallback"),
    ],
)
def test_gpu_mapping_rejects_unusable_allocation_and_cpu_fallback(
    tmp_path: Path,
    allocation: str,
    capabilities: str,
    fallback: bool,
    expected: str,
) -> None:
    """Block GPU promotion when the requested device or solver is unusable."""
    config = tmp_path / "colmap.yaml"
    write_preset(config)
    warning = "GPU bundle adjustment failed, retrying with CPU." if fallback else ""
    proc = run_reconstruction_shell(
        'colmap() { if [[ "${2:-}" == "-h" || "$1" == "--version" ]]; '
        f'then echo "--Mapper.ba_use_gpu"; return; fi; echo "{warning}"; }}\n'
        f"gpu_solver_capabilities() {{ return {capabilities}; }}\n"
        "timing_log() { :; }; maybe_checkpoint_after_phase() { :; }\n"
        f"run_colmap_mapping '{tmp_path / 'database.db'}' "
        f"'{tmp_path / 'images'}' '{tmp_path / 'colmap'}'\n",
        env={
            "COLMAP_CONFIG_PATH": str(config),
            "COLMAP_PRESET": "test",
            "COLMAP_GPU_COUNT": allocation,
            "COLMAP_MAPPER_USE_GPU": "1",
        },
    )
    assert proc.returncode != 0
    assert expected in proc.stderr


def test_gpu_mapping_stops_when_fallback_is_reported(tmp_path: Path) -> None:
    """Release a GPU stage before a long CPU fallback finishes."""
    config = tmp_path / "colmap.yaml"
    write_preset(config)
    executable = tmp_path / "bin" / "colmap"
    executable.parent.mkdir()
    write_executable(
        executable,
        f"#!{sys.executable}\n"
        "import os,pathlib,sys,time\n"
        "if '-h' in sys.argv or '--version' in sys.argv:\n"
        "    print('--Mapper.ba_use_gpu'); raise SystemExit(0)\n"
        "pathlib.Path(os.environ['MAPPER_PID_FILE']).write_text(str(os.getpid()))\n"
        "print('GPU bundle adjustment failed, retrying with CPU.',flush=True)\n"
        "time.sleep(10)\n",
    )
    pid_file = tmp_path / "mapper.pid"
    started = time.monotonic()
    proc = run_reconstruction_shell(
        'unset -f colmap\nexport PATH="$FAKE_BIN:$PATH"\n'
        "gpu_solver_capabilities() { return 0; }\n"
        "timing_log() { :; }; maybe_checkpoint_after_phase() { :; }\n"
        f"run_colmap_mapping '{tmp_path / 'database.db'}' "
        f"'{tmp_path / 'images'}' '{tmp_path / 'colmap'}'\n",
        env={
            "COLMAP_CONFIG_PATH": str(config),
            "COLMAP_PRESET": "test",
            "COLMAP_GPU_COUNT": "1",
            "COLMAP_MAPPER_USE_GPU": "1",
            "FAKE_BIN": str(executable.parent),
            "MAPPER_PID_FILE": str(pid_file),
        },
    )
    assert proc.returncode != 0
    assert "GPU mapping used a CPU fallback" in proc.stderr
    assert time.monotonic() - started < 5
    mapper_pid = int(pid_file.read_text())
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline and process_exists(mapper_pid):
        time.sleep(0.05)
    assert not process_exists(mapper_pid), "the fallback stop left the mapper running"


def test_gpu_mapping_returns_the_mapper_failure_status(tmp_path: Path) -> None:
    """Fail the GPU stage with the mapper status when the mapper stops without a fallback."""
    config = tmp_path / "colmap.yaml"
    write_preset(config)
    proc = run_reconstruction_shell(
        'colmap() { if [[ "${2:-}" == "-h" || "$1" == "--version" ]]; '
        'then echo "--Mapper.ba_use_gpu"; return; fi; echo "mapper stopped"; return 3; }\n'
        "gpu_solver_capabilities() { return 0; }\n"
        "timing_log() { :; }; maybe_checkpoint_after_phase() { :; }\n"
        f"run_colmap_mapping '{tmp_path / 'database.db'}' "
        f"'{tmp_path / 'images'}' '{tmp_path / 'colmap'}'\n",
        env={
            "COLMAP_CONFIG_PATH": str(config),
            "COLMAP_PRESET": "test",
            "COLMAP_GPU_COUNT": "1",
            "COLMAP_MAPPER_USE_GPU": "1",
        },
    )
    assert proc.returncode == 3, proc.stderr
    assert "mapper stopped" in proc.stdout
    assert (tmp_path / "logs" / "colmap_mapper.log").read_text() == "mapper stopped\n"
    assert "CPU fallback" not in proc.stderr


@pytest.mark.parametrize("mapper_status", [0, 3])
def test_gpu_mapping_keeps_the_mapper_status_when_bash_reaps_the_substitution_first(
    tmp_path: Path, mapper_status: int
) -> None:
    """Return the mapper status even when the shell has lost the status of the substitution.

    Under load, bash 5.2 can reap the process substitution that feeds the reader before `wait`
    asks for it, and `wait` then returns 255. Pipeline 99930 failed so. The stub `wait` returns
    255 in the top shell on each call, and keeps the real builtin in subshells.
    """
    config = tmp_path / "colmap.yaml"
    write_preset(config)
    proc = run_reconstruction_shell(
        'wait() { if [[ "$BASHPID" == "$$" ]]; then return 255; fi; builtin wait "$@"; }\n'
        'colmap() { if [[ "${2:-}" == "-h" || "$1" == "--version" ]]; '
        'then echo "--Mapper.ba_use_gpu"; return; fi; '
        f'echo "mapper ran"; return {mapper_status}; }}\n'
        "gpu_solver_capabilities() { return 0; }\n"
        "timing_log() { :; }; maybe_checkpoint_after_phase() { :; }\n"
        f"run_colmap_mapping '{tmp_path / 'database.db'}' "
        f"'{tmp_path / 'images'}' '{tmp_path / 'colmap'}'\n",
        env={
            "COLMAP_CONFIG_PATH": str(config),
            "COLMAP_PRESET": "test",
            "COLMAP_GPU_COUNT": "1",
            "COLMAP_MAPPER_USE_GPU": "1",
        },
    )
    assert proc.returncode == mapper_status, proc.stderr
    assert (tmp_path / "logs" / "colmap_mapper.log").read_text() == "mapper ran\n"
    assert not list((tmp_path / "logs").glob("colmap_mapper.log.status.*"))


def test_reconstruction_owner_runs_global_exhaustive_and_undistort_phases(
    tmp_path: Path,
) -> None:
    """Honor explicit exhaustive/global policy and finish with optional undistortion."""

    config_path = tmp_path / "colmap.yaml"
    command_log = tmp_path / "commands.log"
    images_dir = tmp_path / "images"
    colmap_root = tmp_path / "colmap"
    model_dir = colmap_root / "sparse" / "7"
    images_dir.mkdir()
    model_dir.mkdir(parents=True)
    write_preset(config_path)
    database_path = colmap_root / "database.db"
    database_path.write_bytes(b"database")
    proc = run_reconstruction_shell(
        "colmap() {\n"
        '  if [[ "${2:-}" == "-h" ]]; then printf \'legacy CLI\\n\'; return; fi\n'
        '  if [[ "$1" == "--version" ]]; then printf \'COLMAP test\\n\'; return; fi\n'
        '  printf \'%s\\n\' "$1" >>"$COMMAND_LOG"\n'
        "}\n"
        "tee() { command cat; }\n"
        "timing_log() { :; }\n"
        "maybe_checkpoint_after_phase() { :; }\n"
        "find_first_colmap_model_dir() { printf '%s/7\\n' \"$1\"; }\n"
        f"run_colmap_reconstruction '{database_path}' '{images_dir}' '{colmap_root}'\n",
        env={
            "COLMAP_CONFIG_PATH": str(config_path),
            "COLMAP_PRESET": "test",
            "COLMAP_MATCHING": "exhaustive",
            "COLMAP_SFM_MODE": "global",
            "RUN_UNDISTORT": "1",
            "COMMAND_LOG": str(command_log),
        },
    )

    assert proc.returncode == 0, proc.stderr
    assert command_log.read_text(encoding="utf-8").splitlines() == [
        "feature_extractor",
        "exhaustive_matcher",
        "view_graph_calibrator",
        "global_mapper",
        "image_undistorter",
    ]
    assert (colmap_root / "database_global.db").read_bytes() == b"database"


@pytest.mark.parametrize("matching", ["sequential", "exhaustive", "pairs"])
def test_native_matcher_initialization_error_stops_the_workflow(tmp_path, matching):
    """Native COLMAP may return zero when its GPU feature matcher failed to initialize."""
    config = tmp_path / "colmap.yaml"
    write_preset(config)
    pairs = tmp_path / "pairs.txt"
    pairs.write_text("a.jpg b.jpg\n")
    mapped = tmp_path / "mapper-ran"
    script = f"""
colmap() {{
  if [[ "${{2:-}}" == "-h" ]]; then echo 'legacy CLI'; return; fi
  case "$1" in
    --version) echo 'COLMAP test' ;;
    feature_extractor) return 0 ;;
    sequential_matcher|exhaustive_matcher|matches_importer)
      echo 'E20261114 feature_matching_utils.cc:101] Failed to create feature matcher.' >&2
      return 0 ;;
    mapper) touch '{mapped}' ;;
    *) return 1 ;;
  esac
}}
"""
    if matching == "pairs":
        script += f"run_colmap_pair_matching '{tmp_path / 'database.db'}' '{pairs}'\n"
    else:
        script += (
            f"run_colmap_reconstruction '{tmp_path / 'database.db'}' "
            f"'{tmp_path}' '{tmp_path / 'colmap'}'\n"
        )
    result = run_reconstruction_shell(
        script,
        env={
            "COLMAP_CONFIG_PATH": str(config),
            "COLMAP_PRESET": "test",
            "COLMAP_MATCHING": "exhaustive" if matching == "exhaustive" else "sequential",
        },
    )
    assert result.returncode != 0
    assert "COLMAP feature matcher failed" in result.stderr
    assert not mapped.exists()
