"""Run the map frontend's Vitest suite, so ``make test`` and CI run it.

``npm test`` in ``map/frontend`` runs each ``test/**/*.test.ts`` and ``*.test.tsx`` file.
Vitest resolves imports with ``vite.config.ts``, so a test can load any frontend module. This
gate fails when a test fails or skips, when no test runs, or when a test file does not run.
A failure message names each failed test and suite error of the JSON report, because CI keeps
no copy of the report.
"""

import json
from pathlib import Path
import subprocess

FRONTEND = Path(__file__).resolve().parents[3] / "map/frontend"
# The JSON report lives in a temporary folder that CI does not keep, so a failure message
# carries the parts of it that we need to trace the failure.
MESSAGE_LIMIT = 2000


def _failure_summary(report: Path) -> str:
    """Return the totals, failed tests, and suite errors of a Vitest JSON report."""
    if not report.exists():
        return "no JSON report"
    summary = json.loads(report.read_text())
    lines = [
        f"success={summary.get('success')} failed tests={summary.get('numFailedTests')} "
        f"failed suites={summary.get('numFailedTestSuites')}"
    ]
    for suite in summary.get("testResults", []):
        if suite.get("message"):
            lines.append(f"{suite['name']}: {suite['message'][:MESSAGE_LIMIT]}")
        for item in suite.get("assertionResults", []):
            if item["status"] != "passed":
                messages = "\n".join(item.get("failureMessages", []))[:MESSAGE_LIMIT]
                lines.append(f"{item['fullName']}: {item['status']}: {messages}")
    return "\n".join(lines)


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
    assert result.returncode == 0, "\n".join(
        [result.stdout, result.stderr, _failure_summary(report)]
    )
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


def test_failure_summary_names_failed_tests_and_suite_errors(tmp_path: Path) -> None:
    """A failed run names each failed test, each suite error, and the report totals."""
    report = tmp_path / "vitest.json"
    report.write_text(
        json.dumps(
            {
                "success": False,
                "numFailedTests": 1,
                "numFailedTestSuites": 1,
                "testResults": [
                    {
                        "name": "/frontend/test/a.test.ts",
                        "status": "failed",
                        "message": "",
                        "assertionResults": [
                            {
                                "fullName": "a keeps rows",
                                "status": "passed",
                                "failureMessages": [],
                            },
                            {
                                "fullName": "a sorts rows",
                                "status": "failed",
                                "failureMessages": ["expected 2 to be 3"],
                            },
                        ],
                    },
                    {
                        "name": "/frontend/test/b.test.ts",
                        "status": "failed",
                        "message": "Failed to load module b",
                        "assertionResults": [],
                    },
                ],
            }
        )
    )
    summary = _failure_summary(report)
    assert "success=False failed tests=1 failed suites=1" in summary
    assert "a sorts rows: failed: expected 2 to be 3" in summary
    assert "/frontend/test/b.test.ts: Failed to load module b" in summary
    assert "a keeps rows" not in summary
    assert _failure_summary(tmp_path / "missing.json") == "no JSON report"
