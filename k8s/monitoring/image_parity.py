"""Compare the images of our live workloads with the images that our repos name.

This is step 3 of the plan in ``tmp/tasks/k8s/version-audit-1222/README.md``. A live image
that differs from the repo is a rollout that we have not done, or a change that we did not
make. A live workload with no repo manifest has no reviewed source. The report lists both:

- ``image``: a container whose live image differs from each repo manifest of its workload.
  The finding names the repo file that differs least.
- ``unmanaged``: a live Deployment, StatefulSet, or CronJob with no repo manifest. A workload
  of a Helm release or of the Spilo operator has another source, so the report counts it
  under its manager and gives no finding. So does a workload that a script renders at install
  time, when the ``rendered`` list of the config names the script.

The ``index`` command reads the tracked manifests of one or more checkouts, such as this repo
and our ``mcp`` repo, and prints each workload of our namespaces with the image of each
container. A manifest without an image still counts as a repo manifest. A patch file has no
kind or name, so a ``# parity-source: KIND NAMESPACE/NAME`` comment in the file names the
workload that it patches. A placeholder image, such as ``__SPLAT_COMMENTS_IMAGE__``, is filled
in at apply time, so the report does not compare it.

The ``report`` command reads the live workloads through the Kubernetes API, or from
``kubectl get -o json`` files, and compares them with an index. With ``--clone`` it builds the
index from the newest commit of each public repo, so the weekly CronJob needs no checkout and
never reads an old index. Like the admin change watch, it prints JSON and exits 1 when a
finding has no acknowledgement in the config, an acknowledgement expired, or a read failed.
"""

from __future__ import annotations

import argparse
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping
from datetime import date
import gzip
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tempfile
from typing import Any
from urllib.parse import urlparse

from k8s.monitoring.admin_change_watch import (
    NAMESPACES,
    WORKLOAD_KINDS,
    Lister,
    object_label,
    api_lister,
    settle,
)

ROOT = Path(__file__).resolve().parents[2]
# Tracked paths that hold records, test data, or archived copies, not applied manifests.
SKIPPED_PREFIXES = ("tmp/", "tests/")
SKIPPED_PART = "archive"
PLACEHOLDER = re.compile(r"^__[A-Z0-9_]+__$")
PARITY_SOURCE = re.compile(
    r"^# parity-source: (?P<kind>\w+) (?P<namespace>[a-z0-9-]+)/(?P<name>[a-z0-9.-]+)\s*$",
    re.M,
)

Key = tuple[str, str, str]


def container_images(item: Mapping[str, Any]) -> dict[str, str]:
    """Return the image of each init container and container of a workload.

    A CronJob keeps its Pod template under ``spec.jobTemplate``. The items of an API list and
    a patch file carry no kind, so the path of the template tells a CronJob apart.

    Args:
        item: A Deployment, StatefulSet, or CronJob, or a patch file of one.

    Returns:
        The image of each named container that has one.
    """
    spec = item.get("spec") or {}
    if "jobTemplate" in spec:
        spec = (spec["jobTemplate"] or {}).get("spec") or {}
    pod = (spec.get("template") or {}).get("spec") or {}
    images = {}
    for field in ("initContainers", "containers"):
        for container in pod.get(field) or []:
            if container.get("image"):
                images[container["name"]] = container["image"]
    return images


def manager(item: Mapping[str, Any]) -> str | None:
    """Return the Helm release or Spilo cluster that manages a workload, if one does."""
    metadata = item.get("metadata") or {}
    labels = metadata.get("labels") or {}
    annotations = metadata.get("annotations") or {}
    if "Helm" in (labels.get("app.kubernetes.io/managed-by"), labels.get("heritage")):
        release = annotations.get("meta.helm.sh/release-name") or labels.get("release")
        return f"Helm release {release}"
    if labels.get("application") == "spilo":
        return f"Spilo cluster {labels.get('cluster-name')}"
    return None


def _differences(repo: Mapping[str, str], live: Mapping[str, str]) -> list[str]:
    """Return one line for each container whose live image differs from the repo image."""
    lines = []
    for name in sorted(set(repo) | set(live)):
        wanted = repo.get(name)
        if wanted is not None and PLACEHOLDER.match(wanted):
            continue
        if wanted != live.get(name):
            lines.append(f"{name}: live {live.get(name, 'none')}, repo {wanted or 'none'}")
    return lines


