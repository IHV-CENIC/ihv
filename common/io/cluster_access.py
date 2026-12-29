"""Check one Kubernetes permission for the current caller. Never change cluster policy.

Run `python -m common.io.cluster_access get pods -n NS --name POD --subresource log`.
A check never runs the requested operation or grants approval. Exit 0 means allowed,
1 denied and 2 unknown. Use `--refresh` after a role change.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from contextlib import closing
from dataclasses import dataclass
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import time
from typing import Any

from common.io.nrp_preflight import job_fingerprint, manifest_report, preview_failed

# Access checks

REVIEW_URL = "/apis/authorization.k8s.io/v1/selfsubjectaccessreviews"
ACCESS_TTL = {"denied": 900, "allowed": 120}
# The kinds that a guarded ``create -f -`` accepts, with the apiVersion of each.
# The Event is the ReaderStopped event of k8s.jobs.reader_pod.
CREATE_VERSIONS = {
    "Pod": "v1",
    "Job": "batch/v1",
    "PersistentVolumeClaim": "v1",
    "Event": "v1",
}


@dataclass(frozen=True)
class AccessRequest:
    """An exact resource request. An empty namespace denotes cluster scope."""

    verb: str
    resource: str
    namespace: str
    group: str = ""
    name: str = ""
    subresource: str = ""


def access_digest(value: Any) -> str:
    """Derive an opaque cache key. Do not persist identities, object names or replies."""

    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def access_cache(key: str, now: int, decision: str | None = None) -> str | None:
    """Read or replace one decision. Discard old entries, including after clock rollback."""

    folder = Path(os.getenv("NRP_ACCESS_CACHE") or Path.home() / ".cache" / "nrp-access")
    file = folder / "reviews.sqlite3"
    try:
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        if file.is_symlink():
            return None
        if not file.exists():
            file.touch(mode=0o600, exist_ok=True)
        if file.stat().st_mode & 0o077:
            return None
        with closing(sqlite3.connect(file, timeout=1)) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS reviews (key TEXT PRIMARY KEY,"
                " decision TEXT, stamp INTEGER)"
            )
            if decision:
                db.execute(
                    "DELETE FROM reviews WHERE stamp <= ? OR stamp > ?", (now - 900, now)
                )
                db.execute("DELETE FROM reviews WHERE key = ?", (key,))
                if decision in ACCESS_TTL:
                    db.execute("INSERT INTO reviews VALUES (?,?,?)", (key, decision, now))
                return decision
            row = db.execute(
                "SELECT decision,stamp FROM reviews WHERE key = ?", (key,)
            ).fetchone()
            if (
                row
                and row[0] in ACCESS_TTL
                and isinstance(row[1], int)
                and 0 <= now - row[1] < ACCESS_TTL[row[0]]
            ):
                return str(row[0])
    except (OSError, sqlite3.Error):
        pass
    return None


def access_query(args: list[str], body: str | None = None) -> dict[str, Any]:
    """Run a bounded local query or self review. Never save stderr or raw configuration."""

    try:
        result = subprocess.run(
            ["kubectl", *args],
            input=body,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        data = json.loads(result.stdout) if not result.returncode else None
        return data if isinstance(data, dict) else {}
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return {}


def access_request(
    args: Sequence[str], namespace: str, body: str | None
) -> list[AccessRequest]:
    """Map the operator tools' known requests. Do not infer rules for arbitrary commands."""

    if len(args) < 2:
        return []
    verb, target = args[:2]
    if verb == "logs":
        return [
            AccessRequest("get", "pods", namespace, name=target),
            AccessRequest("get", "pods", namespace, name=target, subresource="log"),
        ]
    if verb == "exec" and "--" in args:
        # The reader uses -i. The snapshot can supply -c before its Pod name.
        positional = list(args[1 : args.index("--")])
        if "-c" in positional:
            i = positional.index("-c")
            del positional[i : i + 2]
        names = [v for v in positional if not v.startswith("-")]
        if len(names) == 1:
            name = names[0]
            if name.startswith(("deploy/", "deployment/")):
                # kubectl chooses a Pod. Check general exec permission for this mode only.
                # This decision never suppresses a separately approved named Pod request.
                return [
                    AccessRequest("get", "deployments", namespace, "apps", name.split("/")[1]),
                    AccessRequest("list", "pods", namespace),
                    AccessRequest("create", "pods", namespace, subresource="exec"),
                ]
            name = name.removeprefix("pod/")
            if "/" not in name:
                return [
                    AccessRequest("get", "pods", namespace, name=name),
                    AccessRequest("create", "pods", namespace, name=name, subresource="exec"),
                ]
    if verb == "delete" and target in ("job", "pod") and len(args) > 2:
        return [
            AccessRequest(
                "delete", target + "s", namespace, "batch" if target == "job" else "", args[2]
            )
        ]
    if verb == "delete" and target == "--raw" and len(args) > 2:
        path = re.fullmatch(
            r"/(?:apis/batch/v1|api/v1)/namespaces/([^/]+)/(jobs|pods)/([^/]+)", args[2]
        )
        if path:
            ns, kind, name = path.groups()
            return [AccessRequest("delete", kind, ns, "batch" if kind == "jobs" else "", name)]
    if verb == "create":
        if target == "job":
            reads = [
                AccessRequest("get", "cronjobs", namespace, "batch", arg.split("/", 1)[1])
                for arg in args
                if arg.startswith("--from=cronjob/")
            ]
            return [*reads, AccessRequest("create", "jobs", namespace, "batch")]
        if body and "-f" in args:
            try:
                kind = json.loads(body)["kind"]
                version = CREATE_VERSIONS[kind]
            except (KeyError, TypeError, ValueError):
                return []
            group = version.rpartition("/")[0]
            return [AccessRequest("create", kind.lower() + "s", namespace, group)]
    if verb != "get":
        return []
    name = args[2] if len(args) > 2 and not args[2].startswith("-") else ""
    resources = []
    for kind in target.split(","):
        kind = {"job": "jobs", "pod": "pods", "cronjob": "cronjobs"}.get(kind, kind)
        if kind in ("pods", "events", "secrets", "configmaps", "persistentvolumeclaims"):
            group = ""
        elif kind in ("jobs", "cronjobs"):
            group = "batch"
        elif kind in ("deployments", "statefulsets", "daemonsets"):
            group = "apps"
        elif kind in ("postgresql", "postgresqls.acid.zalan.do"):
            kind, group = "postgresqls", "acid.zalan.do"
        elif kind == "clusters.postgresql.cnpg.io":
            kind, group = "clusters", "postgresql.cnpg.io"
        else:
            continue
        resources.append(
            AccessRequest("get" if name else "list", kind, namespace, group, name)
        )
    return resources


