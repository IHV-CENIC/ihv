"""Regression tests for the GitLab HTTPS push helper."""

from __future__ import annotations

import shutil
import stat
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

from tests.test_ihv_module_loaders import repo_path


REPO_ROOT = repo_path()
SOURCE_SCRIPT = REPO_ROOT / "scripts" / "gitlab_push_https.sh"


class GitlabPushHttpsScriptTests(unittest.TestCase):
    """Validate repo-root resolution and remote construction."""

    def test_script_header_documents_pat_workflow(self) -> None:
        script_text = SOURCE_SCRIPT.read_text(encoding="utf-8")

        self.assertIn(
            (
                "Push this repository to the NRP GitLab project over HTTPS using "
                "repo-local PAT settings."
            ),
            script_text,
        )
        self.assertIn("VERIFY_ONLY=1 bash scripts/gitlab_push_https.sh", script_text)
        self.assertIn("GITLAB_TOKEN", script_text)

    def test_script_uses_repo_local_env_and_ihv_cenic_remote(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            repo_root = temp_root / "repo"
            scripts_dir = repo_root / "scripts"
            bin_dir = temp_root / "bin"
            log_path = temp_root / "git.log"
            state_path = temp_root / "git-state.txt"

            scripts_dir.mkdir(parents=True)
            bin_dir.mkdir(parents=True)
            shutil.copy2(SOURCE_SCRIPT, scripts_dir / SOURCE_SCRIPT.name)
            (repo_root / ".env").write_text(
                "\n".join(
                    [
                        "GITLAB_URL=https://gitlab.nrp-nautilus.io",
                        "GITLAB_USER=ihv-cenic1",
                        "GITLAB_TOKEN=test-token",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )

            fake_git = bin_dir / "git"
            fake_git.write_text(
                textwrap.dedent(
                    f"""#!/usr/bin/env bash
                    set -euo pipefail
                    printf '%s|%s\n' "$PWD" "$*" >> "{log_path}"
                    if [[ "$1" == "remote" && "$2" == "get-url" ]]; then
                      if [[ -f "{state_path}" ]]; then
                        cat "{state_path}"
                        exit 0
                      fi
                      exit 2
                    fi
                    if [[ "$1" == "remote" && "$2" == "add" ]]; then
                      printf '%s' "$4" > "{state_path}"
                      exit 0
                    fi
                    if [[ "$1" == "remote" && "$2" == "set-url" ]]; then
                      printf '%s' "$4" > "{state_path}"
                      exit 0
                    fi
                    exit 0
                    """
                ),
                encoding="utf-8",
            )
            fake_git.chmod(fake_git.stat().st_mode | stat.S_IXUSR)

            result = subprocess.run(
                ["bash", str(scripts_dir / SOURCE_SCRIPT.name)],
                cwd=temp_root,
                env={
                    "PATH": f"{bin_dir}:{Path('/usr/bin')}:{Path('/bin')}",
                    "HOME": str(temp_root),
                    "VERIFY_ONLY": "1",
                },
                check=False,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(
                "Remote: https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv.git",
                result.stdout,
            )
            self.assertIn("GitLab user: ihv-cenic1", result.stdout)
            self.assertIn("Verified GitLab access for ihv-cenic1", result.stdout)

            log_lines = log_path.read_text(encoding="utf-8").splitlines()
            self.assertGreaterEqual(len(log_lines), 3)
            self.assertTrue(all(line.startswith(f"{repo_root}|") for line in log_lines))
            self.assertTrue(
                any(
                    "remote add gitlab https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv.git"
                    in line
                    for line in log_lines
                )
            )


if __name__ == "__main__":
    unittest.main()
