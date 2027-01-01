"""Tell an image pull that another try can pass from one that needs a change to the Pod.

The kubelet reports a failed pull as ``ErrImagePull``, then ``ImagePullBackOff`` while it
waits to try again. A registry or network fault, or a pull that containerd cancels after 5
minutes without progress (``context canceled``), can pass on another try or another node. A
missing image or a refused login cannot. The stalled-pull recovery
(``k8s.failure_logging.pull_stall_recovery``) reads these markers. The Dagster run-Pod health
check runs as a script without this package, so ``ingestion/dagster/health/run_pod_health.py``
keeps the same markers, and ``tests/common/test_image_pull.py`` keeps the two sets equal.
"""

from __future__ import annotations

IMAGE_PULL_WAITING_REASONS = frozenset({"ErrImagePull", "ImagePullBackOff"})
TRANSIENT_IMAGE_PULL_MESSAGE_MARKERS = frozenset(
    {
        "429 too many requests",
        "500 internal server error",
        "502 bad gateway",
        "503 service unavailable",
        "504 gateway timeout",
        "connection refused",
        "connection reset",
        "context canceled",
        "context deadline exceeded",
        "dial tcp",
        "i/o timeout",
        "no route to host",
        "temporary failure",
        "tls handshake timeout",
        "unexpected eof",
    }
)


def transient_image_pull_message(message: str) -> bool:
    """Return whether an image-pull message describes recoverable infrastructure.

    Args:
        message: Container waiting-state or Kubernetes Warning-event message.

    Returns:
        ``True`` for registry/network failures that Kubernetes can retry without an
        operator changing the pod specification.
    """
    normalized = message.casefold()
    return any(marker in normalized for marker in TRANSIENT_IMAGE_PULL_MESSAGE_MARKERS)


__all__ = [
    "IMAGE_PULL_WAITING_REASONS",
    "TRANSIENT_IMAGE_PULL_MESSAGE_MARKERS",
    "transient_image_pull_message",
]