class ContextError(ValueError):
    """Local configuration could not identify a target."""


class ClusterAccess:
    """Pin the current context and cache self reviews for one authenticated caller."""

    def __init__(self) -> None:
        chosen = os.environ.get("NRP_CONTEXT")
        prefix = ["--context", chosen] if chosen else []
        config = access_query([*prefix, "config", "view", "--minify", "-o", "json"])
        try:
            self.context = config["current-context"]
            binding = config["contexts"][0]["context"]
            server = config["clusters"][0]["cluster"]["server"]
            if not self.context or not server or (chosen and self.context != chosen):
                raise ValueError
            self.namespace = binding.get("namespace") or "default"
            self.context_id = access_digest(
                [self.context, server, binding.get("cluster"), binding.get("user")]
            )
        except (KeyError, IndexError, TypeError, AttributeError, ValueError):
            raise ContextError(
                "Cannot pin the Kubernetes context. Check the active kubeconfig."
            ) from None
        self.prefix = ["--context", self.context]
        identity = access_query([*self.prefix, "auth", "whoami", "-o", "json"])
        status = identity.get("status")
        info = status.get("userInfo") if isinstance(status, dict) else None
        self.principal = (
            access_digest([self.context_id, info])
            if isinstance(info, dict) and info.get("username")
            else None
        )
        self.local: dict[str, tuple[str, int, bool]] = {}

    def remember(self, key: str, decision: str, now: int) -> None:
        """Keep uncertain checks only in this process, briefly, to limit repeat probes."""

        saved = bool(self.principal and access_cache(key, now, decision))
        self.local[key] = (decision, now, saved)

    def key(self, request: AccessRequest) -> str:
        """Scope each result to the effective subject and exact API attributes."""

        return access_digest([self.principal, vars(request)])

    def check(self, request: AccessRequest, *, refresh: bool = False) -> str:
        """Submit a SelfSubjectAccessReview on a miss. Only a clear no is a denial."""

        now = int(time.time())
        key = self.key(request)
        if not refresh:
            old, stamp, saved = self.local.get(key, ("", 0, False))
            fresh = bool(old) and 0 <= now - stamp < ACCESS_TTL.get(old, 30)
            # Never revive a stale grant when the replacement could not be saved.
            if fresh and not saved:
                return old
            cached = access_cache(key, now) if self.principal else None
            if cached:
                return cached
            if fresh:
                return old
        body = {
            "apiVersion": "authorization.k8s.io/v1",
            "kind": "SelfSubjectAccessReview",
            "spec": {"resourceAttributes": vars(request)},
        }
        reply = access_query(
            [*self.prefix, "create", "--raw", REVIEW_URL, "-f", "-"], json.dumps(body)
        )
        status = reply.get("status")
        decision = "unknown"
        if (
            isinstance(status, dict)
            and not status.get("evaluationError")
            and "conditionalDecision" not in status
        ):
            if status.get("allowed") is True and not status.get("denied"):
                decision = "allowed"
            elif status.get("allowed") is False:
                decision = "denied"
        self.remember(key, decision, now)
        return decision

    def run(
        self,
        args: Sequence[str],
        namespace: str | None,
        body: str | None,
        request_timeout: int | None,
        timeout: float | None,
    ) -> subprocess.CompletedProcess[str]:
        """Send the original operation unless its exact access review refused it."""

        command = ["kubectl", *self.prefix]
        if request_timeout is not None:
            command.append(f"--request-timeout={request_timeout}s")
        if namespace:
            command += ["-n", namespace]
        prefix = command
        command = [*prefix, *args]
        requests = access_request(args, namespace or self.namespace, body)
        for request in requests:
            if self.check(request) == "denied":
                return subprocess.CompletedProcess(
                    command,
                    1,
                    "",
                    f"(Forbidden) Self review denied {request.verb} {request.resource}"
                    f" {request.subresource}. No operation sent. Recheck with --refresh.",
                )

        def send(cmd: list[str], data: str | None) -> subprocess.CompletedProcess[str]:
            return subprocess.run(
                cmd,
                input=data,
                timeout=timeout,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )

        def rejected(reason: str) -> subprocess.CompletedProcess[str]:
            return subprocess.CompletedProcess(
                command, 1, "", f"(Invalid) {reason}. No create sent."
            )

        if args[0] == "create":
            # Accept only the exact forms emitted by our operator tools.
            manual = (
                len(args) == 6
                and args[1] == "job"
                and re.fullmatch(r"[a-z0-9][a-z0-9.-]*", args[2])
                and re.fullmatch(r"--from=cronjob/[a-z0-9][a-z0-9.-]*", args[3])
                and list(args[4:]) == ["-o", "json"]
            )
            dry_only = "--dry-run=server" in args
            expected = [
                "create",
                *(["--dry-run=server"] if dry_only else []),
                "-f",
                "-",
                "-o",
                "json",
            ]
            if not manual and list(args) != expected:
                return rejected("Unsupported create arguments")
            # Freeze the server template before validation. Never re-read it for submission.
            try:
                if manual:
                    render = send([*command, "--dry-run=client", "--warnings-as-errors"], None)
                    if preview_failed(render.returncode, render.stderr):
                        self.learn(requests, render.stderr)
                        return rejected("CronJob rendering failed")
                    body = render.stdout
                    command = [*prefix, "create", "-f", "-", "-o", "json"]
                doc = json.loads(body or "")
                report = manifest_report(doc)
                if report.blocks:
                    return rejected(". ".join(report.blocks))
                if (
                    doc.get("kind") not in CREATE_VERSIONS
                    or doc.get("apiVersion") != CREATE_VERSIONS[doc["kind"]]
                ):
                    return rejected("Unexpected create kind or API group")
                meta = doc.get("metadata") or {}
                if manual and (doc["kind"] != "Job" or meta.get("name") != args[2]):
                    return rejected("Rendered Job differs from the approved target")
                if meta.get("namespace") not in (
                    None,
                    namespace or self.namespace,
                ):
                    return rejected("Manifest namespace differs from the reviewed namespace")
                if manual and job_fingerprint(doc) != os.environ.get(
                    "NRP_REVIEWED_JOB_SHA256"
                ):
                    return rejected(
                        "Set NRP_REVIEWED_JOB_SHA256 to the reviewed preflight digest"
                    )
                for warning in report.warnings:
                    print(f"NRP advisory: {warning}", file=sys.stderr)
                dry_command = [*command, "--warnings-as-errors"]
                dry_only = "--dry-run=server" in command
                if not dry_only:
                    dry_command.append("--dry-run=server")
                dry = send(dry_command, body)
                if preview_failed(dry.returncode, dry.stderr):
                    self.learn(requests, dry.stderr)
                    return rejected(
                        "Server dry run failed or warned. Review admission before retrying"
                    )
                if dry_only:
                    return dry
            except (ValueError, AttributeError, OSError, subprocess.TimeoutExpired):
                return rejected("Could not validate the rendered manifest")
        result = send(command, body)
        if result.returncode and args[0] != "exec":
            self.learn(requests, result.stderr)
        return result

    def learn(self, requests: Sequence[AccessRequest], stderr: str) -> None:
        """Invalidate stale grants only on a matching server authorization refusal."""

        for request in requests:
            resource = request.resource + (
                "/" + request.subresource if request.subresource else ""
            )
            # Do not treat admissions, quotas or output of a remote shell as RBAC evidence.
            if any(
                line.startswith("Error from server (Forbidden):")
                and (
                    f' cannot {request.verb} resource "{resource}" '
                    f'in API group "{request.group}"'
                )
                in line
                and (
                    not request.namespace or f'in the namespace "{request.namespace}"' in line
                )
                and (not request.name or f'"{request.name}" is forbidden:' in line)
                and "admission webhook" not in line
                for line in stderr.splitlines()
            ):
                self.remember(self.key(request), "denied", int(time.time()))


