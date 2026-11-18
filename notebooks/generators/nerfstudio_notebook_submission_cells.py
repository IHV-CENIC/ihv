"""Build job-submission cells for the tracked Nerfstudio notebook.

The notebook specification composes this owner before Kubernetes monitoring. These cells run
the checked-in submit script and retain its submitted Job name for downstream sections.
"""

from __future__ import annotations

from notebooks.generators.nerfstudio_notebook_cells import (
    NotebookCell,
    code_cell,
    markdown_cell,
)


def build_submission_cells() -> list[NotebookCell]:
    """Build cells that submit one Nerfstudio Job and capture its name.

    Returns:
        Ordered markdown and code cells for submission plus Job-name extraction.
    """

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
    ]


__all__ = ["build_submission_cells"]
