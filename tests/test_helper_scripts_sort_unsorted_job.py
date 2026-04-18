"""Regression tests for the in-cluster sorter launch helpers."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.test_ihv_module_loaders import repo_path


REPO_ROOT = repo_path()
TRIGGER_SCRIPT = REPO_ROOT / "scripts" / "trigger_sort_unsorted_job.sh"
INSTALL_CRONJOB_SCRIPT = REPO_ROOT / "mcp" / "scripts" / "install_sort_unsorted_cronjob.sh"
SORTER_DOCKERFILE = REPO_ROOT / "mcp" / "Dockerfile.sort-unsorted"
SORTER_COMMON_HELPER = REPO_ROOT / "mcp" / "scripts" / "sort_unsorted_common.sh"


class SortUnsortedJobScriptTests(unittest.TestCase):
    """Cover the sorter job launcher and CronJob helper scripts."""

    def test_install_cronjob_script_header_documents_configmap_packaging(self) -> None:
        script_text = INSTALL_CRONJOB_SCRIPT.read_text(encoding="utf-8")

        self.assertIn(
            "Install or update the nightly in-cluster unsorted-media sorter CronJob.",
            script_text,
        )
        self.assertIn("packages the sorter entrypoint plus the", script_text)
        self.assertIn("Bundle the current sorter script plus helper modules", script_text)

    def _write_executable(self, path: Path, lines: list[str]) -> None:
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        path.chmod(path.stat().st_mode | 0o111)

    def _install_fake_python(self, bin_dir: Path) -> None:
        self._write_executable(
            bin_dir / "python3",
            [
                "#!/usr/bin/env bash",
                "set -euo pipefail",
                'printf "%s\\n" "$*" >> "$FAKE_PYTHON_LOG"',
                'out_dir="${3:?missing output dir}"',
                'mkdir -p "$out_dir"',
                'printf "<kml><Document/></kml>\\n" > "$out_dir/fallback_block.kml"',
                'printf "1\\n"',
            ],
        )

    def _install_fake_kubectl(self, bin_dir: Path) -> None:
        self._write_executable(
            bin_dir / "kubectl",
            [
                "#!/usr/bin/env bash",
                "set -euo pipefail",
                'printf "%s\\n" "$*" >> "$FAKE_KUBECTL_LOG"',
                'if [[ "${1:-}" == "-n" ]]; then',
                "  shift 2",
                "fi",
                'if [[ "${1:-}" == "create" && "${2:-}" == "configmap" ]]; then',
                '  if [[ " $* " == *" --dry-run=client "* ]]; then',
                '    printf "apiVersion: v1\\nkind: ConfigMap\\n"',
                "  fi",
                "  exit 0",
                "fi",
                'if [[ "${1:-}" == "apply" && "${2:-}" == "-f" && "${3:-}" == "-" ]]; then',
                "  cat >/dev/null",
                "  exit 0",
                "fi",
                'if [[ "${1:-}" == "apply" && "${2:-}" == "-f" && -f "${3:-}" ]]; then',
                '  cat "${3}" >> "$FAKE_KUBECTL_LOG"',
                '  printf "\n" >> "$FAKE_KUBECTL_LOG"',
                "  exit 0",
                "fi",
                'if [[ "${1:-}" == "apply" ]]; then',
                "  exit 0",
                "fi",
                'if [[ "${1:-}" == "get" && "${2:-}" == "pods" ]]; then',
                '  printf "fake-sorter-pod"',
                "  exit 0",
                "fi",
                'if [[ "${1:-}" == "logs" ]]; then',
                '  printf "sorter log output\\n"',
                "  exit 0",
                "fi",
                'if [[ "${1:-}" == "get" && "${2:-}" == "job" ]]; then',
                '  printf "NAME READY STATUS\\n"',
                "  exit 0",
                "fi",
                "exit 0",
            ],
        )

    def _build_temp_repo(self, temp_root: Path) -> Path:
        repo_root = temp_root / "repo"
        (repo_root / "scripts").mkdir(parents=True)
        (repo_root / "scripts" / "ihv_sorter").mkdir(parents=True)
        (repo_root / "mcp" / "scripts").mkdir(parents=True)
        (repo_root / "mcp" / "k8s").mkdir(parents=True)
        (repo_root / "GIS").mkdir(parents=True)

        shutil.copy2(TRIGGER_SCRIPT, repo_root / "scripts" / TRIGGER_SCRIPT.name)
        shutil.copy2(
            INSTALL_CRONJOB_SCRIPT,
            repo_root / "mcp" / "scripts" / INSTALL_CRONJOB_SCRIPT.name,
        )
        (repo_root / "mcp" / "k8s" / "sort-unsorted-job.yaml").write_text(
            (REPO_ROOT / "mcp" / "k8s" / "sort-unsorted-job.yaml").read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        (repo_root / "mcp" / "k8s" / "sort-unsorted-cronjob.yaml").write_text(
            (REPO_ROOT / "mcp" / "k8s" / "sort-unsorted-cronjob.yaml").read_text(
                encoding="utf-8"
            ),
            encoding="utf-8",
        )
        shutil.copy2(
            SORTER_COMMON_HELPER,
            repo_root / "mcp" / "scripts" / SORTER_COMMON_HELPER.name,
        )
        (repo_root / "scripts" / "ihv_sorter" / "sort_unsorted_media_by_block.py").write_text(
            "print('sorter')\n",
            encoding="utf-8",
        )
        (repo_root / "scripts" / "ihv_sorter" / "__init__.py").write_text(
            "# helper package\n",
            encoding="utf-8",
        )
        (repo_root / "scripts" / "ihv_sorter" / "orchestration.py").write_text(
            "# helper module\n",
            encoding="utf-8",
        )
        (repo_root / "GIS" / "IHV 2026-03-25.kmz").write_bytes(b"kmz")
        return repo_root

    def test_trigger_script_accepts_dated_kmz_exports(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            repo_root = self._build_temp_repo(temp_root)
            fake_bin = temp_root / "bin"
            fake_bin.mkdir()
            python_log = temp_root / "python.log"
            kubectl_log = temp_root / "kubectl.log"
            self._install_fake_python(fake_bin)
            self._install_fake_kubectl(fake_bin)

            env = os.environ.copy()
            env.update(
                {
                    "PATH": f"{fake_bin}:/usr/bin:/bin",
                    "FAKE_PYTHON_LOG": str(python_log),
                    "FAKE_KUBECTL_LOG": str(kubectl_log),
                    "HOME": str(temp_root),
                    "NAMESPACE": "ihv-cenic",
                }
            )

            result = subprocess.run(
                ["bash", str(repo_root / "scripts" / TRIGGER_SCRIPT.name)],
                cwd=temp_root,
                env=env,
                check=False,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Job submitted:", result.stdout)

            kubectl_lines = kubectl_log.read_text(encoding="utf-8").splitlines()
            self.assertTrue(any("create configmap" in line for line in kubectl_lines))
            self.assertTrue(
                any("ihv_sorter__orchestration.py=" in line for line in kubectl_lines)
            )
            self.assertTrue(any("IHV_UPLOAD/GIS/IHV" in line for line in kubectl_lines))
            self.assertTrue(any("get pods" in line for line in kubectl_lines))
            self.assertTrue(any("logs -f fake-sorter-pod" in line for line in kubectl_lines))

    def test_install_cronjob_script_accepts_dated_kmz_exports(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            repo_root = self._build_temp_repo(temp_root)
            fake_bin = temp_root / "bin"
            fake_bin.mkdir()
            python_log = temp_root / "python.log"
            kubectl_log = temp_root / "kubectl.log"
            self._install_fake_python(fake_bin)
            self._install_fake_kubectl(fake_bin)

            env = os.environ.copy()
            env.update(
                {
                    "PATH": f"{fake_bin}:/usr/bin:/bin",
                    "FAKE_PYTHON_LOG": str(python_log),
                    "FAKE_KUBECTL_LOG": str(kubectl_log),
                    "HOME": str(temp_root),
                    "NAMESPACE": "ihv-cenic",
                }
            )

            result = subprocess.run(
                ["bash", str(repo_root / "mcp" / "scripts" / INSTALL_CRONJOB_SCRIPT.name)],
                cwd=temp_root,
                env=env,
                check=False,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Installed CronJob", result.stdout)

            kubectl_lines = kubectl_log.read_text(encoding="utf-8").splitlines()
            self.assertTrue(any("create configmap" in line for line in kubectl_lines))
            self.assertTrue(
                any("ihv_sorter__orchestration.py=" in line for line in kubectl_lines)
            )
            self.assertTrue(any("IHV_UPLOAD/GIS/IHV" in line for line in kubectl_lines))
            self.assertTrue(any("apply -f" in line for line in kubectl_lines))

    def test_shared_sorter_helper_builds_configmap_args(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            repo_root = self._build_temp_repo(temp_root)

            result = subprocess.run(
                [
                    "bash",
                    "-c",
                    "source '"
                    + str(repo_root / "mcp" / "scripts" / SORTER_COMMON_HELPER.name)
                    + "'\n"
                    + "sort_unsorted_build_configmap_args '"
                    + str(repo_root / "scripts" / "ihv_sorter" / "sort_unsorted_media_by_block.py")
                    + "' '"
                    + str(repo_root / "scripts" / "ihv_sorter")
                    + "'\n"
                    + "printf '%s\n' \"${SORT_UNSORTED_CONFIGMAP_ARGS[@]}\"\n",
                ],
                cwd=REPO_ROOT,
                env={"PATH": "/usr/bin:/bin"},
                check=False,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(
                "--from-file=sort_unsorted_media_by_block.py=",
                result.stdout,
            )
            self.assertIn(
                "--from-file=ihv_sorter__orchestration.py=",
                result.stdout,
            )

    def test_sorter_dockerfile_installs_latest_exiftool(self) -> None:
        dockerfile_text = SORTER_DOCKERFILE.read_text(encoding="utf-8")
        self.assertIn("cpanm --notest Image::ExifTool", dockerfile_text)
        self.assertIn("awscli", dockerfile_text)
        self.assertIn("perl", dockerfile_text)

    def test_sorter_job_templates_use_sorter_image_placeholder(self) -> None:
        job_yaml = (REPO_ROOT / "mcp" / "k8s" / "sort-unsorted-job.yaml").read_text(
            encoding="utf-8"
        )
        cron_yaml = (REPO_ROOT / "mcp" / "k8s" / "sort-unsorted-cronjob.yaml").read_text(
            encoding="utf-8"
        )

        self.assertIn("image: __SORTER_IMAGE__", job_yaml)
        self.assertIn("image: __SORTER_IMAGE__", cron_yaml)

    def test_sorter_job_templates_set_pythonpath_for_repo_imports(self) -> None:
        repo_root = Path(__file__).resolve().parents[1]
        job_yaml = (repo_root / "mcp" / "k8s" / "sort-unsorted-job.yaml").read_text()
        cron_yaml = (repo_root / "mcp" / "k8s" / "sort-unsorted-cronjob.yaml").read_text()

        self.assertIn('export PYTHONPATH="/work/repo${PYTHONPATH:+:${PYTHONPATH}}"', job_yaml)
        self.assertIn('export PYTHONPATH="/work/repo${PYTHONPATH:+:${PYTHONPATH}}"', cron_yaml)
        self.assertIn(
            "/work/repo/scripts/ihv_sorter/sort_unsorted_media_by_block.py",
            job_yaml,
        )
        self.assertIn(
            "/work/repo/scripts/ihv_sorter/sort_unsorted_media_by_block.py",
            cron_yaml,
        )
        self.assertNotIn(
            "/work/repo/scripts/sort_unsorted_media_by_block.py",
            job_yaml,
        )
        self.assertNotIn(
            "/work/repo/scripts/sort_unsorted_media_by_block.py",
            cron_yaml,
        )


if __name__ == "__main__":
    unittest.main()
