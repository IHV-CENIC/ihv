"""Snapshot Kubernetes resources and record guarded cleanup actions."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from kubernetes import client


class CleanupJournal:
    """Keep resource snapshots and ordered actions for one cleanup run."""

    def __init__(self, api: Any, output: Path, events: list[dict[str, Any]]) -> None:
        """Bind the serializer, existing output directory, and current action list.

        Args:
            api: Kubernetes client that serializes resource objects.
            output: Existing directory for snapshots and the action log.
            events: Mutable action list, optionally loaded by a resumed run.
        """

        self._api = api
        self._output = output
        self._events = events

    @property
    def action_count(self) -> int:
        """Return the number of recorded actions, including prior run actions."""

        return len(self._events)

    def save(self, obj: Any) -> None:
        """Write a resource snapshot and set its mode to 0600 before returning.

        Args:
            obj: Kubernetes resource with namespace, kind, and name.
        """

        path = self._output / (
            obj.metadata.namespace + "-" + obj.kind.lower() + "-" + obj.metadata.name + ".json"
        )
        path.write_text(json.dumps(self._api.sanitize_for_serialization(obj), indent=2))
        path.chmod(0o600)

    def record(self, event: dict[str, Any]) -> None:
        """Append an action and rewrite the log in its existing JSON format.

        A failed write leaves the appended action in memory.

        Args:
            event: Completed action to append after any prior run actions.
        """

        self._events.append(event)
        (self._output / "actions.json").write_text(json.dumps(self._events, indent=2))

    def remove(self, obj: Any, delete: Callable[..., Any]) -> None:
        """Save a snapshot, delete the exact observed resource, then record success.

        Args:
            obj: Resource already selected and checked by the cleanup script.
            delete: Bound Kubernetes method for deleting this resource kind.
        """

        self.save(obj)
        metadata = obj.metadata
        delete(
            metadata.name,
            metadata.namespace,
            body=client.V1DeleteOptions(
                preconditions=client.V1Preconditions(
                    uid=metadata.uid, resource_version=metadata.resource_version
                ),
                propagation_policy="Background",
            ),
        )
        event = {
            "namespace": metadata.namespace,
            "kind": obj.kind,
            "name": metadata.name,
            "uid": metadata.uid,
            "action": "deleted",
        }
        self.record(event)
        print(event, flush=True)
