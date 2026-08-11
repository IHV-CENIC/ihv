"""Guard direct Nerfstudio runtime/output ownership across maintained execution contexts."""

from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).parents[1]
TRAINER_ROOT = ROOT / "splat/images/splat-trainer"
RUNTIME_HELPERS = TRAINER_ROOT / "nerfstudio_runtime_helpers.sh"
OUTPUT_HELPERS = TRAINER_ROOT / "nerfstudio_output_helpers.sh"


def test_nerfstudio_helpers_have_disjoint_runtime_and_output_ownership() -> None:
    """Keep commands and cache validation out of provenance and finalization policy."""

    runtime_source = RUNTIME_HELPERS.read_text(encoding="utf-8")
    output_source = OUTPUT_HELPERS.read_text(encoding="utf-8")

    for function_name in (
        "run_nerfstudio_entrypoint",
        "ns_process_data",
        "ns_train",
        "ns_export",
        "ns_render",
        "resolve_nerfstudio_checkpoint_args",
        "validate_nerfstudio_dataset",
        "repair_nerfstudio_cache",
    ):
        assert f"{function_name}()" in runtime_source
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
        assert f"{function_name}()" not in runtime_source
    assert not (TRAINER_ROOT / "nerfstudio_helpers.sh").exists()


def test_nerfstudio_execution_contexts_stage_both_direct_owners() -> None:
    """Source or copy both owners in every maintained trainer and standalone path."""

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

    for filename in (
        "nerfstudio_runtime_helpers.sh",
        "nerfstudio_output_helpers.sh",
    ):
        assert all(filename in source for source in sources.values())
    assert all("nerfstudio_helpers.sh" not in source for source in sources.values())