def parity_findings(
    index: Iterable[Mapping[str, Any]],
    live: Mapping[Key, Mapping[str, Any]],
    rendered: Iterable[Mapping[str, str]] = (),
) -> tuple[list[dict[str, str]], dict[str, int]]:
    """Compare each live workload with the repo manifests of the same kind and name.

    Args:
        index: The repo workloads, as :func:`build_index` lists them.
        live: The live object of each kind, namespace, and name.
        rendered: The ``object`` label and the ``source`` script of each workload that a
            script renders at install time.

    Returns:
        The ``image`` and ``unmanaged`` findings, and the number of live workloads of each
        Helm release, Spilo cluster, or rendering script.
    """
    scripts = {entry["object"]: entry["source"] for entry in rendered}
    repo: dict[Key, list[Mapping[str, Any]]] = {}
    for entry in index:
        repo.setdefault((entry["kind"], entry["namespace"], entry["name"]), []).append(entry)
    findings: list[dict[str, str]] = []
    managed: Counter[str] = Counter()
    for key in sorted(live):
        item = live[key]
        entries = repo.get(key)
        if not entries:
            owner = manager(item)
            if owner is None and object_label(*key) in scripts:
                owner = f"Rendered by {scripts[object_label(*key)]}"
            if owner:
                managed[owner] += 1
            else:
                findings.append(
                    {
                        "check": "unmanaged",
                        "object": object_label(*key),
                        "detail": "no repo manifest",
                    }
                )
            continue
        compared = [entry for entry in entries if entry["images"]]
        if not compared:
            continue
        images = container_images(item)
        closest = min(compared, key=lambda entry: len(_differences(entry["images"], images)))
        for line in _differences(closest["images"], images):
            findings.append(
                {
                    "check": "image",
                    "object": object_label(*key),
                    "detail": line,
                    "file": closest["file"],
                }
            )
    return findings, dict(sorted(managed.items()))


def _documents(text: str) -> Iterator[dict[str, Any]]:
    """Yield each object of a manifest text, with the items of a ``List``."""
    import yaml

    for document in yaml.safe_load_all(text):
        if not isinstance(document, dict):
            continue
        if document.get("kind") == "List":
            yield from (item for item in document.get("items") or [] if isinstance(item, dict))
        else:
            yield document


def _manifest_paths(root: Path) -> list[str]:
    """Return the tracked YAML files of a checkout that can hold applied manifests."""
    listed = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-z", "--", "*.yaml", "*.yml"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    paths = []
    for path in listed.split("\0"):
        if not path or path.startswith(SKIPPED_PREFIXES):
            continue
        if SKIPPED_PART in PurePosixPath(path).parts:
            continue
        paths.append(path)
    return paths


def index_entries(root: Path) -> list[dict[str, Any]]:
    """Return each workload of our namespaces in the tracked manifests of one checkout.

    Args:
        root: Checkout to read. Its folder name prefixes each file, such as ``mcp:``.

    Returns:
        Kind, namespace, name, file, and container images of each workload document, and of
        the first patch document of a file with a ``parity-source`` comment. A file that is
        not YAML, such as a Helm template, gives no entry.
    """
    import yaml

    entries = []
    for path in _manifest_paths(root):
        try:
            text = (root / path).read_text()
            items = list(_documents(text))
        except (OSError, UnicodeDecodeError, yaml.YAMLError):
            continue
        marker = PARITY_SOURCE.search(text)
        patches = [item for item in items if "kind" not in item]
        if marker and patches:
            entries.append(
                {
                    "kind": marker["kind"],
                    "namespace": marker["namespace"],
                    "name": marker["name"],
                    "file": f"{root.resolve().name}:{path}",
                    "images": container_images(patches[0]),
                }
            )
        for item in items:
            metadata = item.get("metadata") or {}
            namespace = metadata.get("namespace")
            if item.get("kind") not in WORKLOAD_KINDS or namespace not in NAMESPACES:
                continue
            entries.append(
                {
                    "kind": item["kind"],
                    "namespace": namespace,
                    "name": metadata.get("name", ""),
                    "file": f"{root.resolve().name}:{path}",
                    "images": container_images(item),
                }
            )
    return entries


def build_index(roots: Iterable[Path]) -> dict[str, Any]:
    """Return the repo index of each checkout, with the commit that each one read."""
    sources = {}
    workloads = []
    for root in roots:
        sources[root.resolve().name] = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        workloads += index_entries(root)
    order = ("kind", "namespace", "name", "file")
    workloads.sort(key=lambda entry: tuple(entry[field] for field in order))
    return {"sources": sources, "workloads": workloads}


