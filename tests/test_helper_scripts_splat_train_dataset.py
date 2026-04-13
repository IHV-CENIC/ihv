"""Dataset-prep coverage tests for splat trainer shell flows."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tests.test_helper_scripts_test_support import (
    DATASET_SUBDIRS,
    build_dataset_mkdir_command,
    build_frame_names,
    build_splat_train_layout,
    build_train_script,
    build_transforms_json,
    install_fake_colmap,
    install_fake_rsync,
    run_train_script,
    shell_quote,
)


class HelperScriptSplatTrainDatasetCoverageTests(unittest.TestCase):
    """Exercise the dataset-preparation branches in the trainer shell helpers."""

    def test_run_train_rebuilds_dataset_when_marker_missing(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            layout = build_splat_train_layout(Path(temp_dir), image_count=1)
            install_fake_rsync(layout.fake_bin)
            install_fake_colmap(layout.fake_bin)

            for subdir in DATASET_SUBDIRS:
                (layout.dataset_dir / subdir).mkdir(parents=True, exist_ok=True)
            (layout.dataset_dir / "transforms.json").write_text("stale", encoding="utf-8")
            (layout.dataset_dir / "images_4" / "frame_00006.JPG").write_bytes(b"stale")

            ns_called = layout.root / "ns_process_data_called.txt"
            runtime_lines = [
                "ns_process_data() {",
                f"  test ! -e {shell_quote(layout.dataset_dir / 'images')}",
                f"  test ! -e {shell_quote(layout.dataset_dir / 'images_2')}",
                f"  test ! -e {shell_quote(layout.dataset_dir / 'images_4')}",
                f"  test ! -e {shell_quote(layout.dataset_dir / 'images_8')}",
                f"  printf 'called\\n' > {shell_quote(ns_called)}",
                "  return 17",
                "}",
            ]

            result = run_train_script(
                build_train_script(
                    layout,
                    runtime_lines=runtime_lines,
                    skip_process_data=True,
                )
            )

            self.assertEqual(result.returncode, 17, result.stderr)
            self.assertTrue(ns_called.exists())
            self.assertFalse((layout.dataset_dir / "images").exists())
            self.assertFalse((layout.dataset_dir / "images_2").exists())
            self.assertFalse((layout.dataset_dir / "images_4").exists())
            self.assertFalse((layout.dataset_dir / "images_8").exists())

    def test_run_train_rejects_incomplete_dataset_after_process_data(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            layout = build_splat_train_layout(Path(temp_dir), image_count=7)
            install_fake_rsync(layout.fake_bin)
            install_fake_colmap(layout.fake_bin)

            frame_names = build_frame_names(7)
            frame_name_list = " ".join(frame_names)
            ns_called = layout.root / "ns_process_data_called.txt"
            quoted_dataset_dir = shell_quote(layout.dataset_dir)
            runtime_lines = [
                "ns_process_data() {",
                f"  {build_dataset_mkdir_command(layout)}",
                f"  cat > {shell_quote(layout.dataset_dir / 'transforms.json')} <<'JSON'",
                build_transforms_json(frame_names),
                "JSON",
                "  for subdir in images images_2 images_8; do",
                f"    for frame_name in {frame_name_list}; do",
                f'      printf \'jpg\' > {quoted_dataset_dir}/"$subdir"/"$frame_name"',
                "    done",
                "  done",
                f"  printf 'jpg' > {quoted_dataset_dir}/images_4/frame_00001.JPG",
                f"  printf 'called\\n' > {shell_quote(ns_called)}",
                "  return 0",
                "}",
            ]

            result = run_train_script(
                build_train_script(
                    layout,
                    runtime_lines=runtime_lines,
                    skip_process_data=False,
                )
            )

            self.assertNotEqual(result.returncode, 0, result.stderr)
            self.assertIn("images_4 is missing 6 frame(s)", result.stderr)
            self.assertTrue(ns_called.exists())
            self.assertTrue((layout.dataset_dir / "images").exists())
            self.assertTrue((layout.dataset_dir / "images_2").exists())
            self.assertTrue((layout.dataset_dir / "images_4").exists())
            self.assertTrue((layout.dataset_dir / "images_8").exists())
            self.assertFalse((layout.dataset_dir / ".ns_process_data_complete").exists())


if __name__ == "__main__":
    unittest.main()
