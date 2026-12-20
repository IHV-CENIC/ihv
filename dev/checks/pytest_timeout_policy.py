"""Record timed-out checks separately from semantic test failures, and fail the run.

A check that ends in a timeout gets the ``inconclusive`` status, and the run continues to the
later checks. At the end, the run exits with ``TESTS_FAILED`` when any check timed out, so a
timeout cannot pass a gate.

The summary hides the timeout's own text. A test can attach evidence that it knows is safe to
show, as an ``ihv_timeout_evidence`` user property, and the summary prints its first
``_EVIDENCE_CHARS`` characters under the check.
"""

from __future__ import annotations

import json
import math
import subprocess
from urllib.error import URLError

import pytest


_TRANSPORT_TIMEOUTS = {
    "requests.exceptions.Timeout",
    "httpx.TimeoutException",
    "urllib3.exceptions.TimeoutError",
    "multiprocessing.context.TimeoutError",
}
_EVIDENCE_CHARS = 4000


def _timeout(error: BaseException) -> BaseException | None:
    """Recognize structured timeout exceptions without interpreting failure text."""
    if isinstance(error, URLError) and isinstance(error.reason, BaseException):
        return _timeout(error.reason)
    if isinstance(error, (TimeoutError, subprocess.TimeoutExpired)) or any(
        f"{kind.__module__}.{kind.__name__}" in _TRANSPORT_TIMEOUTS
        for kind in type(error).__mro__
    ):
        return error
    return None


def _record_timeout(node, call, report) -> None:
    """Keep bounded timeout evidence without marking the check as a pass."""
    if not report.failed or call.excinfo is None:
        return
    error = _timeout(call.excinfo.value)
    if error is None:
        return
    seconds = getattr(error, "timeout", None)
    if not isinstance(seconds, (int, float)) or not math.isfinite(seconds):
        seconds = None
    detail = {
        "phase": call.when,
        "kind": f"{type(error).__module__}.{type(error).__name__}",
        "seconds": seconds,
    }
    timeout_property = ("ihv_timeout", json.dumps(detail, sort_keys=True))
    properties = list(getattr(node, "user_properties", ()))
    properties.append(timeout_property)
    if isinstance(node, pytest.Item):
        node.user_properties = properties
    report.user_properties = properties
    reason = f"Inconclusive timeout: {detail['kind']} ({call.when})"
    if seconds is not None:
        reason += f", limit {seconds:g}s"
    report.outcome = "skipped"
    report.longrepr = (str(node.path), 0, reason)


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item, call):
    """Classify setup, call and teardown timeouts before pytest counts failures."""
    report = yield
    _record_timeout(item, call, report)
    return report


@pytest.hookimpl(tryfirst=True)
def pytest_exception_interact(node, call, report) -> None:
    """Keep a collection timeout from aborting unrelated test modules."""
    if call.when == "collect":
        _record_timeout(node, call, report)


def _detail(report) -> dict | None:
    """Read timeout metadata that also survives worker transport and JUnit output."""
    for key, value in getattr(report, "user_properties", ()):
        if key == "ihv_timeout":
            detail = json.loads(value)
            if detail["phase"] == getattr(report, "when", "collect"):
                return detail
    return None


@pytest.hookimpl(tryfirst=True)
def pytest_report_teststatus(report):
    """Give runtime timeouts their own terminal count, distinct from passes."""
    if report.skipped and _detail(report) is not None:
        return "inconclusive", "T", "TIMEOUT"
    return None


def _timeout_reports(reporter) -> list:
    """Return the runtime and collection reports that this policy recorded as timeouts."""
    return [
        report
        for category in ("inconclusive", "skipped")
        for report in reporter.stats.get(category, ())
        if _detail(report) is not None
    ]


@pytest.hookimpl(trylast=True)
def pytest_sessionfinish(session) -> None:
    """Drop body-pass counts of timed-out checks, and fail a run that had a timeout."""
    reporter = session.config.pluginmanager.get_plugin("terminalreporter")
    if reporter is None:
        return
    timeouts = _timeout_reports(reporter)
    timed_out = {report.nodeid for report in timeouts}
    for category in ("passed", "xpassed"):
        if category in reporter.stats:
            reporter.stats[category] = [
                report for report in reporter.stats[category] if report.nodeid not in timed_out
            ]
    if timeouts and session.exitstatus == pytest.ExitCode.OK:
        session.exitstatus = pytest.ExitCode.TESTS_FAILED


def pytest_terminal_summary(terminalreporter) -> None:
    """List every inconclusive check without exposing command bodies or credentials."""
    reports = _timeout_reports(terminalreporter)
    if reports:
        terminalreporter.section("Inconclusive timeouts", sep="=")
        for report in reports:
            detail = _detail(report)
            assert detail is not None
            limit = f", limit {detail['seconds']:g}s" if detail["seconds"] is not None else ""
            terminalreporter.write_line(
                f"{report.nodeid} [{detail['phase']}]: {detail['kind']}{limit}"
            )
            for key, value in report.user_properties:
                if key == "ihv_timeout_evidence":
                    for line in str(value)[:_EVIDENCE_CHARS].splitlines():
                        terminalreporter.write_line(f"    {line}")
                    if len(str(value)) > _EVIDENCE_CHARS:
                        terminalreporter.write_line(
                            f"    [evidence cut at {_EVIDENCE_CHARS} characters]"
                        )
        terminalreporter.write_line(f"{len(reports)} timed-out checks fail this run.")
