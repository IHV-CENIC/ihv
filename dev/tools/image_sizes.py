"""Keep the compressed size of each image that our tracked files pin in the size file.

``k8s/config/image-sizes.json`` gives ``k8s.images.pull_budget`` the size of each repository,
so the pull budget of an image follows its size.

- ``python3 -m dev.tools.image_sizes update`` reads the manifest of each image reference that
  ``dev.tools.image_pins`` finds, by digest, or by tag when the reference has no digest or its
  registry no longer has the digest, with an anonymous token. It keeps the largest
  linux/amd64 size of each repository: its layers and its config. It drops each repository
  that no tracked file names, and keeps the old size of a repository that a registry does not
  answer for.
- ``python3 -m dev.tools.image_sizes check`` reads no registry. It exits 1 and names each
  repository without a size, and each size of a repository that no tracked file names.

Run ``update`` after a new image, or in the weekly dependency audit. A new build of one of our
images keeps the size of its repository until then.
"""

from __future__ import annotations

import argparse
from collections.abc import Iterable, Mapping, Sequence
import json
from dataclasses import replace
from pathlib import Path
import sys
from typing import Any

from dev.tools.dependency_audit import Fetch, http_fetch, registry_path, registry_token
from dev.tools.image_pins import REPOSITORY_ROOT, Reference, references
from k8s.images.pull_budget import SIZES_PATH, repository

DESCRIPTION = (
    "Compressed linux/amd64 size in bytes of each image repository that our tracked files "
    "pin: its layers and its config, the largest of its pinned references. "
    "python3 -m dev.tools.image_sizes update writes it; k8s.images.pull_budget reads it."
)
ACCEPT = ", ".join(
    (
        "application/vnd.oci.image.index.v1+json",
        "application/vnd.docker.distribution.manifest.list.v2+json",
        "application/vnd.oci.image.manifest.v1+json",
        "application/vnd.docker.distribution.manifest.v2+json",
    )
)


def _manifest(fetch: Fetch, url: str, headers: dict[str, str], path: str) -> Any:
    """Return one manifest, and put a token in ``headers`` when the registry asks for one.

    Raises:
        LookupError: If the registry refuses the manifest.
    """
    response = fetch(url, headers, None)
    if response.status == 401 and "Authorization" not in headers:
        challenge = response.headers.get("www-authenticate", "")
        headers["Authorization"] = f"Bearer {registry_token(fetch, challenge, path)}"
        response = fetch(url, headers, None)
    if response.status != 200:
        raise LookupError(f"{url} gave HTTP {response.status}")
    return response.json()


def image_size(reference: Reference, fetch: Fetch = http_fetch) -> int:
    """Return the compressed linux/amd64 size of one reference: its layers and its config.

    Raises:
        LookupError: If the registry refuses it, or an index has no linux/amd64 image.
    """
    host, path = registry_path(reference.name)
    base = f"https://{host}/v2/{path}/manifests/"
    headers = {"Accept": ACCEPT}
    manifest = _manifest(
        fetch, base + (reference.digest or reference.tag or "latest"), headers, path
    )
    if "manifests" in manifest:
        platforms = [
            item
            for item in manifest["manifests"]
            if (item.get("platform") or {}).get("os") == "linux"
            and (item.get("platform") or {}).get("architecture") == "amd64"
        ]
        if not platforms:
            raise LookupError(f"{reference.text} has no linux/amd64 image")
        manifest = _manifest(fetch, base + platforms[0]["digest"], headers, path)
    return int(manifest["config"]["size"]) + sum(
        int(layer["size"]) for layer in manifest["layers"]
    )


def pinned(refs: Iterable[Reference]) -> dict[str, list[Reference]]:
    """Return the distinct references of each repository, by the repository's short name.

    A Compose file names images that we build on a host, and no cluster pulls them.
    """
    found: dict[str, dict[str, Reference]] = {}
    for ref in refs:
        if Path(ref.path).name.startswith(("docker-compose", "compose.")):
            continue
        key = ref.digest or ref.tag or "latest"
        found.setdefault(ref.name, {}).setdefault(key, ref)
    return {name: list(by_key.values()) for name, by_key in sorted(found.items())}


def read_sizes(path: Path = SIZES_PATH) -> dict[str, int]:
    """Return the sizes of the size file, or an empty table when it is missing."""
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    return {str(name): int(size) for name, size in document.get("images", {}).items()}


def write_sizes(sizes: Mapping[str, int], path: Path = SIZES_PATH) -> None:
    """Write the size file, with the repositories in order."""
    document = {"description": DESCRIPTION, "images": dict(sorted(sizes.items()))}
    path.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")


def update(
    refs: Sequence[Reference], old: Mapping[str, int], fetch: Fetch = http_fetch
) -> tuple[dict[str, int], list[str]]:
    """Return the new sizes and one line for each reference that a registry refused."""
    sizes: dict[str, int] = {}
    errors: list[str] = []
    for name, group in pinned(refs).items():
        found: list[int] = []
        for ref in group:
            try:
                found.append(image_size(ref, fetch))
            except (LookupError, OSError, KeyError, ValueError) as error:
                errors.append(f"{ref.text} ({ref.path}:{ref.line}): {error}")
                if ref.digest and ref.tag:
                    try:
                        found.append(image_size(replace(ref, digest=""), fetch))
                    except (LookupError, OSError, KeyError, ValueError):
                        pass
        if found:
            sizes[name] = max(found)
        elif name in old:
            sizes[name] = old[name]
    return sizes, errors


def check(refs: Sequence[Reference], sizes: Mapping[str, int]) -> list[str]:
    """Return one line for each repository without a size, and each size that no file uses."""
    names = set(pinned(refs))
    lines = [f"no size: {name}" for name in sorted(names - sizes.keys())]
    lines += [f"unused size: {name}" for name in sorted(sizes.keys() - names)]
    return lines


def main(argv: Sequence[str] | None = None) -> int:
    """Run ``update`` or ``check`` and return the exit status."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("action", choices=("update", "check"))
    args = parser.parse_args(argv)
    refs = references(REPOSITORY_ROOT)
    mismatched = sorted({ref.text for ref in refs if repository(ref.text) != ref.name})
    if mismatched:
        print("pull_budget.repository differs from image_pins for:", *mismatched, sep="\n  ")
        return 1
    if args.action == "check":
        lines = check(refs, read_sizes())
        print("\n".join(lines) or "each pinned repository has a size")
        return 1 if lines else 0
    sizes, errors = update(refs, read_sizes())
    write_sizes(sizes)
    print(f"wrote {len(sizes)} sizes to {SIZES_PATH.relative_to(REPOSITORY_ROOT)}")
    for line in errors:
        print(f"refused: {line}", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
