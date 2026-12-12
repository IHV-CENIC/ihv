"""Guard direct Nerfstudio command, dataset, training, export, and output ownership."""

from __future__ import annotations

from pathlib import Path
import re

import yaml

from tests.support.k8s_manifest_support import pod_spec_of

ROOT = Path(__file__).parents[3]
TRAINER_ROOT = ROOT / "splat/images/splat-trainer"
COMMAND_HELPERS = TRAINER_ROOT / "nerfstudio_command_helpers.sh"
DATASET_HELPERS = TRAINER_ROOT / "nerfstudio_dataset_helpers.sh"
TRAINING_HELPERS = TRAINER_ROOT / "nerfstudio_training_helpers.sh"
EXPORT_HELPERS = TRAINER_ROOT / "nerfstudio_export_helpers.sh"
OUTPUT_HELPERS = TRAINER_ROOT / "nerfstudio_output_helpers.sh"


def test_nerfstudio_helpers_have_disjoint_phase_ownership() -> None:
    """Keep commands, datasets, training, exports, and finalization in direct owners."""

    command_source = COMMAND_HELPERS.read_text(encoding="utf-8")
    dataset_source = DATASET_HELPERS.read_text(encoding="utf-8")
    training_source = TRAINING_HELPERS.read_text(encoding="utf-8")
    export_source = EXPORT_HELPERS.read_text(encoding="utf-8")
    output_source = OUTPUT_HELPERS.read_text(encoding="utf-8")
    all_sources = {
        "command": command_source,
        "dataset": dataset_source,
        "training": training_source,
        "export": export_source,
        "output": output_source,
    }

    for function_name in (
        "run_nerfstudio_entrypoint",
        "ns_process_data",
        "ns_train",
        "ns_export",
        "ns_render",
        "resolve_nerfstudio_checkpoint_args",
    ):
        assert f"{function_name}()" in command_source
        assert all(
            f"{function_name}()" not in source
            for owner, source in all_sources.items()
            if owner != "command"
        )
    for function_name in (
        "prepare_nerfstudio_training_inputs",
        "prepare_nerfstudio_dataset",
        "validate_nerfstudio_dataset",
        "repair_nerfstudio_cache",
    ):
        assert f"{function_name}()" in dataset_source
        assert all(
            f"{function_name}()" not in source
            for owner, source in all_sources.items()
            if owner != "dataset"
        )
    for function_name in (
        "configure_nerfstudio_torch_runtime",
        "run_nerfstudio_training",
    ):
        assert f"{function_name}()" in training_source
        assert all(
            f"{function_name}()" not in source
            for owner, source in all_sources.items()
            if owner != "training"
        )
    assert "export_nerfstudio_artifacts()" in export_source
    assert all(
        "export_nerfstudio_artifacts()" not in source
        for owner, source in all_sources.items()
        if owner != "export"
    )
    for function_name in (
        "write_versions_json",
        "maybe_upload_logs_s3",
        "report_failure_context",
        "upload_training_checkpoint",
        "maybe_upload_s3",
        "cleanup_inputs",
    ):
        assert f"{function_name}()" in output_source
        assert all(
            f"{function_name}()" not in source
            for owner, source in all_sources.items()
            if owner != "output"
        )
    assert not (TRAINER_ROOT / "nerfstudio_helpers.sh").exists()
    assert not (TRAINER_ROOT / "nerfstudio_runtime_helpers.sh").exists()


def test_nerfstudio_execution_contexts_stage_only_their_direct_owners() -> None:
    """Stage dataset, training, and export owners only in the trainer path."""

    sources = {
        "trainer": TRAINER_ROOT.joinpath("run_train.sh").read_text(encoding="utf-8"),
        "dockerfile": TRAINER_ROOT.joinpath("Dockerfile.patch").read_text(encoding="utf-8"),
        "standalone": ROOT.joinpath("splat/scripts/run_nerfstudio_standalone.sh").read_text(
            encoding="utf-8"
        ),
        "operations": ROOT.joinpath("k8s/images/Dockerfile.operations").read_text(
            encoding="utf-8"
        ),
    }

    for filename in ("nerfstudio_command_helpers.sh", "nerfstudio_output_helpers.sh"):
        assert all(filename in source for source in sources.values())
    for context in ("trainer", "dockerfile"):
        assert "nerfstudio_dataset_helpers.sh" in sources[context]
        assert "nerfstudio_training_helpers.sh" in sources[context]
        assert "nerfstudio_export_helpers.sh" in sources[context]
    for context in ("standalone", "operations"):
        assert "nerfstudio_dataset_helpers.sh" not in sources[context]
        assert "nerfstudio_training_helpers.sh" not in sources[context]
        assert "nerfstudio_export_helpers.sh" not in sources[context]
    for retired_filename in (
        "nerfstudio_helpers.sh",
        "nerfstudio_runtime_helpers.sh",
    ):
        assert all(retired_filename not in source for source in sources.values())


def test_trainer_root_delegates_training_and_export_mechanics() -> None:
    """Leave the public runner with mode, input, and finalization composition."""

    runner = TRAINER_ROOT.joinpath("run_train.sh").read_text(encoding="utf-8")

    assert runner.count("prepare_nerfstudio_training_inputs") == 2
    assert runner.count("prepare_nerfstudio_dataset") == 1
    assert runner.count("run_nerfstudio_training") == 1
    assert runner.count("export_nerfstudio_artifacts") == 1
    assert "prepare_nerfstudio_training_inputs()" not in runner
    assert "prepare_nerfstudio_dataset()" not in runner
    assert "run_nerfstudio_training()" not in runner
    assert "export_nerfstudio_artifacts()" not in runner
    assert "COLMAP_DB_PATH" not in runner
    assert "ns_train " not in runner
    assert "ns_export " not in runner
    assert "ns_render " not in runner
    assert "TORCHDYNAMO_DISABLE" not in runner


def test_standalone_job_copies_its_runner_from_the_operations_image() -> None:
    """The Job takes the runner and its sibling helpers from the image, not a ConfigMap."""

    template = yaml.safe_load(
        ROOT.joinpath("splat/k8s/jobs/nerfstudio-standalone.job.yaml").read_text(
            encoding="utf-8"
        )
    )
    pod = pod_spec_of(template)
    installer = pod["initContainers"][0]
    assert installer["name"] == "install-runner"
    assert "/ihv-operations@sha256:" in installer["image"]
    assert installer["command"] == [
        "sh",
        "-ec",
        "cp /opt/ihv/nerfstudio-standalone/*.sh /opt/ihv/bin/",
    ]
    assets = next(volume for volume in pod["volumes"] if volume["name"] == "assets")
    assert assets == {"name": "assets", "emptyDir": {"sizeLimit": "1Mi"}}
    assert all("configMap" not in volume for volume in pod["volumes"])

    dockerfile = ROOT.joinpath("k8s/images/Dockerfile.operations").read_text(encoding="utf-8")
    (copy,) = [
        line for line in dockerfile.splitlines() if "/opt/ihv/nerfstudio-standalone/" in line
    ]
    copied = {Path(source).name for source in copy.split()[1:-1]}
    runner = ROOT.joinpath("splat/scripts/run_nerfstudio_standalone.sh").read_text(
        encoding="utf-8"
    )
    sourced = set(re.findall(r'script_dir\}/([a-z_]+\.sh)"', runner))
    assert copied == {"run_nerfstudio_standalone.sh"} | sourced
