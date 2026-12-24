"""Focused Kubernetes and report doubles for direct-ODM batch-runner regressions."""

from __future__ import annotations

from typing import Any


class BatchApiError(Exception):
    """Represent the Kubernetes API status errors exercised by the runner tests.

    Attributes:
        status: HTTP-style status code returned by the simulated Kubernetes API.
    """

    def __init__(self, status: int) -> None:
        """Initialize the error with a Kubernetes API status code.

        Args:
            status: HTTP-style response status.
        """

        self.status = status


class BatchApiDouble:
    """Record direct-ODM Job operations without contacting Kubernetes.

    Attributes:
        created: Submitted Job manifests in call order.
        created_namespaces: Namespace supplied for each submitted Job.
        deleted: Deleted ``(namespace, name)`` pairs in call order.
        states: Simulated Job states keyed by ``(namespace, name)``.
        conditions: Status conditions of a failed Job keyed by ``(namespace, name)``.
    """

    def __init__(self) -> None:
        """Initialize empty operation logs and simulated Job state."""

        self.created: list[dict[str, Any]] = []
        self.created_namespaces: list[str] = []
        self.deleted: list[tuple[str, str]] = []
        self.states: dict[tuple[str, str], str] = {}
        self.conditions: dict[tuple[str, str], list[dict[str, str]]] = {}

    def create_namespaced_job(self, *, namespace: str, body: dict[str, Any]) -> None:
        """Record a Job submission in the direct-ODM namespace.

        Args:
            namespace: Kubernetes namespace receiving the Job.
            body: Rendered Kubernetes Job manifest.
        """

        assert namespace == "ihv-cenic"
        self.created.append(body)
        self.created_namespaces.append(namespace)

    def read_namespaced_job(self, *, name: str, namespace: str) -> dict[str, object]:
        """Return the simulated status for one Job.

        Args:
            name: Kubernetes Job name.
            namespace: Kubernetes namespace containing the Job.

        Returns:
            Minimal Kubernetes-style Job status payload.

        Raises:
            BatchApiError: If the simulated Job does not exist.
        """

        state = self.states.get((namespace, name))
        if state is None:
            raise BatchApiError(404)
        if state == "succeeded":
            return {"status": {"succeeded": 1}}
        if state == "failed":
            return {
                "status": {
                    "failed": 1,
                    "conditions": self.conditions.get((namespace, name), []),
                }
            }
        return {"status": {"active": 1}}

    def list_namespaced_job(
        self, *, namespace: str, label_selector: str, **_kwargs: Any
    ) -> dict[str, Any]:
        """List created processor manifests with their simulated terminal conditions."""
        assert namespace == "ihv-cenic"
        assert (
            label_selector
            == "app.kubernetes.io/name=map-direct-odm-batch,ihv.cenic/stage=direct-odm"
        )
        items = []
        for body in self.created:
            labels = body["metadata"].get("labels", {})
            if (
                labels.get("app.kubernetes.io/name") != "map-direct-odm-batch"
                or labels.get("ihv.cenic/stage") != "direct-odm"
            ):
                continue
            state = self.states.get((namespace, body["metadata"]["name"]))
            terminal = {"succeeded": "Complete", "failed": "Failed"}.get(state or "")
            status = {"conditions": [{"type": terminal, "status": "True"}]} if terminal else {}
            items.append(dict(body, status=status))
        return {"items": items}

    def delete_namespaced_job(
        self,
        *,
        name: str,
        namespace: str,
        propagation_policy: str,
    ) -> None:
        """Record a background Job deletion and remove its simulated state.

        Args:
            name: Kubernetes Job name.
            namespace: Kubernetes namespace containing the Job.
            propagation_policy: Kubernetes dependent-deletion policy.
        """

        assert namespace == "ihv-cenic"
        assert propagation_policy == "Background"
        self.deleted.append((namespace, name))
        self.states.pop((namespace, name), None)


_RELATIVE = "H4/2026-07-17/m3m/"


def ready_sorted_metadata_report() -> dict[str, object]:
    """Return ready M3M records spanning still imagery and video-only input.

    Returns:
        Sorted-media metadata report with two processable still-image sets and one excluded
        video-only set. The multispectral set lists its one band TIFF in the file rows.
    """

    return {
        "files": [
            {
                "key": f"IHV/SORTED/BLOCKS/{_RELATIVE}DJI_MS/DJI_20260717120000_0001_MS_G.TIF",
                "relative_parent": f"{_RELATIVE}DJI_MS",
                "role": "media",
            }
        ],
        "source": {"bucket": "ihv-cenic"},
        "set_validation": {
            "sets": [
                _ready_set("drone_multispectral", "DJI_MS"),
                _ready_set("drone_rgb_image", "DJI_RGB"),
                _ready_set("drone_rgb_video", "DJI_VIDEO"),
            ]
        },
    }


def _ready_set(asset_class: str, set_name: str) -> dict[str, object]:
    """Return one ready M3M set record.

    Args:
        asset_class: Canonical map-ingestion asset class.
        set_name: Capture-set directory name.

    Returns:
        Ready sorted-set record for direct-ODM approval tests.
    """

    relative = f"{_RELATIVE}{set_name}"
    return {
        "workspace_mode": "cephfs",
        "asset_class": asset_class,
        "file_count": 1,
        "modality": asset_class.removeprefix("drone_"),
        "path_metadata": {
            "block_id": "H4",
            "capture_date": "2026-07-17",
            "set_name": set_name,
            "source": "m3m",
        },
        "relative_set_path": relative,
        "set_prefix": f"IHV/SORTED/BLOCKS/{relative}",
        "status": "ready",
        "total_size": 20,
    }
