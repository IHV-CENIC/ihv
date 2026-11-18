"""Environment bootstrap cells for the tracked Nerfstudio notebook."""

from __future__ import annotations

from notebooks.generators.nerfstudio_notebook_cells import (
    NotebookCell,
    code_cell,
    markdown_cell,
)


def build_environment_cells() -> list[NotebookCell]:
    """Build workflow introduction, package, repository, and PATH setup cells."""
    return [
        markdown_cell(
            "# IHV Nerfstudio Standalone Workflow in JupyterHub\n"
            "\n"
            "This notebook is the interactive companion to the production standalone "
            "Nerfstudio\n"
            "Kubernetes Job.\n"
            "\n"
            "Use it when we want to:\n"
            "1. Verify the S3 input data before submitting a training run\n"
            "2. Submit a `ns-process-data` + `ns-train nerfacto` run via the same checked-in "
            "scripts used in production\n"
            "3. Monitor the Kubernetes job while it runs\n"
            "4. Inspect the S3 output once training finishes\n"
            "\n"
            "The notebook drives `splat/scripts/submit_nerfstudio_job.sh` directly rather "
            "than\n"
            "duplicating the training logic, so any change to the production script is "
            "automatically\n"
            "reflected here.\n"
            "\n"
            "Prerequisites:\n"
            "- A `.env.notebook` file with S3 credentials (same format as the S3 workflow "
            "notebook)\n"
            "- `kubectl` available in the notebook environment and configured for the "
            "target cluster\n"
            "- The IHV repository cloned somewhere the notebook can find it (detected "
            "automatically below)\n"
            "- Sufficient cluster quota in `ihv-cenic` for the job resources (1 GPU, ~8 "
            "CPU, ~48 Gi RAM, ~300 Gi ephemeral)"
        ),
        markdown_cell(
            "## Environment setup\n"
            "\n"
            "Install the small set of Python packages used in this notebook.\n"
            "- `boto3`: S3 client for browsing and verifying input objects.\n"
            "- `python-dotenv`: loads `.env.notebook` credentials into the process "
            "environment.\n"
            "\n"
            "This notebook uses `%pip` for Python packages only. Do not use `%apt` "
            "inside the notebook; the submit helper will bootstrap `kubectl` into "
            "`~/.cache/ihv/bin` if the live image is missing it. If that fallback "
            "fails, install it in the notebook image or use an environment that "
            "already includes it.\n"
            "If we need git in a cell, use `!git ...` or `subprocess.run([...])`; "
            "there is no `%git` magic.\n"
            "\n"
            "If `kubectl` is not on `PATH` in this environment, install it or add it "
            "before running\n"
            "the submission cell."
        ),
        code_cell(
            "# Install the packages used throughout this notebook.\n"
            "# Run once per environment; restart the kernel if imports fail after install.\n"
            "%pip install boto3 python-dotenv"
        ),
        markdown_cell(
            "## Locate the IHV repository\n"
            "\n"
            "The submission script lives at `splat/scripts/submit_nerfstudio_job.sh` "
            "inside the IHV repo. The next cell checks `NOTEBOOK_REPO_ROOT` first, "
            "then a few common notebook mount points, until it finds that file.\n"
            "\n"
            "If auto-detection fails, set `NOTEBOOK_REPO_ROOT` before running any other "
            "cells:\n"
            "\n"
            "```python\n"
            "import os\n"
            'os.environ["NOTEBOOK_REPO_ROOT"] = "/path/to/ihv"\n'
            "```"
        ),
        code_cell(
            "from pathlib import Path\n"
            "import os\n"
            "\n"
            "_notebook_dir = Path.cwd()\n"
            "\n"
            "\n"
            "def _find_repo_root(start: Path) -> Path:\n"
            '    """Resolve the IHV repo root from config or common notebook '
            'mounts."""\n'
            '    configured_root = os.environ.get("NOTEBOOK_REPO_ROOT", "").strip()\n'
            "    candidate_roots = []\n"
            "    if configured_root:\n"
            "        candidate_roots.append(Path(configured_root).expanduser())\n"
            "    candidate_roots.extend(\n"
            "        [\n"
            "            start,\n"
            "            start.parent,\n"
            "            start.parent.parent,\n"
            '            Path("/workspace"),\n'
            '            Path("/workspaces"),\n'
            '            Path("/home/jovyan"),\n'
            "            Path.home(),\n"
            "        ]\n"
            "    )\n"
            "\n"
            '    script_rel = Path("splat") / "scripts" / "submit_nerfstudio_job.sh"\n'
            "    for candidate in candidate_roots:\n"
            "        script = candidate / script_rel\n"
            "        if script.exists():\n"
            "            return candidate.resolve()\n"
            "\n"
            "    for candidate in candidate_roots:\n"
            "        if not candidate.is_dir():\n"
            "            continue\n"
            "        for script in candidate.rglob(str(script_rel)):\n"
            "            return script.resolve().parents[2]\n"
            "    raise RuntimeError(\n"
            '        f"Could not find IHV repo root from {start}. "\n'
            '        "Set NOTEBOOK_REPO_ROOT to the mounted repo root before running '
            'other cells, "\n'
            '        "or edit this cell to hard-code REPO_ROOT."\n'
            "    )\n"
            "\n"
            "\n"
            "REPO_ROOT = _find_repo_root(_notebook_dir)\n"
            'SUBMIT_SCRIPT = REPO_ROOT / "splat" / "scripts" / '
            '"submit_nerfstudio_job.sh"\n'
            'print("Repo root:", REPO_ROOT)\n'
            'print("Submit script:", SUBMIT_SCRIPT)'
        ),
        code_cell(
            "# Ensure ~/.cache/ihv/bin (where ensure_kubectl_binary installs kubectl) "
            "is on PATH\n"
            "# for both the notebook process and for JupyterHub terminal sessions.\n"
            "from pathlib import Path\n"
            "\n"
            '_cache_bin = Path.home() / ".cache" / "ihv" / "bin"\n'
            "_cache_bin.mkdir(parents=True, exist_ok=True)\n"
            "\n"
            "# Add to the current process PATH so later cells can call kubectl directly.\n"
            'if str(_cache_bin) not in os.environ.get("PATH", ""):\n'
            "    os.environ[\"PATH\"] = f\"{_cache_bin}:{os.environ.get('PATH', '')}\"\n"
            "\n"
            "# Persist into ~/.profile (POSIX sh) and ~/.bashrc (bash) so terminal sessions\n"
            "# opened after this cell runs will have kubectl on PATH.\n"
            "# JupyterHub terminals often use /bin/sh (dash), which reads ~/.profile, "
            "not ~/.bashrc.\n"
            '_marker = "# ihv kubectl path"\n'
            "_path_line = f'export PATH=\"{_cache_bin}:$PATH\"'\n"
            'for _rc_file in [Path.home() / ".profile", Path.home() / ".bashrc"]:\n'
            '    _rc_text = _rc_file.read_text() if _rc_file.exists() else ""\n'
            "    if _marker not in _rc_text:\n"
            '        with _rc_file.open("a") as _f:\n'
            '            _f.write(f"\\n{_marker}\\n{_path_line}\\n")\n'
            '        print(f"Added {_cache_bin} to {_rc_file.name}")\n'
            "    else:\n"
            '        print(f"{_rc_file.name} already has the ihv kubectl path entry.")\n'
            "\n"
            'print(f"\\nCurrent PATH includes: {_cache_bin}")\n'
            'print("In an existing terminal tab run:  . ~/.profile")\n'
            "print('Or for immediate use:             export "
            'PATH="$HOME/.cache/ihv/bin:$PATH"\')'
        ),
    ]


__all__ = ["build_environment_cells"]
