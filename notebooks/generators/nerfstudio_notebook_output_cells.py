"""Build S3 output-inspection cells for the tracked Nerfstudio notebook.

The notebook specification places this owner after monitoring. Its cells list completed run
outputs and download one operator-selected object without participating in Job execution.
"""

from __future__ import annotations

from notebooks.generators.nerfstudio_notebook_cells import (
    NotebookCell,
    code_cell,
    markdown_cell,
)


def build_output_cells() -> list[NotebookCell]:
    """Build cells that list and download Nerfstudio output objects.

    Returns:
        Ordered markdown and code cells for S3 run inspection and sample download.
    """

    return [
        markdown_cell(
            "## Inspect the output in S3\n"
            "\n"
            "Once the job finishes, the cells below list the output objects and optionally "
            "download\n"
            "samples for local inspection.\n"
            "\n"
            "The job syncs three directories to the output prefix:\n"
            "- `<prefix>/` - trained model checkpoint files and `config.yml`\n"
            "- `<prefix>/dataset/` - the processed COLMAP / nerfstudio dataset\n"
            "- `<prefix>/logs/` - timing JSON and per-step log files"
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


__all__ = ["build_output_cells"]