@lru_cache(maxsize=1)
def operator_access() -> ClusterAccess:
    """Return the process context. Offline help and review never call this function."""

    return ClusterAccess()


def access_main(argv: Sequence[str] | None = None) -> int:
    """Check one operation without performing it. Print no credentials or subject details."""

    parser = argparse.ArgumentParser(
        description="Check a Kubernetes operation for the current caller."
    )
    parser.add_argument("verb")
    parser.add_argument("resource", help="plural resource name without group")
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument("-n", "--namespace")
    scope.add_argument("--cluster-scoped", action="store_true")
    parser.add_argument("--group", default="")
    parser.add_argument("--subresource", default="")
    parser.add_argument("--name", default="")
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args(argv)
    try:
        client = ClusterAccess()
    except ValueError as error:
        parser.error(str(error))
    req = AccessRequest(
        args.verb, args.resource, args.namespace or "", args.group, args.name, args.subresource
    )
    answer = client.check(req, refresh=args.refresh)
    print(
        json.dumps(
            {
                "decision": answer,
                "context_id": client.context_id,
                "persistent_identity": bool(client.principal),
            }
        )
    )
    return {"allowed": 0, "denied": 1, "unknown": 2}[answer]


if __name__ == "__main__":
    raise SystemExit(access_main())
