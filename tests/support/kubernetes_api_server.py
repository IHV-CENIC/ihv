"""Serve a local Kubernetes API that enforces the request rules of the real API server.

A fake client only repeats what a test assumes the API server accepts. On January 2 a fake
client passed the eviction of the stalled-pull recovery, and the live API server answered it
with HTTP 415, because the real client sent a form media type. This server runs behind the
real ``KubernetesServiceAccountClient``, so a test sends the same bytes and headers as a Pod:

- A request needs ``Authorization: Bearer ...`` (401 otherwise).
- A POST or PUT body must be JSON or YAML; an empty ``Content-Type`` means JSON, as in the
  input negotiation of the API server. Any other media type gets 415 ``UnsupportedMediaType``.
- A PATCH needs a patch media type: JSON Patch, merge patch, strategic merge patch, or apply
  patch (415 otherwise). A failed JSON Patch ``test`` operation gets 422.
- Each write sets a new ``metadata.resourceVersion``.
- ``POST .../pods/NAME/eviction`` with a ``policy/v1`` ``Eviction`` deletes the Pod.
- A Pod list reads ``labelSelector`` with equality terms, such as ``app=hub,component=hub``.

A test stores objects by API path, and ``on_write`` stands in for a controller, for example
to delete the Pods when a Deployment scales to 0. ``requests`` keeps each request.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
import copy
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import itertools
import json
from threading import Lock
from typing import Any
import urllib.parse

from k8s.runtime.k8s_service_account import KubernetesServiceAccountClient

from tests.support.http_server_support import serving

PATCH_TYPES = {
    "application/json-patch+json",
    "application/merge-patch+json",
    "application/strategic-merge-patch+json",
    "application/apply-patch+yaml",
}
BODY_TYPES = {"application/json", "application/yaml", "application/vnd.kubernetes.protobuf"}


class ApiFailure(Exception):
    """An API error that the handler returns as a ``Status`` object."""

    def __init__(self, code: int, reason: str, message: str) -> None:
        super().__init__(message)
        self.code, self.reason, self.message = code, reason, message


@dataclass
class Request:
    """One request as the server received it."""

    method: str
    path: str
    query: dict[str, str]
    content_type: str
    body: Any


@dataclass
class LocalKubernetesApi:
    """The state of the local API: its objects, its requests, and its controller hook."""

    objects: dict[str, dict[str, Any]] = field(default_factory=dict)
    requests: list[Request] = field(default_factory=list)
    on_write: Callable[[LocalKubernetesApi, str, dict[str, Any]], None] | None = None
    lock: Lock = field(default_factory=Lock)
    _versions: Iterator[int] = field(default_factory=lambda: itertools.count(100))

    def put(self, path: str, obj: dict[str, Any]) -> None:
        """Store an object at its API path, with a new resourceVersion."""
        obj.setdefault("metadata", {})["resourceVersion"] = str(next(self._versions))
        self.objects[path] = obj

    def pods(self, namespace: str) -> list[dict[str, Any]]:
        """Return the stored Pods of a namespace."""
        prefix = f"/api/v1/namespaces/{namespace}/pods/"
        return [
            o for p, o in self.objects.items() if p.startswith(prefix) and p.count("/") == 6
        ]

    def handle(
        self, method: str, path: str, query: dict[str, str], ctype: str, raw: bytes
    ) -> tuple[int, Any]:
        body = self._body(method, ctype, raw)
        self.requests.append(Request(method, path, query, ctype, body))
        if method == "GET":
            return 200, self._get(path, query)
        if method == "PATCH":
            return 200, self._patch(path, ctype, body)
        if method == "POST" and path.endswith("/eviction"):
            return 201, self._evict(path, body)
        if method == "DELETE":
            self._existing(path)
            return 200, self.objects.pop(path)
        raise ApiFailure(405, "MethodNotAllowed", f"{method} {path} is not served here")

    @staticmethod
    def _body(method: str, ctype: str, raw: bytes) -> Any:
        if method == "PATCH":
            if ctype not in PATCH_TYPES:
                raise ApiFailure(
                    415,
                    "UnsupportedMediaType",
                    f"the server does not support the patch type {ctype!r}",
                )
        elif raw and (ctype or "application/json") not in BODY_TYPES:
            raise ApiFailure(
                415,
                "UnsupportedMediaType",
                "the body of the request was in an unknown format - "
                "accepted media types include: " + ", ".join(sorted(BODY_TYPES)),
            )
        if not raw:
            return None
        try:
            return json.loads(raw)
        except json.JSONDecodeError as error:
            raise ApiFailure(400, "BadRequest", f"body is not JSON: {error}") from None

    def _existing(self, path: str) -> dict[str, Any]:
        if path not in self.objects:
            raise ApiFailure(404, "NotFound", f"{path} not found")
        return self.objects[path]

    def _get(self, path: str, query: dict[str, str]) -> Any:
        if path in self.objects:
            return self.objects[path]
        parts = path.strip("/").split("/")
        if len(parts) == 5 and parts[:3] == ["api", "v1", "namespaces"] and parts[4] == "pods":
            terms = [t.split("=", 1) for t in query.get("labelSelector", "").split(",") if t]
            items = [
                p
                for p in self.pods(parts[3])
                if all((p["metadata"].get("labels") or {}).get(k) == v for k, v in terms)
            ]
            return {"kind": "PodList", "apiVersion": "v1", "items": items}
        raise ApiFailure(404, "NotFound", f"{path} not found")

    def _patch(self, path: str, ctype: str, body: Any) -> dict[str, Any]:
        obj = copy.deepcopy(self._existing(path))
        if ctype == "application/json-patch+json":
            for op in body:
                _json_patch(obj, op)
        else:
            obj = _merge(obj, body)
        self.put(path, obj)
        if self.on_write is not None:
            self.on_write(self, path, obj)
        return obj

    def _evict(self, path: str, body: Any) -> dict[str, Any]:
        if not isinstance(body, dict) or body.get("kind") != "Eviction":
            raise ApiFailure(400, "BadRequest", "the body must be a policy/v1 Eviction")
        pod_path = path.removesuffix("/eviction")
        self._existing(pod_path)
        del self.objects[pod_path]
        return {"kind": "Status", "apiVersion": "v1", "status": "Success", "code": 201}


def _merge(target: Any, patch: Any) -> Any:
    if not isinstance(patch, dict):
        return copy.deepcopy(patch)
    result = dict(target) if isinstance(target, dict) else {}
    for key, value in patch.items():
        if value is None:
            result.pop(key, None)
        else:
            result[key] = _merge(result.get(key), value)
    return result


def _json_patch(obj: dict[str, Any], op: dict[str, Any]) -> None:
    parts = [p.replace("~1", "/").replace("~0", "~") for p in op["path"].split("/")[1:]]
    parent: Any = obj
    for part in parts[:-1]:
        parent = parent[int(part)] if isinstance(parent, list) else parent[part]
    last = parts[-1]
    key: Any = int(last) if isinstance(parent, list) and last != "-" else last
    if op["op"] == "test":
        if parent[key] != op["value"]:
            raise ApiFailure(422, "Invalid", f"test operation for path {op['path']!r} failed")
    elif op["op"] in ("replace", "add"):
        if isinstance(parent, list) and key == "-":
            parent.append(op["value"])
        else:
            parent[key] = op["value"]
    elif op["op"] == "remove":
        del parent[key]
    else:
        raise ApiFailure(422, "Invalid", f"unsupported JSON Patch op {op['op']!r}")


def _handler(api: LocalKubernetesApi) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args: Any) -> None:
            return

        def _serve(self) -> None:
            url = urllib.parse.urlsplit(self.path)
            query = dict(urllib.parse.parse_qsl(url.query))
            ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip()
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            try:
                if not (self.headers.get("Authorization") or "").startswith("Bearer "):
                    raise ApiFailure(401, "Unauthorized", "Unauthorized")
                with api.lock:
                    code, body = api.handle(self.command, url.path, query, ctype, raw)
            except ApiFailure as failure:
                code = failure.code
                body = {
                    "kind": "Status",
                    "apiVersion": "v1",
                    "metadata": {},
                    "status": "Failure",
                    "message": failure.message,
                    "reason": failure.reason,
                    "code": failure.code,
                }
            data = json.dumps(body).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        do_GET = do_POST = do_PATCH = do_DELETE = do_PUT = _serve

    return Handler


@contextmanager
def local_kubernetes_api(
    api: LocalKubernetesApi | None = None,
) -> Iterator[tuple[LocalKubernetesApi, KubernetesServiceAccountClient]]:
    """Serve the local API and yield it with a real client that talks to it over HTTP."""

    api = api or LocalKubernetesApi()
    server = ThreadingHTTPServer(("127.0.0.1", 0), _handler(api))
    with serving(server):
        client = KubernetesServiceAccountClient(
            base_url=f"http://127.0.0.1:{server.server_port}",
            token="test-token",
            context=None,  # type: ignore[arg-type]
        )
        yield api, client
