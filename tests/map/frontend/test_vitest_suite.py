"""Run the map frontend's Vitest suite, so ``make test`` and CI run it.

``npm test`` in ``map/frontend`` runs each ``test/**/*.test.ts`` and ``*.test.tsx`` file.
Vitest resolves imports with ``vite.config.ts``, so a test can load any frontend module. This
gate fails when a test fails or skips, when no test runs, or when a test file does not run.
"""

import json
from pathlib import Path
import subprocess

FRONTEND = Path(__file__).resolve().parents[3] / "map/frontend"


def test_vitest_suite_runs_every_file_and_passes_without_skips(tmp_path: Path) -> None:
    """Every test file under ``map/frontend/test`` runs, and each of its tests passes."""
    report = tmp_path / "vitest.json"
    result = subprocess.run(
        ["npm", "test", "--silent", "--", "--reporter=json", f"--outputFile={report}"],
        cwd=FRONTEND,
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    summary = json.loads(report.read_text())
    files = sorted(
        path.relative_to(FRONTEND).as_posix()
        for pattern in ("*.test.ts", "*.test.tsx")
        for path in (FRONTEND / "test").rglob(pattern)
    )
    ran = sorted(
        Path(item["name"]).relative_to(FRONTEND).as_posix() for item in summary["testResults"]
    )
    assert ran == files
    statuses = [
        (item["fullName"], item["status"])
        for suite in summary["testResults"]
        for item in suite["assertionResults"]
    ]
    assert statuses
    assert [name for name, status in statuses if status != "passed"] == []
