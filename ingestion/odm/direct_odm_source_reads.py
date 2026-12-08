"""Read native ODM source images in parallel inside generated stage scripts.

Each read on the shared CephFS scratch claim waits for its own network round trips, so one
reader is slow. On December 8, 2026 a probe on that claim read 403 MB at 7.0 MB/s with one
reader. With eight readers it read at 62.1 MB/s, with the same CPU time.
"""

from __future__ import annotations

_READERS = 8
_PROGRESS_EVERY = 100


def parallel_map_script() -> str:
    """Return Python code that defines ``_parallel_map`` for a generated script.

    ``_parallel_map(function, values, label)`` runs ``function`` on each value in eight reader
    threads and returns the results in input order. It writes ``<label>: 0 of <total>`` to
    standard error before the first read. After each 100th result and after the last result,
    it writes ``<label>: <done> of <total> after <seconds> s``. The results come in input
    order, so a failed read stops the loop when all reads before it are complete. Then the
    pool cancels the reads that did not start, waits for the running reads, and gives the
    error to the caller of ``_parallel_map``.

    Returns:
        Python code without a heredoc wrapper.
    """

    return (
        "def _parallel_map(function, values, label):\n"
        "    import concurrent.futures\n"
        "    import sys\n"
        "    import time\n"
        "    total = len(values)\n"
        "    print(f'{label}: 0 of {total}', file=sys.stderr, flush=True)\n"
        "    started = time.monotonic()\n"
        "    results = []\n"
        f"    with concurrent.futures.ThreadPoolExecutor({_READERS}) as pool:\n"
        "        try:\n"
        "            for result in pool.map(function, values):\n"
        "                results.append(result)\n"
        "                done = len(results)\n"
        f"                if done % {_PROGRESS_EVERY} == 0 or done == total:\n"
        "                    seconds = time.monotonic() - started\n"
        "                    line = f'{label}: {done} of {total} after {seconds:.0f} s'\n"
        "                    print(line, file=sys.stderr, flush=True)\n"
        "        finally:\n"
        "            pool.shutdown(wait=False, cancel_futures=True)\n"
        "    return results\n"
    )


__all__ = ["parallel_map_script"]
