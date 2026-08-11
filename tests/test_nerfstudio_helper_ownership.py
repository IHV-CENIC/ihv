"""Guard direct Nerfstudio command, dataset, and output ownership."""

from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).parents[1]
TRAINER_ROOT = ROOT / "splat/images/splat-trainer"
COMMAND_HELPERS = TRAINER_ROOT / "nerfstudio_command_helpers.sh"
DATASET_HELPERS = TRAINER_ROOT / "nerfstudio_dataset_helpers.sh"
OUTPUT_HELPERS = TRAINER_ROOT / "nerfstudio_output_helpers.sh"


def test_nerfstudio_helpers_have_disjoint_command_dataset_and_output_ownership() -> None:
    """Keep commands, dataset mutation, and finalization in direct owners."""

    command_source = COMMAND_HELPERS.read_text(encoding="utf-8")
    dataset_source = DATASET_HELPERS.read_text(encoding="utf-8")
    output_source = OUTPUT_HELPERS.read_text(encoding="utf-8")

    for function_name in (
        "run_nerfstudio_entrypoint",
        "ns_process_data",
        "ns_train",
        "ns_export",
        "ns_render",
        "resolve_nerfstudio_checkpoint_args",
    ):
        assert f"{function_name}()" in command_source
        assert f"{function_name}()" not in dataset_source
        assert f"{function_name}()" not in output_source
    for function_name in (
        "prepare_nerfstudio_training_inputs",
        "prepare_nerfstudio_dataset",
        "validate_nerfstudio_dataset",
        "repair_nerfstudio_cache",
    ):
        assert f"{function_name}()" in dataset_source
        assert f"{function_name}()" not in command_source
        assert f"{function_name}()" not in output_source
    for function_name in (
        "write_versions_json",
        "maybe_upload_logs_s3",
        "report_failure_context",
        "upload_training_checkpoint",
        "maybe_upload_s3",
        "cleanup_inputs",
    ):
        assert f"{function_name}()" in output_source
        assert f"{function_name}()" not in command_source
        assert f"{function_name}()" not in dataset_source
    assert not (TRAINER_ROOT / "nerfstudio_helpers.sh").exists()
    assert not (TRAINER_ROOT / "nerfstudio_runtime_helpers.sh").exists()


def test_nerfstudio_execution_contexts_stage_only_their_direct_owners() -> None:
    """Stage dataset mutation only in the precomputed-COLMAP trainer path."""

    sources = {
        "trainer": TRAINER_ROOT.joinpath("run_train.sh").read_text(encoding="utf-8"),
        "dockerfile": TRAINER_ROOT.joinpath("Dockerfile.patch").read_text(encoding="utf-8"),
        "standalone": ROOT.joinpath("splat/scripts/run_nerfstudio_standalone.sh").read_text(
            encoding="utf-8"
        ),
        "configmap": ROOT.joinpath("splat/scripts/submit_nerfstudio_job.sh").read_text(
            encoding="utf-8"
        ),
    }

    for filename in ("nerfstudio_command_helpers.sh", "nerfstudio_output_helpers.sh"):
        assert all(filename in source for source in sources.values())
    for context in ("trainer", "dockerfile"):
        assert "nerfstudio_dataset_helpers.sh" in sources[context]
    for context in ("standalone", "configmap"):
        assert "nerfstudio_dataset_helpers.sh" not in sources[context]
    for retired_filename in (
        "nerfstudio_helpers.sh",
        "nerfstudio_runtime_helpers.sh",
    ):
        assert all(retired_filename not in source for source in sources.values())


def test_trainer_root_delegates_shared_input_resolution_and_dataset_materialization() -> None:
    """Leave the public runner with mode, training, export, and upload orchestration."""

    runner = TRAINER_ROOT.joinpath("run_train.sh").read_text(encoding="utf-8")

    assert runner.count("prepare_nerfstudio_training_inputs") == 2
    assert runner.count("prepare_nerfstudio_dataset") == 1
    assert "prepare_nerfstudio_training_inputs()" not in runner
    assert "prepare_nerfstudio_dataset()" not in runner
    assert "COLMAP_DB_PATH" not in runner
