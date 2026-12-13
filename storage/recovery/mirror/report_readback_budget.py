"""Coordinate recovery cancellation, data deadlines and one shared stream bandwidth budget."""

import threading
import time

from storage.recovery.mirror.report_readback_core import ReadbackGuard, demand


class ReadbackBudget:
    """Share a worker's data budget while reserving its final proof-retention interval.

    Data checks and stream waits respect cancellation. Retention checks deliberately
    use the final deadline even after cancellation so failed reads can retain progress.
    The shared bandwidth schedule limits all streams to 32 MiB per second together.
    """

    def __init__(self, *, seconds: float, retention_seconds: float = 0) -> None:
        """Start the fixed worker interval and its shared cancellation state.

        Args:
            seconds: Total mode-specific worker duration.
            retention_seconds: Final interval reserved for proof retention.
        """
        self._final_deadline = time.monotonic() + seconds
        self._data_deadline = self._final_deadline - retention_seconds
        self.stop = threading.Event()
        self._bandwidth_lock = threading.Lock()
        self._next_read = time.monotonic()

    def check_data_deadline(self) -> None:
        """Require uncancelled data reads before the data deadline.

        Raises:
            ReadbackGuard: If data time expires or the worker is cancelled.
        """
        demand(
            not self.stop.is_set() and time.monotonic() < self._data_deadline,
            "Readback deadline reached",
        )

    def check_retention_deadline(self) -> None:
        """Require proof retention before the final deadline, including after cancellation.

        Raises:
            ReadbackGuard: If the final retention deadline expires.
        """
        demand(
            time.monotonic() < self._final_deadline, "Checkpoint retention deadline reached"
        )

    def throttle(self, size: int) -> None:
        """Reserve a stream's bytes in the shared schedule and wait outside its lock.

        Args:
            size: Byte count to charge to the aggregate 32 MiB/s limit.

        Raises:
            ReadbackGuard: If cancellation interrupts the scheduled wait.
        """
        with self._bandwidth_lock:
            now = time.monotonic()
            self._next_read = max(now, self._next_read) + size / (32 * 1024 * 1024)
            delay = self._next_read - now
        if self.stop.wait(delay):
            raise ReadbackGuard("Readback stopped")
