"""Generated source readers run in parallel, keep input order, log progress, and stop early."""

from __future__ import annotations

import re
import subprocess
import sys

from ingestion.odm.direct_odm_source_reads import parallel_map_script


def _run(script: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-c", parallel_map_script() + script],
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )


def test_parallel_map_reads_in_parallel_and_keeps_input_order() -> None:
    """Four calls must run at the same time, and the results keep the input order."""
    result = _run(
        "import threading\n"
        "barrier = threading.Barrier(4, timeout=10)\n"
        "def work(value):\n"
        "    barrier.wait()\n"
        "    return value * 2\n"
        "print(_parallel_map(work, [3, 1, 2, 0], 'items'))\n"
    )

    assert result.stdout.strip() == "[6, 2, 4, 0]"
    lines = result.stderr.splitlines()
    assert lines[0] == "items: 0 of 4"
    assert re.fullmatch(r"items: 4 of 4 after \d+ s", lines[1])
    assert len(lines) == 2


def test_parallel_map_logs_the_start_each_hundredth_result_and_the_last() -> None:
    """Progress lines give the count and the elapsed whole seconds."""
    result = _run(
        "values = _parallel_map(str, list(range(250)), 'items')\n"
        "assert values == [str(value) for value in range(250)]\n"
    )

    lines = result.stderr.splitlines()
    assert lines[0] == "items: 0 of 250"
    matches = [re.fullmatch(r"items: (\d+) of 250 after \d+ s", line) for line in lines[1:]]
    assert [match[1] for match in matches if match] == ["100", "200", "250"]
    assert len(matches) == 3


def test_parallel_map_stops_queued_reads_when_one_read_fails() -> None:
    """A failed read cancels the queued reads, and its error reaches the caller."""
    result = _run(
        "import time\n"
        "started = []\n"
        "def work(value):\n"
        "    started.append(value)\n"
        "    if value == 0:\n"
        "        raise SystemExit('changed source')\n"
        "    time.sleep(0.05)\n"
        "    return value\n"
        "try:\n"
        "    _parallel_map(work, list(range(200)), 'items')\n"
        "except SystemExit as error:\n"
        "    print(f'{error}|{len(started)}')\n"
    )

    message, started = result.stdout.strip().split("|")
    assert message == "changed source"
    assert int(started) < 50
