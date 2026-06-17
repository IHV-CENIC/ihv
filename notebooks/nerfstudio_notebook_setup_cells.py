"""Setup and input-validation cells for the tracked Nerfstudio notebook."""

from __future__ import annotations

from nerfstudio_notebook_cells import NotebookCell, code_cell, markdown_cell


def build_setup_cells() -> list[NotebookCell]:
    """Build the setup, configuration, and input-browsing notebook cells."""
    return [
        markdown_cell(
            "# IHV Nerfstudio Standalone Workflow in JupyterHub\n"
            "\n"
            "This notebook is the interactive companion to the production standalone "
            "Nerfstudio\n"
            "Kubernetes Job.\n"
            "\n"
            "Use it when you want to:\n"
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
            "If you need git in a cell, use `!git ...` or `subprocess.run([...])`; "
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
            "import os\n"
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
        markdown_cell(
            "## Configure run parameters\n"
            "\n"
            "Edit the variables in the next cell before submitting. At minimum set "
            "`S3_PREFIX_IN`.\n"
            "\n"
            "Required:\n"
            "- `S3_PREFIX_IN`: S3 key prefix for the input images or video. Enter it "
            "as an object-key\n"
            "  prefix, not a filesystem path; the notebook strips accidental leading "
            "slashes and ensures a\n"
            "  trailing `/` for image directories.\n"
            "- `S3_PREFIX_OUT`: S3 destination prefix. `${RUN_ID}` is expanded by the "
            "script to a\n"
            "  timestamped run ID.\n"
            "\n"
            'Optional overrides — any variable left as `""` falls back to the script '
            "default:\n"
            '- `NS_INPUT_KIND`: `"images"` (default) or `"video"`\n'
            "- `NS_METHOD`: Nerfstudio method name (default: `nerfacto`)\n"
            "- `NS_PROCESS_ARGS`: extra args for `ns-process-data` (default: "
            "`--num-downscales 2`)\n"
            "- `NS_TRAIN_ARGS`: extra args for `ns-train`\n"
            "- Resource variables: GPU/CPU/memory/storage override the per-job defaults "
            "in the script\n"
            "\n"
            'Set `WAIT_MODE = "required"` to block the submission cell until the job '
            "finishes, or leave\n"
            'it as `"skip"` to submit immediately and monitor progress in the cells below.'
        ),
        code_cell(
            "# ── Edit these values before submitting "
            "─────────────────────────────────────────\n"
            "#\n"
            "# Required\n"
            'RUN_ID = "note_test"  # default if unset: timestamp (YYYYMMDD-HHMMSS)\n'
            'K8S_NAMESPACE = "ihv-cenic"\n'
            'S3_BUCKET     = "ihv-cenic"                         # overridden by '
            ".env.notebook S3_BUCKET if present\n"
            'S3_PREFIX_IN  = "IHV_UPLOAD/_sorted_data/BLOCKS/H4/2026-1-7/mini/images/"\n'
            'S3_PREFIX_OUT = "IHV_UPLOAD/nerfstudio/${RUN_ID}/"  # ${RUN_ID} '
            "expanded by the script\n"
            "\n"
            "def _normalize_s3_prefix(prefix: str) -> str:\n"
            "    prefix = prefix.strip()\n"
            '    while prefix.startswith("/"):\n'
            "        prefix = prefix[1:]\n"
            '    while prefix.endswith("/") and prefix:\n'
            "        prefix = prefix[:-1]\n"
            '    return f"{prefix}/" if prefix else ""\n'
            "\n"
            "\n"
            "_original_s3_prefix_in = S3_PREFIX_IN\n"
            "_original_s3_prefix_out = S3_PREFIX_OUT\n"
            "S3_PREFIX_IN = _normalize_s3_prefix(S3_PREFIX_IN)\n"
            "S3_PREFIX_OUT = _normalize_s3_prefix(S3_PREFIX_OUT)\n"
            'S3_PREFIX_OUT_RENDERED = S3_PREFIX_OUT.replace("${RUN_ID}", RUN_ID)\n'
            "if (S3_PREFIX_IN, S3_PREFIX_OUT) != (_original_s3_prefix_in, "
            "_original_s3_prefix_out):\n"
            '    print("Normalized S3 prefixes by stripping accidental leading/'
            'trailing slashes.")\n'
            "\n"
            '# Input kind: "images" (default) or "video"\n'
            'NS_INPUT_KIND = "images"\n'
            "\n"
            '# Optional overrides — leave as "" to use the script default\n'
            'NS_METHOD        = ""   # default: nerfacto\n'
            'NS_PROCESS_ARGS  = ""   # default: --num-downscales 2\n'
            'NS_TRAIN_ARGS    = ""   # default: empty (uses script default)\n'
            "# Common examples:\n"
            "#   --max-num-iterations 30000\n"
            "#   --vis tensorboard --pipeline.model.stop-split-at 5000 "
            "--pipeline.model.max-gs-num 500000\n"
            'S3_SYNC_INCLUDE  = ""   # default: *.JPG,*.jpg,*.JPEG,*.jpeg\n'
            "\n"
            '# Resource overrides — leave as "" to use script defaults\n'
            'NERFSTUDIO_GPU_COUNT         = ""   # default: 1\n'
            'NERFSTUDIO_CPU_REQUEST       = ""   # default: 8\n'
            'NERFSTUDIO_CPU_LIMIT         = ""   # default: 9.6\n'
            'NERFSTUDIO_MEMORY_REQUEST    = ""   # default: 48Gi\n'
            'NERFSTUDIO_MEMORY_LIMIT      = ""   # default: 58982Mi\n'
            'NERFSTUDIO_EPHEMERAL_STORAGE = ""   # default: 300Gi\n'
            'NERFSTUDIO_SHM_SIZE          = ""   # default: 12Gi\n'
            "\n"
            '# WAIT_MODE: "skip" = submit and return immediately; "required" = '
            "block until done\n"
            'WAIT_MODE = "skip"\n'
            "\n"
            'print(f"Input:     s3://{S3_BUCKET}/{S3_PREFIX_IN}")\n'
            'print(f"Output:    s3://{S3_BUCKET}/{S3_PREFIX_OUT_RENDERED}")\n'
            'print(f"Namespace: {K8S_NAMESPACE}, input kind: {NS_INPUT_KIND}, wait: '
            '{WAIT_MODE}")'
        ),
        markdown_cell(
            "## Load S3 credentials\n"
            "\n"
            "Create `.env.notebook` in your working directory (or `notebooks/` inside "
            "the repo) with:\n"
            "\n"
            "```\n"
            "S3_BUCKET=ihv-cenic\n"
            "S3_ENDPOINT_URL=http://rook-ceph-rgw-nautiluss3.rook\n"
            "AWS_ACCESS_KEY_ID=<your-access-key>\n"
            "AWS_SECRET_ACCESS_KEY=<your-secret-key>\n"
            "```\n"
            "\n"
            "- Use `S3_ENDPOINT_URL=https://s3-west.nrp-nautilus.io` when running locally "
            "outside the cluster.\n"
            "- Do not commit `.env.notebook`; keep it local-only (`chmod 600`)."
        ),
        code_cell(
            "import os\n"
            "from dotenv import load_dotenv\n"
            "\n"
            "candidate_envs = [\n"
            '    Path.cwd() / ".env.notebook",\n'
            '    Path.cwd().parent / ".env.notebook",\n'
            '    REPO_ROOT / "notebooks" / ".env.notebook",\n'
            '    Path(".env.notebook"),\n'
            "]\n"
            "env_path = next((p for p in candidate_envs if p.exists()), None)\n"
            "if env_path is None:\n"
            "    raise FileNotFoundError(\n"
            '        "Could not find .env.notebook. Create it with "\n'
            '        "S3_BUCKET, S3_ENDPOINT_URL, AWS_ACCESS_KEY_ID, "\n'
            '        "and AWS_SECRET_ACCESS_KEY, then rerun this cell."\n'
            "    )\n"
            "load_dotenv(env_path, override=True)\n"
            'print(f"Loaded env from: {env_path}")\n'
            "\n"
            "# .env.notebook S3_BUCKET overrides the variable set in the parameters cell.\n"
            'if os.getenv("S3_BUCKET"):\n'
            '    S3_BUCKET = os.environ["S3_BUCKET"]\n'
            "\n"
            'required_vars = ["S3_ENDPOINT_URL", "AWS_ACCESS_KEY_ID", '
            '"AWS_SECRET_ACCESS_KEY"]\n'
            "missing = [k for k in required_vars if not os.getenv(k)]\n"
            "if missing:\n"
            '    raise ValueError(f"Missing required env vars in .env.notebook: '
            '{missing}")\n'
            "\n"
            'endpoint = os.environ["S3_ENDPOINT_URL"]\n'
            'print("Bucket:", S3_BUCKET)\n'
            'print("Endpoint:", endpoint)\n'
            'print("Tip: confirm the endpoint matches your context (in-cluster vs local).")'
        ),
        markdown_cell(
            "## Browse the S3 input prefix\n"
            "\n"
            "The next cell connects to S3 and verifies that the configured "
            "`S3_PREFIX_IN` contains\n"
            "the expected file type.\n"
            "\n"
            "It counts JPEG and MP4 objects and prints sample key names. If the counts "
            "look wrong,\n"
            "correct `S3_PREFIX_IN` or `NS_INPUT_KIND` in the parameters cell and rerun."
        ),
        code_cell(
            "import boto3\n"
            "from botocore.exceptions import ClientError\n"
            "\n"
            "s3 = boto3.client(\n"
            '    "s3",\n'
            "    endpoint_url=endpoint,\n"
            '    aws_access_key_id=os.environ["AWS_ACCESS_KEY_ID"],\n'
            '    aws_secret_access_key=os.environ["AWS_SECRET_ACCESS_KEY"],\n'
            ")\n"
            "\n"
            "try:\n"
            "    s3.head_bucket(Bucket=S3_BUCKET)\n"
            '    print(f"Connected: bucket {S3_BUCKET} is accessible")\n'
            "except ClientError as e:\n"
            "    raise RuntimeError(\n"
            '        f"Bucket access failed for {S3_BUCKET} via {endpoint}: {e}. "\n'
            '        "If running locally use https://s3-west.nrp-nautilus.io; "\n'
            '        "if running in-cluster use http://rook-ceph-rgw-nautiluss3.rook."\n'
            "    ) from e\n"
            "\n"
            'paginator = s3.get_paginator("list_objects_v2")\n'
            'input_prefix = S3_PREFIX_IN if S3_PREFIX_IN.endswith("/") else '
            'S3_PREFIX_IN + "/"\n'
            "input_keys: list[str] = []\n"
            "for page in paginator.paginate(Bucket=S3_BUCKET, Prefix=input_prefix):\n"
            '    input_keys.extend(obj["Key"] for obj in page.get("Contents", []))\n'
            "\n"
            'jpeg_keys = [k for k in input_keys if k.lower().endswith((".jpg", '
            '".jpeg"))]\n'
            'mp4_keys  = [k for k in input_keys if k.lower().endswith(".mp4")]\n'
            'print(f"Objects under {S3_PREFIX_IN}: {len(input_keys)} total")\n'
            'print(f"  JPEG: {len(jpeg_keys)},  MP4: {len(mp4_keys)}")\n'
            "\n"
            'if NS_INPUT_KIND == "images" and not jpeg_keys:\n'
            '    print("WARNING: no JPEG files found — verify S3_PREFIX_IN and '
            'NS_INPUT_KIND")\n'
            'elif NS_INPUT_KIND == "video" and not mp4_keys:\n'
            '    print("WARNING: no MP4 files found — verify S3_PREFIX_IN and '
            'NS_INPUT_KIND")\n'
            "else:\n"
            '    print("Input looks correct — proceed to job submission.")\n'
            "\n"
            'print("Sample keys:")\n'
            "for key in input_keys[:10]:\n"
            '    print(" -", key)'
        ),
    ]


__all__ = ["build_setup_cells"]