def clone(url: str, parent: Path) -> Path:
    """Check out the YAML files of the newest commit of a public repo.

    A partial clone of depth 1 fetches only the blobs that the sparse checkout needs, about
    8 MB for this repo instead of its whole history.

    Args:
        url: Clone URL. Its last path part, without ``.git``, names the checkout.
        parent: Folder that holds the checkout.

    Returns:
        The checkout.

    Raises:
        subprocess.CalledProcessError: If a git command fails.
    """
    root = parent / PurePosixPath(urlparse(url).path).name.removesuffix(".git")
    for command in (
        ["clone", "-q", "--depth", "1", "--filter=blob:none", "--no-checkout", url, str(root)],
        ["-C", str(root), "sparse-checkout", "set", "--no-cone", "*.yaml", "*.yml"],
        ["-C", str(root), "checkout", "-q"],
    ):
        subprocess.run(["git", *command], check=True, capture_output=True, text=True)
    return root


def report(
    config: Mapping[str, Any],
    index: Mapping[str, Any],
    list_items: Lister,
    today: date,
) -> dict[str, Any]:
    """Read the live workloads of both namespaces and compare them with the repo index.

    Args:
        config: ``acknowledged`` findings of the report, and the ``rendered`` workloads.
        index: The repo index, as :func:`build_index` returns it.
        list_items: Returns the listed objects of one kind in one namespace. It raises
            ``OSError``, ``RuntimeError``, or ``ValueError`` when the read fails.
        today: Date of the run, for the review dates of the acknowledgements.

    Returns:
        The ``open``, ``acknowledged``, and ``expired`` findings, the read ``errors``, the
        workloads of each ``managed`` source, and the ``sources`` of the index.
    """
    live: dict[Key, Mapping[str, Any]] = {}
    errors = []
    for namespace in NAMESPACES:
        for kind in sorted(WORKLOAD_KINDS):
            try:
                items = list_items(kind, namespace)
            except (OSError, RuntimeError, ValueError) as error:
                errors.append(f"{kind} {namespace}: {type(error).__name__}: {error}")
                continue
            for item in items:
                live[(kind, namespace, (item.get("metadata") or {}).get("name", ""))] = item
    workloads = index.get("workloads", [])
    findings, managed = parity_findings(workloads, live, config.get("rendered", []))
    result = settle(findings, config.get("acknowledged", []), today)
    return result | {
        "errors": errors,
        "checked": {"live": len(live), "index": len(workloads)},
        "managed": managed,
        "sources": index.get("sources", {}),
    }


def _read_json(path: Path) -> Any:
    """Read a JSON file, or a gzip file of JSON when its name ends in ``.gz``."""
    if path.suffix == ".gz":
        with gzip.open(path, "rt") as handle:
            return json.load(handle)
    return json.loads(path.read_text())


def file_lister(paths: Iterable[Path]) -> Lister:
    """Return a lister over the items of ``kubectl get -o json`` files."""
    found: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for path in paths:
        for item in _read_json(path).get("items", []):
            namespace = (item.get("metadata") or {}).get("namespace", "")
            found.setdefault((item.get("kind", ""), namespace), []).append(item)
    return lambda kind, namespace: found.get((kind, namespace), [])


def main(argv: list[str] | None = None, list_items: Lister | None = None) -> int:
    """Print the repo index, or compare the live workloads with an index."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    index = commands.add_parser("index", help="Print the repo index of our workloads")
    index.add_argument(
        "--repo", type=Path, action="append", help="Checkout to read; default: this repo"
    )
    run = commands.add_parser("report", help="Compare the live workloads with an index")
    run.add_argument("--config", type=Path, required=True)
    source = run.add_mutually_exclusive_group(required=True)
    source.add_argument("--index", type=Path, help="Index that the index command printed")
    source.add_argument(
        "--clone", action="append", metavar="URL", help="Public repo to clone and index"
    )
    run.add_argument(
        "--live", type=Path, action="append", help="kubectl get -o json file; default: the API"
    )
    args = parser.parse_args(argv)
    if args.command == "index":
        print(json.dumps(build_index(args.repo or [ROOT]), indent=1))
        return 0
    if list_items is None and args.live:
        list_items = file_lister(args.live)
    if list_items is None:
        from k8s.runtime.k8s_service_account import KubernetesServiceAccountClient

        list_items = api_lister(KubernetesServiceAccountClient.from_environment())
    if args.index:
        repo_index = _read_json(args.index)
    else:
        with tempfile.TemporaryDirectory() as parent:
            try:
                repo_index = build_index([clone(url, Path(parent)) for url in args.clone])
            except subprocess.CalledProcessError as error:
                print(json.dumps({"errors": [f"git: {error.stderr.strip()}"]}, indent=2))
                return 1
    result = report(_read_json(args.config), repo_index, list_items, date.today())
    print(json.dumps(result, indent=2))
    return int(bool(result["open"] or result["expired"] or result["errors"]))


if __name__ == "__main__":
    sys.exit(main())
