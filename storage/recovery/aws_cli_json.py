"""Own captured AWS CLI JSON requests and recovery read retry timing."""

from __future__ import annotations

import json
import subprocess
import time
from typing import Any


def run_aws_json(
    command: list[str],
    *,
    response_error: str = "AWS CLI response was not an object",
    failure_message: str = "unknown AWS CLI failure",
) -> dict[str, Any]:
    """Decode an AWS CLI object response with five attempts for command failures.

    Args:
        command: Complete command and arguments to run without a shell.
        response_error: Error for valid JSON that is not an object.
        failure_message: Final failure text when stdout and stderr are empty.

    Returns:
        The decoded object, or an empty object when stdout is empty.

    Raises:
        RuntimeError: If all commands fail or a response is not an object.
        json.JSONDecodeError: If a successful command returns invalid JSON.
        OSError: If the command cannot start. Launch and parse errors are not retried.
    """

    for attempt in range(1, 6):
        result = subprocess.run(command, check=False, capture_output=True, text=True)
        if result.returncode == 0:
            payload = json.loads(result.stdout or "{}")
            if not isinstance(payload, dict):
                raise RuntimeError(response_error)
            return payload
        if attempt == 5:
            message = result.stderr.strip() or result.stdout.strip() or failure_message
            raise RuntimeError(message)
        time.sleep(min(2**attempt, 30))
    raise AssertionError("unreachable")
