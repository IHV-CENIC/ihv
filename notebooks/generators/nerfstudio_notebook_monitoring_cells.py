"""Build Kubernetes Job-monitoring cells for the tracked Nerfstudio notebook.

The notebook specification places this owner after submission so its cells can poll the
captured Job name and report terminal success or failure without owning Job creation.
"""

from __future__ import annotations

from notebooks.generators.nerfstudio_notebook_cells import (
    NotebookCell,
    code_cell,
    markdown_cell,
)


def build_monitoring_cells() -> list[NotebookCell]:
    """Build cells that poll the submitted Nerfstudio Kubernetes Job.

    Returns:
        Ordered markdown and code cells for bounded Job-status polling.
    """

    return [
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
            '    raise ValueError("JOB_NAME is empty - run the job name cell '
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
            '        print("Job failed - check logs:")\n'
            '        print(f"  kubectl -n {K8S_NAMESPACE} logs job/{JOB_NAME} '
            '--all-containers --tail=100")\n'
            "        break\n"
            "    time.sleep(_poll_interval)\n"
            "else:\n"
            '    print("Max poll time reached - check job status manually.")'
        ),
    ]


__all__ = ["build_monitoring_cells"]
