"""Submission, monitoring, and output-inspection cells for the Nerfstudio notebook."""

from __future__ import annotations

from nerfstudio_notebook_cells import NotebookCell, code_cell, markdown_cell


def build_run_cells() -> list[NotebookCell]:
    """Build the job-submission, monitoring, and output-inspection notebook cells."""
    return [
        markdown_cell(
            "## Submit the Nerfstudio standalone job\n"
            "\n"
            "The next cell calls `splat/scripts/submit_nerfstudio_job.sh` via `subprocess` "
            "with\n"
            "the configured parameters.\n"
            "\n"
            "The script:\n"
            "1. Syncs the `s3-credentials` secret into the target namespace if needed.\n"
            "2. Creates a per-run ConfigMap with the training scripts baked in.\n"
            "3. Renders the job template and applies it to the cluster.\n"
            "4. Prints the job name and a `kubectl logs` command to stderr.\n"
            "\n"
            '`WAIT_MODE="skip"` returns immediately; use the monitoring cells below.\n'
            '`WAIT_MODE="required"` blocks until the job completes or fails.\n'
            "\n"
            "Re-running this cell submits a new job with a fresh run ID; the previous job "
            "is not\n"
            "deleted automatically."
        ),
        code_cell(
            "import subprocess\n"
            "\n"
            "\n"
            "def _format_submit_failure(result):\n"
            '    stderr = (result.stderr or "").strip()\n'
            '    stdout = (result.stdout or "").strip()\n'
            "    if (\n"
            "        'cannot get resource \"configmaps\"' in stderr\n"
            '        or "Nerfstudio notebook permissions are missing" in stderr\n'
            "    ):\n"
            "        return (\n"
            '            "Nerfstudio notebook permissions are missing. Stop the '
            'current JupyterHub server, "\n'
            '            "respawn the Nerfstudio profile, and rerun this cell."\n'
            "        )\n"
            "    if stderr:\n"
            '        return f"submit_nerfstudio_job.sh failed with code '
            '{result.returncode}:\\n{stderr}"\n'
            "    if stdout:\n"
            '        return f"submit_nerfstudio_job.sh failed with code '
            '{result.returncode}:\\n{stdout}"\n'
            "    return (\n"
            '        f"submit_nerfstudio_job.sh failed with code '
            '{result.returncode} and produced no output"\n'
            "    )\n"
            "\n"
            "\n"
            "# Build the environment dict for the submit script.\n"
            "# Non-empty overrides are passed through; empty strings let script "
            "defaults apply.\n"
            "script_env = {\n"
            "    **os.environ,\n"
            '    "K8S_NAMESPACE": K8S_NAMESPACE,\n'
            '    "S3_BUCKET": S3_BUCKET,\n'
            '    "S3_PREFIX_IN": S3_PREFIX_IN,\n'
            '    "S3_PREFIX_OUT": S3_PREFIX_OUT,\n'
            '    "RUN_ID": RUN_ID,\n'
            '    "NS_INPUT_KIND": NS_INPUT_KIND,\n'
            '    "WAIT_MODE": WAIT_MODE,\n'
            "}\n"
            "for _var, _val in [\n"
            '    ("NS_METHOD", NS_METHOD),\n'
            '    ("NS_PROCESS_ARGS", NS_PROCESS_ARGS),\n'
            '    ("NS_TRAIN_ARGS", NS_TRAIN_ARGS),\n'
            '    ("S3_SYNC_INCLUDE", S3_SYNC_INCLUDE),\n'
            '    ("NERFSTUDIO_GPU_COUNT", NERFSTUDIO_GPU_COUNT),\n'
            '    ("NERFSTUDIO_CPU_REQUEST", NERFSTUDIO_CPU_REQUEST),\n'
            '    ("NERFSTUDIO_CPU_LIMIT", NERFSTUDIO_CPU_LIMIT),\n'
            '    ("NERFSTUDIO_MEMORY_REQUEST", NERFSTUDIO_MEMORY_REQUEST),\n'
            '    ("NERFSTUDIO_MEMORY_LIMIT", NERFSTUDIO_MEMORY_LIMIT),\n'
            '    ("NERFSTUDIO_EPHEMERAL_STORAGE", NERFSTUDIO_EPHEMERAL_STORAGE),\n'
            '    ("NERFSTUDIO_SHM_SIZE", NERFSTUDIO_SHM_SIZE),\n'
            "]:\n"
            "    if _val:\n"
            "        script_env[_var] = _val\n"
            "\n"
            "submit_result = subprocess.run(\n"
            '    ["bash", str(SUBMIT_SCRIPT)],\n'
            "    env=script_env,\n"
            "    check=False,\n"
            "    capture_output=True,\n"
            "    text=True,\n"
            ")\n"
            "if submit_result.returncode != 0:\n"
            "    raise RuntimeError(_format_submit_failure(submit_result))\n"
            "if submit_result.stdout:\n"
            '    print(submit_result.stdout, end="")\n'
            "if submit_result.stderr:\n"
            '    print(submit_result.stderr, end="")'
        ),
        markdown_cell(
            "## Parse the submitted job name\n"
            "\n"
            "The submit script prints `Submitted: <job_name>` to stderr. The next cell "
            "extracts\n"
            "it for use in the monitoring and log-inspection cells below.\n"
            "\n"
            "If parsing fails, set `JOB_NAME` manually:\n"
            "\n"
            "```python\n"
            'JOB_NAME = "nerfstudio-standalone-<token>"\n'
            "```"
        ),
        code_cell(
            "import re\n"
            "\n"
            '_combined = (submit_result.stdout or "") + (submit_result.stderr or "")\n'
            '_match = re.search(r"Submitted:\\s+(\\S+)", _combined)\n'
            "if _match:\n"
            "    JOB_NAME = _match.group(1)\n"
            '    print(f"Job name: {JOB_NAME}")\n'
            '    print("Stream logs with:")\n'
            '    print(f"  kubectl -n {K8S_NAMESPACE} logs -f job/{JOB_NAME} '
            '--all-containers")\n'
            "else:\n"
            '    JOB_NAME = ""\n'
            '    print("Could not parse job name from submit output.")\n'
            '    print("Set JOB_NAME manually before running the monitoring cell.")\n'
            '    print("Raw submit output:")\n'
            "    print(_combined[:600])"
        ),
        markdown_cell(
            "## Monitor job status\n"
            "\n"
            "The next cell polls the Kubernetes job every 15 seconds until it reaches a "
            "terminal\n"
            "state (`Complete` or `Failed`).\n"
            "\n"
            "For live log tailing from a terminal:\n"
            "\n"
            "```bash\n"
            "kubectl -n ihv-cenic logs -f job/<job_name> --all-containers\n"
            "```\n"
            "\n"
            "For a quick status check:\n"
            "\n"
            "```bash\n"
            "kubectl -n ihv-cenic get job/<job_name>\n"
            "kubectl -n ihv-cenic describe job/<job_name>\n"
            "```"
        ),
        code_cell(
            "import time\n"
            "\n"
            "if not JOB_NAME:\n"
            '    raise ValueError("JOB_NAME is empty — run the job name cell '
            'above first.")\n'
            "\n"
            "\n"
            "def _get_job_status(namespace: str, job_name: str) -> dict:\n"
            '    """Return active/succeeded/failed counts from kubectl."""\n'
            "    r = subprocess.run(\n"
            "        [\n"
            '            "kubectl",\n'
            '            "-n",\n'
            "            namespace,\n"
            '            "get",\n'
            '            f"job/{job_name}",\n'
            '            "-o",\n'
            '            "jsonpath={.status.active},{.status.succeeded},{.status.'
            'failed}",\n'
            "        ],\n"
            "        check=False,\n"
            "        capture_output=True,\n"
            "        text=True,\n"
            "    )\n"
            "    if r.returncode != 0:\n"
            '        return {"error": r.stderr.strip()}\n'
            '    parts = (r.stdout.strip() + ",,").split(",")\n'
            "    return {\n"
            '        "active": int(parts[0]) if parts[0] else 0,\n'
            '        "succeeded": int(parts[1]) if parts[1] else 0,\n'
            '        "failed": int(parts[2]) if parts[2] else 0,\n'
            "    }\n"
            "\n"
            "\n"
            "_poll_interval = 15  # seconds between status checks\n"
            "_max_polls = 480  # ~2 hours\n"
            'print(f"Polling {JOB_NAME} every {_poll_interval}s (interrupt to '
            'stop) ...")\n'
            "for _i in range(_max_polls):\n"
            "    _status = _get_job_status(K8S_NAMESPACE, JOB_NAME)\n"
            '    if "error" in _status:\n'
            '        print(f"  [{_i * _poll_interval}s] kubectl error: '
            "{_status['error']}\")\n"
            "        break\n"
            "    _elapsed = _i * _poll_interval\n"
            "    print(\n"
            "        f\"  [{_elapsed}s] active={_status['active']} \"\n"
            "        f\"succeeded={_status['succeeded']} "
            "failed={_status['failed']}\"\n"
            "    )\n"
            '    if _status["succeeded"] > 0:\n'
            '        print("Job completed successfully.")\n'
            "        break\n"
            '    if _status["failed"] > 0:\n'
            '        print("Job failed — check logs:")\n'
            '        print(f"  kubectl -n {K8S_NAMESPACE} logs job/{JOB_NAME} '
            '--all-containers --tail=100")\n'
            "        break\n"
            "    time.sleep(_poll_interval)\n"
            "else:\n"
            '    print("Max poll time reached — check job status manually.")'
        ),
        markdown_cell(
            "## Inspect the output in S3\n"
            "\n"
            "Once the job finishes, the cells below list the output objects and optionally "
            "download\n"
            "samples for local inspection.\n"
            "\n"
            "The job syncs three directories to the output prefix:\n"
            "- `<prefix>/` — trained model checkpoint files and `config.yml`\n"
            "- `<prefix>/dataset/` — the processed COLMAP / nerfstudio dataset\n"
            "- `<prefix>/logs/` — timing JSON and per-step log files"
        ),
        code_cell(
            "# List output runs under the parent prefix.\n"
            "# ${RUN_ID} in S3_PREFIX_OUT is expanded by the script; strip it to "
            "find the parent.\n"
            "_parent_prefix = (\n"
            '    S3_PREFIX_OUT.split("${RUN_ID}")[0] if "${RUN_ID}" in '
            "S3_PREFIX_OUT else S3_PREFIX_OUT\n"
            ")\n"
            "\n"
            'print(f"Listing output parent: s3://{S3_BUCKET}/{_parent_prefix}")\n'
            "resp = s3.list_objects_v2(Bucket=S3_BUCKET, Prefix=_parent_prefix, "
            'Delimiter="/")\n'
            'output_runs = sorted(p["Prefix"] for p in resp.get("CommonPrefixes", '
            "[]))\n"
            "\n"
            'print(f"Output run directories ({len(output_runs)} found):")\n'
            "for p in output_runs:\n"
            '    print(" -", p)\n'
            "\n"
            "if output_runs:\n"
            "    _latest = output_runs[-1]\n"
            '    print(f"\\nMost recent run: {_latest}")\n'
            "    _run_keys: list[str] = []\n"
            "    for _page in paginator.paginate(Bucket=S3_BUCKET, "
            "Prefix=_latest):\n"
            '        _run_keys.extend(obj["Key"] for obj in _page.get("Contents", '
            "[]))\n"
            '    print(f"Total output objects: {len(_run_keys)}")\n'
            '    print("Sample output keys:")\n'
            "    for _key in sorted(_run_keys)[:20]:\n"
            '        print(" -", _key)'
        ),
        markdown_cell(
            "## Download a sample output\n"
            "\n"
            "Use the cell below to download individual output files for local review.\n"
            "Replace `_download_key` with any key from the listing above.\n"
            "\n"
            "Prefer a mounted CephFS path (`/workspace` or `/data`) as the destination "
            "so the files\n"
            "persist after the notebook pod restarts."
        ),
        code_cell(
            "# Set _download_key to one of the output object keys listed above.\n"
            '_download_key = "<replace-with-an-output-key>"\n'
            "\n"
            "# Choose a local destination directory.\n"
            '_dest_root_candidates = [Path("/workspace"), Path("/data"), '
            'Path("./tmp")]\n'
            "_dest_root = next(\n"
            "    (p for p in _dest_root_candidates if p.exists()),\n"
            '    Path("./tmp"),\n'
            ")\n"
            '_local_dest = _dest_root / "nerfstudio_output" / Path(_download_key).name\n'
            "_local_dest.parent.mkdir(parents=True, exist_ok=True)\n"
            "\n"
            'if _download_key.startswith("<"):\n'
            '    print("Set _download_key to a real S3 key before running this cell.")\n'
            "else:\n"
            "    s3.download_file(S3_BUCKET, _download_key, str(_local_dest))\n"
            '    print(f"Downloaded: {_download_key}")\n'
            '    print(f"Saved to:   {_local_dest.resolve()}")'
        ),
    ]


__all__ = ["build_run_cells"]
