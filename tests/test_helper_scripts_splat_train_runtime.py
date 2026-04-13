"""Training-runtime coverage tests for splat trainer shell flows."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tests.test_helper_scripts_test_support import (
    build_dataset_mkdir_command,
    build_frame_names,
    build_splat_train_layout,
    build_train_runtime_stubs,
    build_train_script,
    build_transforms_json,
    install_fake_colmap,
    install_fake_rsync,
    run_train_script,
    shell_quote,
)


class HelperScriptSplatTrainRuntimeCoverageTests(unittest.TestCase):
    """Exercise the trainer runtime shell helpers and failure handling."""

    def test_run_train_cleans_up_only_after_successful_train(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            layout = build_splat_train_layout(Path(temp_dir), image_count=7)
            install_fake_rsync(layout.fake_bin)
            install_fake_colmap(layout.fake_bin)

            frame_names = build_frame_names(7)
            frame_name_list = " ".join(frame_names)
            quoted_dataset_dir = shell_quote(layout.dataset_dir)
            train_done = layout.root / "train_done.txt"
            cleanup_called = layout.root / "cleanup_called.txt"
            stub_lines = build_train_runtime_stubs(
                verbose=True,
                include_stop_checkpoint_loop=True,
            )
            stub_lines.extend(
                [
                    "tee() {",
                    '  if [[ "${1:-}" == "-a" ]]; then',
                    "    shift",
                    "  fi",
                    "  cat >/dev/null",
                    "}",
                    "cleanup_inputs() {",
                    f"  test -f {shell_quote(train_done)}",
                    f"  printf 'cleaned\\n' > {shell_quote(cleanup_called)}",
                    "}",
                ]
            )
            runtime_lines = [
                "ns_process_data() {",
                f"  {build_dataset_mkdir_command(layout)}",
                f"  cat > {shell_quote(layout.dataset_dir / 'transforms.json')} <<'JSON'",
                build_transforms_json(frame_names),
                "JSON",
                "  for subdir in images images_2 images_4 images_8; do",
                f"    for frame_name in {frame_name_list}; do",
                f'      printf \'jpg\' > {quoted_dataset_dir}/"$subdir"/"$frame_name"',
                "    done",
                "  done",
                "  return 0",
                "}",
                "ns_train() {",
                f"  printf 'trained\\n' > {shell_quote(train_done)}",
                "  return 0",
                "}",
            ]

            result = run_train_script(
                build_train_script(
                    layout,
                    runtime_lines=runtime_lines,
                    skip_process_data=False,
                    stub_lines=stub_lines,
                )
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(train_done.exists())
            self.assertTrue(cleanup_called.exists())

    def test_run_train_reports_failed_training_log_tail(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            layout = build_splat_train_layout(Path(temp_dir), image_count=1)
            install_fake_colmap(layout.fake_bin)

            quoted_dataset_dir = shell_quote(layout.dataset_dir)
            stub_lines = build_train_runtime_stubs(
                verbose=True,
                include_stop_checkpoint_loop=True,
            )
            runtime_lines = [
                "ns_process_data() {",
                f"  {build_dataset_mkdir_command(layout)}",
                f"  cat > {shell_quote(layout.dataset_dir / 'transforms.json')} <<'JSON'",
                build_transforms_json(build_frame_names(1)),
                "JSON",
                "  for subdir in images images_2 images_4 images_8; do",
                f"    printf 'jpg' > {quoted_dataset_dir}/\"$subdir\"/frame_00001.JPG",
                "  done",
                "  return 0",
                "}",
                "ns_train() {",
                "  printf 'train phase started\\n'",
                "  printf 'ns-train: missing device context\\n' >&2",
                "  return 17",
                "}",
            ]

            result = run_train_script(
                build_train_script(
                    layout,
                    runtime_lines=runtime_lines,
                    skip_process_data=False,
                    stub_lines=stub_lines,
                    extra_exports={"LOCAL_SCRATCH": 0},
                )
            )

            self.assertEqual(result.returncode, 17, result.stderr)
            self.assertIn("ERROR: ns-train failed with exit 17", result.stderr)
            self.assertIn("--- tail ", result.stderr)
            self.assertIn("train phase started", result.stderr)
            self.assertIn("ns-train: missing device context", result.stderr)


if __name__ == "__main__":
    unittest.main()
