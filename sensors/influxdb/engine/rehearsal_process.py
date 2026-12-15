"""Own native rehearsal server readiness, shutdown, and credential-safe CLI execution."""

from contextlib import contextmanager
import os
import signal
import subprocess
import time
from typing import TYPE_CHECKING
import urllib.error

if TYPE_CHECKING or __package__:
    from sensors.influxdb.engine import rehearsal_http as http
else:
    import rehearsal_http as http


@contextmanager
def server(binary, database, port, log):
    """Run one disposable loopback server and require readiness and clean shutdown.

    Args:
        binary: Native influxd executable to start.
        database: Local database directory, created when absent.
        port: Loopback port used by this server alone.
        log: File replaced with combined native output.

    Yields:
        The loopback base URL after health and readiness succeed.

    Raises:
        AssertionError: If startup fails, readiness exceeds 120 seconds, shutdown
            exceeds
            60 seconds after SIGINT, or the server exits with a nonzero status.

    Tasks and reporting are disabled. A shutdown timeout triggers kill and a final
    10-second wait.
    """
    database.mkdir(parents=True, exist_ok=True)
    host = f"http://127.0.0.1:{port}"
    command = [
        str(binary),
        "--bolt-path",
        str(database / "influxd.bolt"),
        "--sqlite-path",
        str(database / "influxd.sqlite"),
        "--engine-path",
        str(database / "engine"),
        "--http-bind-address",
        f"127.0.0.1:{port}",
        "--no-tasks",
        "--reporting-disabled",
        "--storage-retention-check-interval",
        "8760h",
    ]
    with log.open("wb") as output:
        process = subprocess.Popen(command, stdout=output, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + 120
            while True:
                assert process.poll() is None, "Native server exited before readiness"
                try:
                    health = http.api(host, "/health", "")
                    http.api(host, "/ready", "")
                    assert health["status"] == "pass"
                    break
                except (urllib.error.URLError, AssertionError):
                    assert time.monotonic() < deadline, "Native readiness deadline"
                    time.sleep(1)
            yield host
        finally:
            if process.poll() is None:
                process.send_signal(signal.SIGINT)
                try:
                    process.wait(timeout=60)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=10)
                    raise AssertionError("Native server did not stop cleanly") from None
            assert process.returncode == 0, "Native server shutdown failed"


def cli(binary, arguments, token, log, timeout=600):
    """Run a native CLI command with explicit credentials and combined file output.

    Args:
        binary: Native influx CLI executable.
        arguments: Exact command arguments, which can contain a private operator token.
        token: Sole inherited Influx credential installed in the child environment.
        log: File replaced with combined command output; its parent also holds the
            absent config path.
        timeout: Maximum command duration in seconds.

    Raises:
        RuntimeError: If the command exceeds its deadline.
        AssertionError: If the command exits with a nonzero status.

    Inherited INFLUX variables are removed. Failure messages exclude command text and
    token values.
    """
    environment = {
        key: value for key, value in os.environ.items() if not key.startswith("INFLUX_")
    }
    environment.update(
        INFLUX_TOKEN=token, INFLUX_CONFIGS_PATH=str(log.parent / "absent-config")
    )
    with log.open("wb") as output:
        try:
            result = subprocess.run(
                [str(binary), *arguments],
                env=environment,
                stdout=output,
                stderr=subprocess.STDOUT,
                check=False,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            raise RuntimeError("Native CLI deadline exceeded") from None
        assert result.returncode == 0, "Native CLI command failed"
