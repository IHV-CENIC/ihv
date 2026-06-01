#!/usr/bin/env python3
"""Generate notebooks/nerfstudio_standalone_workflow.ipynb."""

from __future__ import annotations

import json

from nerfstudio_notebook_spec import OUTPUT_NOTEBOOK_PATH, build_notebook


def main() -> int:
    """Regenerate the tracked Nerfstudio workflow notebook."""
    OUTPUT_NOTEBOOK_PATH.write_text(
        json.dumps(build_notebook(), indent=1, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"Written: {OUTPUT_NOTEBOOK_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
