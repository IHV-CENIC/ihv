"""Exercise timeout outcomes through real pytest runs and JUnit output."""

from pathlib import Path
import xml.etree.ElementTree as ET

import pytest

pytest_plugins = ["pytester"]
ROOT = Path(__file__).resolve().parents[3]


def configure(pytester, monkeypatch):
    """Load the maintained policy in an otherwise isolated pytest project."""
    pytester.makeini("[pytest]\n")
    monkeypatch.setenv("PYTHONPATH", str(ROOT))


@pytest.mark.parametrize("workers", [0, 2])
def test_timeouts_continue_without_becoming_passes(pytester, monkeypatch, workers):
    """Both transports keep timeout evidence, run later checks, and fail the run."""
    configure(pytester, monkeypatch)
    pytester.makepyfile(
        test_checks="""
import subprocess, sys
from pathlib import Path
from urllib.error import URLError
import pytest
from requests.exceptions import ReadTimeout

def test_before():
    assert 2 + 2 == 4

def test_process_timeout():
    subprocess.run([sys.executable, '-c', 'import time; time.sleep(30)'], timeout=.05)

def test_io_timeout():
    raise TimeoutError('private timeout detail must not enter the summary')

def test_wrapped_timeout():
    raise URLError(TimeoutError('private wrapped detail'))

def test_transport_timeout():
    raise ReadTimeout('private transport detail')

def test_expected_timeout():
    with pytest.raises(TimeoutError):
        raise TimeoutError('expected behavior')

def test_after():
    Path('continued').write_text('yes')
"""
    )
    result = pytester.runpytest_subprocess(
        "-p",
        "dev.checks.pytest_timeout_policy",
        "-q",
        "-n",
        str(workers),
        "--junitxml=results.xml",
        timeout=120,
    )
    assert result.ret == pytest.ExitCode.TESTS_FAILED, result.stdout.str()
    assert "4 inconclusive" in result.stdout.str()
    assert "4 timed-out checks fail this run." in result.stdout.str()
    assert "3 passed" in result.stdout.str()
    assert (pytester.path / "continued").read_text() == "yes"
    cases = ET.parse(pytester.path / "results.xml").findall(".//testcase")
    skipped = [case for case in cases if case.find("skipped") is not None]
    assert len(cases) == 7 and len(skipped) == 4
    assert all(case.find("failure") is None for case in cases)
    assert all(case.find("error") is None for case in cases)
    assert all(case.findall("properties/property[@name='ihv_timeout']") for case in skipped)
    assert "private timeout detail" not in result.stdout.str()


@pytest.mark.parametrize("workers", [0, 2])
def test_a_timeout_shows_the_evidence_its_test_attached(pytester, monkeypatch, workers):
    """The summary prints bounded evidence that a timed-out test attached for itself."""
    configure(pytester, monkeypatch)
    pytester.makepyfile(
        test_checks="""
import subprocess, sys

def test_stalled(request):
    evidence = "wrapper state S\\nchild state Z\\n" + "x" * 9000
    request.node.user_properties.append(("ihv_timeout_evidence", evidence))
    subprocess.run([sys.executable, '-c', 'import time; time.sleep(30)'], timeout=.05)

def test_failed(request):
    request.node.user_properties.append(("ihv_timeout_evidence", "not a timeout"))
    assert False
"""
    )
    result = pytester.runpytest_subprocess(
        "-p", "dev.checks.pytest_timeout_policy", "-q", "-n", str(workers), timeout=120
    )
    output = result.stdout.str()
    summary = output[output.index("Inconclusive timeouts") :]
    assert "    wrapper state S" in summary
    assert "    child state Z" in summary
    assert "    [evidence cut at 4000 characters]" in summary
    assert "x" * 4000 not in summary
    assert "not a timeout" not in summary


def test_assertions_and_command_errors_still_fail(pytester, monkeypatch):
    """An exception cause or timeout-shaped text cannot hide a semantic failure."""
    configure(pytester, monkeypatch)
    pytester.makepyfile(
        test_checks="""
import subprocess,sys
def test_assertion():
    try:
        raise TimeoutError('earlier operation')
    except TimeoutError as cause:
        raise AssertionError('real contract failure') from cause
def test_command_error():
    subprocess.run([sys.executable, '-c', 'raise SystemExit(7)'], check=True)
def test_timeout_text():
    raise RuntimeError('operation timeout text')
"""
    )
    result = pytester.runpytest_subprocess(
        "-p",
        "dev.checks.pytest_timeout_policy",
        "-q",
        "--maxfail=0",
        timeout=120,
    )
    assert result.ret == 1
    result.assert_outcomes(failed=3)
    assert "inconclusive" not in result.stdout.str()


@pytest.mark.parametrize("options", [("-n", "0"), ("-n", "2"), ("--no-summary",)])
def test_setup_and_teardown_timeouts_remain_inconclusive(pytester, monkeypatch, options):
    """Fixture deadlines continue the run and fail it, without hiding incomplete cleanup."""
    configure(pytester, monkeypatch)
    pytester.makepyfile(
        test_checks="""
import pytest,subprocess
@pytest.fixture
def setup_timeout():
    raise TimeoutError('setup detail')
@pytest.fixture
def teardown_timeout():
    yield
    raise subprocess.TimeoutExpired(['private command'], 2)
def test_setup(setup_timeout):
    assert False, 'timed-out setup must not run its test body'
def test_teardown(teardown_timeout):
    assert True
def test_after():
    assert True
"""
    )
    result = pytester.runpytest_subprocess(
        "-p",
        "dev.checks.pytest_timeout_policy",
        "-q",
        *options,
        "--junitxml=results.xml",
        timeout=120,
    )
    assert result.ret == pytest.ExitCode.TESTS_FAILED, result.stdout.str()
    assert "2 inconclusive" in result.stdout.str()
    assert "1 passed" in result.stdout.str()
    if "--no-summary" not in options:
        assert "[setup]" in result.stdout.str() and "[teardown]" in result.stdout.str()
    cases = ET.parse(pytester.path / "results.xml").findall(".//testcase")
    assert len([case for case in cases if case.find("skipped") is not None]) == 2
    assert all(case.find("error") is None for case in cases)


def test_collection_timeout_keeps_other_modules_runnable(pytester, monkeypatch):
    """A module import timeout stays visible and fails the run without aborting collection."""
    configure(pytester, monkeypatch)
    pytester.makepyfile(
        test_import="""
from urllib.error import URLError
raise URLError(TimeoutError('private detail'))
""",
        test_other="def test_other():\n    assert True",
    )
    result = pytester.runpytest_subprocess(
        "-p",
        "dev.checks.pytest_timeout_policy",
        "-q",
        "--junitxml=results.xml",
        timeout=120,
    )
    assert result.ret == pytest.ExitCode.TESTS_FAILED, result.stdout.str()
    result.assert_outcomes(passed=1, skipped=1)
    assert "[collect]" in result.stdout.str()
    assert "private detail" not in result.stdout.str()


def test_a_run_without_timeouts_still_passes(pytester, monkeypatch):
    """The policy changes the exit status only when a check timed out."""
    configure(pytester, monkeypatch)
    pytester.makepyfile(test_checks="def test_ok():\n    assert True")
    result = pytester.runpytest_subprocess(
        "-p",
        "dev.checks.pytest_timeout_policy",
        "-q",
        timeout=120,
    )
    assert result.ret == pytest.ExitCode.OK, result.stdout.str()
    assert "Inconclusive timeouts" not in result.stdout.str()
