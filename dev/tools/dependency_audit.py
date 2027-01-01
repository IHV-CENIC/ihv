"""Audit our dependencies against their newest stable releases and known vulnerabilities.

Our rule of December 22: each dependency stays on its newest stable release, unless a hold in
``dev/config/version-holds.json`` gives a reason and a review date. A weekly GitLab pipeline
schedule runs ``python3 -m dev.tools.dependency_audit``. It reports these kinds of findings:

- ``image``: a third-party image tag in our deploy files, as ``dev.tools.image_pins`` reads
  them, whose registry has a newer tag of the same variant. A variant is the tag with each
  number and each Debian codename left out, so ``3.14.7-slim-trixie`` and
  ``3.15.2-slim-trixie`` are one variant, and ``3.16.0a2-slim-trixie`` is another one. The
  config can name the stable line of an image, such as the even minor line of nginx.
- ``image-major``: the same, for a newer tag whose first number differs, such as PostgreSQL 19
  for our 16.9. A hold on a major line still lets the audit report each update in our line.
- ``image-source``: an image name that the config lists as moved, or an image whose newest tag
  lags the upstream image that it follows. The unprivileged nginx copy on Docker Hub stopped at
  1.30.6 when its project moved to ``ghcr.io``, so it lagged nginx 1.30.9.
- ``pypi``: a requirement whose ``==`` pin or upper bound leaves out the newest stable PyPI
  release. The audit reads each tracked ``.txt`` file with ``requirements`` in its name, such
  as ``postgis-archive-requirements.txt``, and each versioned requirement of a ``pip install``
  command in a tracked Dockerfile, such as ``"rasterio==1.5.2"``.
- ``npm``: a direct dependency of a ``package.json`` whose locked version is behind the
  ``latest`` tag of the npm registry.
- ``vulnerability``: an installed Python distribution, a ``==`` pin, or an npm lock entry with
  a known vulnerability in OSV. OSV collects the PyPA and GitHub advisories that ``pip-audit``
  and ``npm audit`` read.
- ``exiftool``: the ExifTool pin of ``dev/install/install_exiftool.sh`` is behind CPAN.

A hold covers each finding with its kind and name, and only the one current version when the
hold names a version. An expired hold covers nothing and fails the audit, so each hold gets a
new review. A hold that covers nothing is a note. The command prints the result, writes a JSON
report with ``--report``, and exits 1 when a finding has no hold, a hold expired, or a lookup
failed.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from datetime import date
from importlib.metadata import distributions
import json
from pathlib import Path
import re
import shlex
import subprocess
import time
from typing import Any, TypeVar
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urljoin
from urllib.request import Request, urlopen

from packaging.requirements import InvalidRequirement, Requirement
from packaging.specifiers import SpecifierSet
from packaging.utils import canonicalize_name
from packaging.version import InvalidVersion, Version

from dev.tools import check_exiftool_pin, image_pins


REPOSITORY_ROOT = image_pins.REPOSITORY_ROOT
CONFIG = REPOSITORY_ROOT / "dev/config/version-holds.json"
KINDS = ("image", "image-major", "image-source", "pypi", "npm", "vulnerability", "exiftool")
DOCKER_HUB = "registry-1.docker.io"
PYPI_URL = "https://pypi.org/pypi/{name}/json"
NPM_URL = "https://registry.npmjs.org/{name}"
NPM_ABBREVIATED = "application/vnd.npm.install-v1+json"
OSV_BATCH_URL = "https://api.osv.dev/v1/querybatch"
OSV_BATCH_SIZE = 1000
USER_AGENT = "dependency-audit"
MAX_RESPONSE_BYTES = 64 * 1024 * 1024
MAX_TAG_PAGES = 200
LOOKUP_WORKERS = 8
RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})

T = TypeVar("T")

# A stable line keeps the tags whose numbers pass its test.
STABLE_LINES: dict[str, Callable[[tuple[int, ...]], bool]] = {
    "even-major": lambda numbers: len(numbers) > 0 and numbers[0] % 2 == 0,
    "even-minor": lambda numbers: len(numbers) > 1 and numbers[1] % 2 == 0,
    "ubuntu-lts": lambda numbers: len(numbers) > 1 and numbers[0] % 2 == 0 and numbers[1] == 4,
}

_TAG_PART = re.compile(r"\d+|[A-Za-z]+")
_VERSION_CORE = re.compile(r"\d+(?:\.\d+)*")
_CHALLENGE_PARAMETER = re.compile(r'(\w+)="([^"]*)"')
_NEXT_LINK = re.compile(r'<([^>]+)>\s*;\s*rel="?next"?')
_SEMVER = re.compile(r"v?(\d+)\.(\d+)\.(\d+)(-[0-9A-Za-z.-]+)?(\+[0-9A-Za-z.-]+)?")


@dataclass(frozen=True)
class Response:
    """One HTTP response, with lower-case header names."""

    status: int
    headers: Mapping[str, str]
    body: bytes

    def json(self) -> Any:
        """Return the body as JSON."""
        return json.loads(self.body)


Fetch = Callable[[str, Mapping[str, str], bytes | None], Response]


@dataclass(frozen=True)
class Finding:
    """One dependency that is behind, moved, or vulnerable.

    Attributes:
        kind: One of ``KINDS``.
        name: Image name, package name, or ``ecosystem:package`` for a vulnerability.
        current: The version that we use, or the requirement text for ``pypi``.
        latest: The newer version, or empty for a vulnerability.
        where: Files or environments that use the version.
        detail: Advisory IDs or a short cause.
    """

    kind: str
    name: str
    current: str
    latest: str
    where: tuple[str, ...]
    detail: str = ""


@dataclass(frozen=True)
class Hold:
    """One reason to stay on a version until a review date."""

    kind: str
    name: str
    reason: str
    review: date
    version: str = ""

    def covers(self, finding: Finding) -> bool:
        """Return whether this hold matches the kind, name, and version of a finding."""
        return (
            self.kind == finding.kind
            and self.name == finding.name
            and (not self.version or self.version == finding.current)
        )


@dataclass(frozen=True)
class ImageRule:
    """Config of one image: its stable line, the image it follows, and why."""

    stable: str = ""
    follows: str = ""
    reason: str = ""


@dataclass(frozen=True)
class Config:
    """The parsed ``version-holds.json``."""

    images: Mapping[str, ImageRule]
    moved: Mapping[str, str]
    ignored_images: Mapping[str, str]
    codenames: Mapping[str, int]
    holds: tuple[Hold, ...]


@dataclass(frozen=True)
class Result:
    """Findings sorted by their holds."""

    open: tuple[Finding, ...]
    held: tuple[tuple[Finding, Hold], ...]
    expired: tuple[Hold, ...]
    unused: tuple[Hold, ...]
    errors: tuple[str, ...]

    @property
    def failed(self) -> bool:
        """Return whether a finding has no hold, a hold expired, or a lookup failed."""
        return bool(self.open or self.expired or self.errors)


def _text(mapping: Mapping[str, Any], key: str, where: str) -> str:
    value = mapping.get(key, "")
    if not isinstance(value, str):
        raise ValueError(f"{where}: {key} must be a string")
    return value


def load_config(text: str) -> Config:
    """Parse ``version-holds.json``.

    Raises:
        ValueError: If a hold has an unknown kind, no reason, or no ISO review date, or an
            image names an unknown stable line.
    """
    data = json.loads(text)
    images: dict[str, ImageRule] = {}
    for name, rule in data.get("images", {}).items():
        stable = _text(rule, "stable", name)
        if stable and stable not in STABLE_LINES:
            raise ValueError(f"{name}: unknown stable line {stable}")
        images[name] = ImageRule(
            stable, _text(rule, "follows", name), _text(rule, "reason", name)
        )
    holds = []
    for index, hold in enumerate(data.get("holds", [])):
        where = f"hold {index + 1}"
        kind, name, reason = (_text(hold, key, where) for key in ("kind", "name", "reason"))
        if kind not in KINDS or not name or not reason:
            raise ValueError(
                f"{where}: needs a kind of {', '.join(KINDS)}, a name, and a reason"
            )
        review = date.fromisoformat(_text(hold, "review", where))
        holds.append(Hold(kind, name, reason, review, _text(hold, "version", where)))
    return Config(
        images,
        dict(data.get("moved", {})),
        dict(data.get("ignored_images", {})),
        {word: int(order) for word, order in data.get("codenames", {}).items()},
        tuple(holds),
    )


def http_fetch(url: str, headers: Mapping[str, str], data: bytes | None = None) -> Response:
    """Return one HTTPS response, with three tries for a network fault or a busy server."""
    request = Request(url, data=data, headers={"User-Agent": USER_AGENT, **headers})
    for attempt in range(3):
        try:
            with urlopen(request, timeout=60) as response:
                return Response(
                    response.status,
                    {key.lower(): value for key, value in response.headers.items()},
                    response.read(MAX_RESPONSE_BYTES),
                )
        except HTTPError as error:
            if error.code not in RETRY_STATUSES or attempt == 2:
                return Response(
                    error.code,
                    {key.lower(): value for key, value in error.headers.items()},
                    error.read(MAX_RESPONSE_BYTES),
                )
        except (URLError, TimeoutError, ConnectionError):
            if attempt == 2:
                raise
        time.sleep(2 ** (attempt + 1))
    raise AssertionError("unreachable")


def get_json(fetch: Fetch, url: str, headers: Mapping[str, str] | None = None) -> Any:
    """Return the JSON body of a GET.

    Raises:
        LookupError: If the status is not 200.
    """
    response = fetch(url, headers or {}, None)
    if response.status != 200:
        raise LookupError(f"{url} gave HTTP {response.status}")
    return response.json()


def registry_path(name: str) -> tuple[str, str]:
    """Return the registry host and the repository path of an image name."""
    first, _, rest = name.partition("/")
    if rest and ("." in first or ":" in first or first == "localhost"):
        host, repository = first, rest
    else:
        host, repository = "docker.io", name
    if host in {"docker.io", "index.docker.io"}:
        host = DOCKER_HUB
        if "/" not in repository:
            repository = f"library/{repository}"
    return host, repository


def registry_token(fetch: Fetch, challenge: str, repository: str) -> str:
    """Return an anonymous pull token for ``repository`` from a registry's Bearer challenge.

    Raises:
        LookupError: If the challenge is not a Bearer challenge or the realm gives no token.
    """
    parameters = dict(_CHALLENGE_PARAMETER.findall(challenge))
    realm = parameters.get("realm", "")
    if not challenge.lower().startswith("bearer ") or not realm:
        raise LookupError(f"unsupported registry challenge: {challenge or 'none'}")
    query = {"scope": f"repository:{repository}:pull"}
    if "service" in parameters:
        query["service"] = parameters["service"]
    body = get_json(fetch, f"{realm}?{urlencode(query)}")
    token = body.get("token") or body.get("access_token")
    if not token:
        raise LookupError(f"{realm} gave no token")
    return str(token)


def list_tags(name: str, fetch: Fetch) -> list[str]:
    """Return every tag of an image, with an anonymous token when the registry asks for one.

    Raises:
        LookupError: If the registry refuses the list or pages without end.
    """
    host, repository = registry_path(name)
    url = f"https://{host}/v2/{repository}/tags/list?n=1000"
    headers: dict[str, str] = {}
    tags: list[str] = []
    for _ in range(MAX_TAG_PAGES):
        response = fetch(url, headers, None)
        if response.status == 401 and not headers:
            challenge = response.headers.get("www-authenticate", "")
            headers = {
                "Authorization": f"Bearer {registry_token(fetch, challenge, repository)}"
            }
            continue
        if response.status != 200:
            raise LookupError(f"tag list gave HTTP {response.status}")
        tags.extend(response.json().get("tags") or [])
        link = _NEXT_LINK.search(response.headers.get("link", ""))
        if link is None:
            return tags
        url = urljoin(url, link[1])
    raise LookupError(f"tag list has more than {MAX_TAG_PAGES} pages")


def variant(tag: str, codenames: Mapping[str, int]) -> tuple[str, tuple[int, ...]]:
    """Return the shape of a tag and its numbers.

    Each number becomes ``#`` and each Debian codename becomes ``@`` with its release number,
    so ``3.14.7-slim-trixie`` gives ``#.#.#-slim-@`` and ``(3, 14, 7, 13)``.
    """
    numbers: list[int] = []

    def part(match: re.Match[str]) -> str:
        text = match[0]
        if text.isdigit():
            numbers.append(int(text))
            return "#"
        if text in codenames:
            numbers.append(codenames[text])
            return "@"
        return text

    return _TAG_PART.sub(part, tag), tuple(numbers)


def _stable(rule: ImageRule | None) -> Callable[[tuple[int, ...]], bool]:
    if rule is None or not rule.stable:
        return lambda numbers: True
    return STABLE_LINES[rule.stable]


def newest_tag(
    current: str,
    tags: Iterable[str],
    codenames: Mapping[str, int],
    rule: ImageRule | None,
    same_major: bool = False,
) -> str | None:
    """Return the newest tag of the variant of ``current`` on its stable line.

    With ``same_major``, the tag must also keep the first number of ``current``. Returns
    ``None`` when ``current`` is the newest or has no number to compare.
    """
    shape, numbers = variant(current, codenames)
    if not numbers:
        return None
    stable = _stable(rule)
    best, best_numbers = None, numbers
    for tag in tags:
        tag_shape, tag_numbers = variant(tag, codenames)
        if (
            tag_shape == shape
            and tag_numbers > best_numbers
            and stable(tag_numbers)
            and (not same_major or tag_numbers[0] == numbers[0])
        ):
            best, best_numbers = tag, tag_numbers
    return best


def _core(tag: str) -> tuple[int, ...]:
    match = _VERSION_CORE.match(tag)
    return tuple(int(part) for part in match[0].split(".")) if match else ()


def newest_core(tags: Iterable[str], length: int, rule: ImageRule | None) -> tuple[int, ...]:
    """Return the highest leading version with ``length`` numbers among tags on the line."""
    stable = _stable(rule)
    cores = {_core(tag) for tag in tags}
    return max((core for core in cores if len(core) == length and stable(core)), default=())


def _lookup(
    names: Iterable[str], look: Callable[[str], T], errors: list[str], label: str
) -> dict[str, T]:
    found: dict[str, T] = {}
    with ThreadPoolExecutor(max_workers=LOOKUP_WORKERS) as pool:
        futures = {name: pool.submit(look, name) for name in sorted(set(names))}
    for name, future in futures.items():
        try:
            found[name] = future.result()
        except (LookupError, OSError, ValueError) as error:
            errors.append(f"{label} {name}: {error}")
    return found


def image_findings(
    refs: Iterable[image_pins.Reference], config: Config, fetch: Fetch, errors: list[str]
) -> list[Finding]:
    """Return image tags that are behind, and image sources that moved or lag."""
    used: dict[tuple[str, str], set[str]] = defaultdict(set)
    for ref in refs:
        if not ref.ours and ref.tag and ref.name not in config.ignored_images:
            used[(ref.name, ref.tag)].add(ref.path)
    names = {name for name, _ in used}
    follows = {config.images[name].follows for name in names if name in config.images} - {""}
    tags = _lookup(names | follows, lambda name: list_tags(name, fetch), errors, "image")
    findings = []
    for (name, tag), paths in sorted(used.items()):
        where = tuple(sorted(paths))
        rule = config.images.get(name)
        if name in config.moved:
            findings.append(
                Finding("image-source", name, tag, "", where, f"moved to {config.moved[name]}")
            )
        if name in tags:
            minor = newest_tag(tag, tags[name], config.codenames, rule, same_major=True)
            newest = newest_tag(tag, tags[name], config.codenames, rule)
            if minor is not None:
                findings.append(Finding("image", name, tag, minor, where))
            if newest is not None and newest != minor:
                findings.append(Finding("image-major", name, tag, newest, where))
    for name in sorted(names):
        rule = config.images.get(name)
        if rule is None or not rule.follows or name not in tags or rule.follows not in tags:
            continue
        ours_used = [
            (tag, paths) for (used_name, tag), paths in used.items() if used_name == name
        ]
        length = max(len(_core(tag)) for tag, _ in ours_used)
        ours = newest_core(tags[name], length, rule)
        upstream = newest_core(tags[rule.follows], length, config.images.get(rule.follows))
        if ours and upstream > ours:
            where = tuple(sorted({path for _, paths in ours_used for path in paths}))
            findings.append(
                Finding(
                    "image-source",
                    name,
                    ".".join(map(str, ours)),
                    ".".join(map(str, upstream)),
                    where,
                    f"lags {rule.follows}, so its source may have moved",
                )
            )
    return findings


def tracked_files(root: Path, *patterns: str) -> list[str]:
    """Return tracked files that match ``patterns`` and that the image scan does not skip."""
    listed = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-z", "--", *patterns],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return sorted(
        path for path in listed.split("\0") if path and not image_pins.SKIPPED.search(path)
    )


def requirements(text: str) -> list[Requirement]:
    """Return the requirements of one requirements file, without options and comments.

    A line can continue on the next one after a backslash, and the options after a requirement,
    such as ``--hash``, are left out.
    """
    found = []
    for line in text.replace("\\\n", " ").splitlines():
        line = re.sub(r"(^|\s)#.*", "", line).strip()
        line = re.split(r"\s+--", line, maxsplit=1)[0]
        if not line or line.startswith("-"):
            continue
        try:
            found.append(Requirement(line))
        except InvalidRequirement as error:
            raise ValueError(f"unreadable requirement {line!r}: {error}") from error
    return found


# The pip install options whose value is the next word, so that word is no requirement.
PIP_VALUE_OPTIONS = frozenset(
    {
        "-C",
        "-c",
        "-e",
        "-f",
        "-i",
        "-r",
        "-t",
        "--abi",
        "--cache-dir",
        "--config-settings",
        "--constraint",
        "--editable",
        "--extra-index-url",
        "--find-links",
        "--implementation",
        "--index-url",
        "--log",
        "--no-binary",
        "--only-binary",
        "--platform",
        "--prefix",
        "--progress-bar",
        "--python-version",
        "--report",
        "--requirement",
        "--root",
        "--src",
        "--target",
        "--trusted-host",
        "--upgrade-strategy",
    }
)
# The words of a pip install command run to the end of the line or to the next shell operator.
_PIP_INSTALL = re.compile(
    r"\bpip3?[\"']?\s+install\b(?P<words>[^\n]*?)(?=&&|\|\||;|$)", re.MULTILINE
)


def dockerfile_requirements(text: str) -> str:
    """Return the versioned requirements of the ``pip install`` commands of a Dockerfile.

    Args:
        text: Dockerfile text.

    Returns:
        A requirements file text with one line for each requirement that has a version
        specifier. A word with a shell variable or a path, an option, and an option value are
        left out, and so is a command in a comment line.
    """
    lines = [line for line in text.splitlines() if not line.lstrip().startswith("#")]
    found = []
    for match in _PIP_INSTALL.finditer("\n".join(lines).replace("\\\n", " ")):
        try:
            words = shlex.split(match["words"])
        except ValueError:
            continue
        value = False
        for word in words:
            if value or word.startswith("-"):
                value = not value and word in PIP_VALUE_OPTIONS
                continue
            if "$" in word or "/" in word:
                continue
            try:
                requirement = Requirement(word)
            except InvalidRequirement:
                continue
            if str(requirement.specifier):
                found.append(f"{word}\n")
    return "".join(found)


def requirement_sources(root: Path) -> dict[str, str]:
    """Return the requirements text of each tracked requirements file and Dockerfile."""
    sources = {
        path: (root / path).read_text(encoding="utf-8")
        for path in tracked_files(root, ":(glob)**/*requirements*.txt")
    }
    for path in tracked_files(root, ":(glob)**/Dockerfile*"):
        if text := dockerfile_requirements((root / path).read_text(encoding="utf-8")):
            sources[path] = text
    return sources


def newest_release(record: Mapping[str, Any]) -> Version | None:
    """Return the newest final release in a PyPI JSON record that has a file not yanked."""
    best: Version | None = None
    for text, files in record.get("releases", {}).items():
        try:
            version = Version(text)
        except InvalidVersion:
            continue
        if version.is_prerelease or not any(not file.get("yanked") for file in files):
            continue
        if best is None or version > best:
            best = version
    return best


def exact_pin(requirement: Requirement) -> str:
    """Return the version of a single ``==`` pin, or empty text."""
    specifiers = list(requirement.specifier)
    if len(specifiers) == 1 and specifiers[0].operator in {"==", "==="}:
        version = specifiers[0].version
        return "" if version.endswith(".*") else version
    return ""


@dataclass(frozen=True)
class Requirements:
    """The requirements of our requirements files.

    Attributes:
        ranges: Files of each package name and specifier text.
        pins: Files of each package name and ``==`` version.
    """

    ranges: Mapping[tuple[str, str], frozenset[str]]
    pins: Mapping[tuple[str, str], frozenset[str]]


def read_requirements(files: Mapping[str, str], errors: list[str]) -> Requirements:
    """Return the specifiers and ``==`` pins of requirements files by path."""
    ranges: dict[tuple[str, str], set[str]] = defaultdict(set)
    pins: dict[tuple[str, str], set[str]] = defaultdict(set)
    for path, text in sorted(files.items()):
        try:
            found = requirements(text)
        except ValueError as error:
            errors.append(f"pypi {path}: {error}")
            continue
        for requirement in found:
            name = canonicalize_name(requirement.name)
            if str(requirement.specifier):
                ranges[(name, str(requirement.specifier))].add(path)
            if version := exact_pin(requirement):
                pins[(name, version)].add(path)
    return Requirements(
        {key: frozenset(paths) for key, paths in ranges.items()},
        {key: frozenset(paths) for key, paths in pins.items()},
    )


def pypi_findings(read: Requirements, fetch: Fetch, errors: list[str]) -> list[Finding]:
    """Return the requirements whose specifier leaves out the newest PyPI release."""
    records = _lookup(
        {name for name, _ in read.ranges},
        lambda name: get_json(fetch, PYPI_URL.format(name=quote(name))),
        errors,
        "pypi",
    )
    findings = []
    for (name, specifier), paths in sorted(read.ranges.items()):
        newest = newest_release(records[name]) if name in records else None
        if newest is not None and not SpecifierSet(specifier).contains(newest):
            findings.append(
                Finding("pypi", name, specifier, str(newest), tuple(sorted(paths)))
            )
    return findings


def environment_packages(environments: Iterable[Path]) -> dict[tuple[str, str], set[str]]:
    """Return each installed distribution and version of the Python environments."""
    found: dict[tuple[str, str], set[str]] = defaultdict(set)
    for environment in environments:
        sites = [str(site) for site in sorted(environment.glob("lib/python*/site-packages"))]
        if not sites:
            raise ValueError(f"{environment} has no lib/python*/site-packages")
        for distribution in distributions(path=sites):
            name = distribution.metadata["Name"]
            if name:
                found[(canonicalize_name(name), distribution.version)].add(str(environment))
    return found


def semver(text: str) -> tuple[int, int, int] | None:
    """Return the numbers of a release semantic version, or ``None`` for a prerelease."""
    match = _SEMVER.fullmatch(text)
    if match is None or match[4]:
        return None
    return int(match[1]), int(match[2]), int(match[3])


@dataclass(frozen=True)
class NpmProject:
    """The locked versions of one npm project."""

    lock: str
    direct: Mapping[str, str]
    locked: frozenset[tuple[str, str]]


def npm_project(root: Path, lock_path: str) -> NpmProject:
    """Read the direct dependencies and every locked package of one npm project."""
    lock = json.loads((root / lock_path).read_text(encoding="utf-8"))
    manifest = json.loads(
        (root / lock_path).with_name("package.json").read_text(encoding="utf-8")
    )
    packages: Mapping[str, Mapping[str, Any]] = lock.get("packages", {})
    direct = {}
    for group in ("dependencies", "devDependencies", "optionalDependencies"):
        for name in manifest.get(group, {}):
            version = packages.get(f"node_modules/{name}", {}).get("version")
            if version:
                direct[name] = str(version)
    locked = set()
    for key, entry in packages.items():
        if "node_modules/" in key and entry.get("version") and not entry.get("link"):
            name = entry.get("name") or key.rsplit("node_modules/", 1)[1]
            locked.add((str(name), str(entry["version"])))
    return NpmProject(lock_path, direct, frozenset(locked))


def npm_findings(
    projects: Sequence[NpmProject], fetch: Fetch, errors: list[str]
) -> list[Finding]:
    """Return direct dependencies whose locked version is behind the npm ``latest`` tag."""

    def latest_tag(name: str) -> str:
        record = get_json(
            fetch, NPM_URL.format(name=quote(name, safe="@")), {"Accept": NPM_ABBREVIATED}
        )
        return str(record["dist-tags"]["latest"])

    latest = _lookup(
        {name for project in projects for name in project.direct}, latest_tag, errors, "npm"
    )
    used: dict[tuple[str, str], set[str]] = defaultdict(set)
    for project in projects:
        for name, version in project.direct.items():
            used[(name, version)].add(project.lock)
    findings = []
    for (name, version), paths in sorted(used.items()):
        ours, newest = semver(version), semver(latest.get(name, ""))
        if ours is not None and newest is not None and newest > ours:
            findings.append(Finding("npm", name, version, latest[name], tuple(sorted(paths))))
    return findings


def osv_findings(
    packages: Mapping[tuple[str, str, str], Iterable[str]], fetch: Fetch, errors: list[str]
) -> list[Finding]:
    """Return each ``(ecosystem, name, version)`` with a known vulnerability in OSV."""
    keys = sorted(packages)
    findings = []
    for start in range(0, len(keys), OSV_BATCH_SIZE):
        chunk = keys[start : start + OSV_BATCH_SIZE]
        queries = [
            {"package": {"ecosystem": ecosystem, "name": name}, "version": version}
            for ecosystem, name, version in chunk
        ]
        body = json.dumps({"queries": queries}).encode()
        try:
            response = fetch(OSV_BATCH_URL, {"Content-Type": "application/json"}, body)
            if response.status != 200:
                raise LookupError(f"HTTP {response.status}")
            results = response.json()["results"]
        except (LookupError, OSError, ValueError, KeyError) as error:
            errors.append(f"vulnerability batch {start // OSV_BATCH_SIZE + 1}: {error}")
            continue
        for (ecosystem, name, version), result in zip(chunk, results, strict=True):
            ids = sorted({str(vuln["id"]) for vuln in result.get("vulns", [])})
            if ids:
                where = tuple(sorted(packages[(ecosystem, name, version)]))
                findings.append(
                    Finding(
                        "vulnerability",
                        f"{ecosystem}:{name}",
                        version,
                        "",
                        where,
                        ", ".join(ids),
                    )
                )
    return findings


def exiftool_findings(root: Path, fetch: Fetch) -> list[Finding]:
    """Return the ExifTool pin when CPAN has a newer production release."""
    installer = "dev/install/install_exiftool.sh"
    pin = check_exiftool_pin.read_pin((root / installer).read_text(encoding="utf-8"))
    newest = check_exiftool_pin.newest_release(get_json(fetch, check_exiftool_pin.RELEASE_URL))
    if Version(newest.version) > Version(pin.version):
        return [Finding("exiftool", "exiftool", pin.version, newest.version, (installer,))]
    return []


def audit(
    kinds: Iterable[str],
    config: Config,
    fetch: Fetch,
    root: Path = REPOSITORY_ROOT,
    environments: Sequence[Path] = (),
) -> tuple[list[Finding], list[str]]:
    """Run the selected parts of the audit and return their findings and lookup errors."""
    selected = set(kinds)
    findings: list[Finding] = []
    errors: list[str] = []
    if selected & {"image", "image-major", "image-source"}:
        found = image_findings(image_pins.references(root), config, fetch, errors)
        findings += [finding for finding in found if finding.kind in selected]
    vulnerable: dict[tuple[str, str, str], set[str]] = defaultdict(set)
    if selected & {"pypi", "vulnerability"}:
        read = read_requirements(requirement_sources(root), errors)
        if "pypi" in selected:
            findings += pypi_findings(read, fetch, errors)
        if "vulnerability" in selected:
            for (name, version), paths in read.pins.items():
                vulnerable[("PyPI", name, version)] |= paths
            try:
                installed = environment_packages(environments)
            except (OSError, ValueError) as error:
                errors.append(f"vulnerability environment: {error}")
                installed = {}
            for (name, version), places in installed.items():
                vulnerable[("PyPI", name, version)] |= places
    if selected & {"npm", "vulnerability"}:
        locks = tracked_files(root, ":(glob)**/package-lock.json")
        projects = [npm_project(root, lock) for lock in locks]
        if "npm" in selected:
            findings += npm_findings(projects, fetch, errors)
        if "vulnerability" in selected:
            for project in projects:
                for name, version in project.locked:
                    vulnerable[("npm", name, version)].add(project.lock)
    if "vulnerability" in selected:
        findings += osv_findings(vulnerable, fetch, errors)
    if "exiftool" in selected:
        try:
            findings += exiftool_findings(root, fetch)
        except (LookupError, OSError, ValueError) as error:
            errors.append(f"exiftool: {error}")
    return findings, errors


def judge(
    findings: Iterable[Finding],
    errors: Iterable[str],
    holds: Iterable[Hold],
    today: date,
    kinds: Iterable[str] = KINDS,
) -> Result:
    """Sort findings by the holds that cover them on ``today``."""
    selected = set(kinds)
    checked = [hold for hold in holds if hold.kind in selected]
    active = [hold for hold in checked if hold.review >= today]
    opened: list[Finding] = []
    held: list[tuple[Finding, Hold]] = []
    used: set[Hold] = set()
    for finding in findings:
        hold = next((hold for hold in active if hold.covers(finding)), None)
        if hold is None:
            opened.append(finding)
        else:
            held.append((finding, hold))
            used.add(hold)
    return Result(
        tuple(opened),
        tuple(held),
        tuple(hold for hold in checked if hold.review < today),
        tuple(hold for hold in active if hold not in used),
        tuple(errors),
    )


def _where(finding: Finding) -> str:
    extra = len(finding.where) - 1
    return (
        finding.where[0] + (f" and {extra} more" if extra > 0 else "") if finding.where else ""
    )


def _line(finding: Finding) -> str:
    change = f"{finding.current} -> {finding.latest}" if finding.latest else finding.current
    detail = f" [{finding.detail}]" if finding.detail else ""
    return f"  {finding.kind} {finding.name} {change}{detail} ({_where(finding)})"


def render(result: Result, today: date) -> str:
    """Return the text summary of a result."""
    lines = [
        f"Dependency audit {today.isoformat()}: {len(result.open)} open, "
        f"{len(result.held)} held, {len(result.expired)} expired holds, "
        f"{len(result.errors)} lookup errors."
    ]
    if result.open:
        lines += ["", "Open findings:", *(_line(finding) for finding in result.open)]
    if result.held:
        lines += ["", "Held findings:"]
        lines += [f"{_line(finding)} until {hold.review}" for finding, hold in result.held]
    if result.expired:
        lines += ["", "Expired holds:"]
        lines += [
            f"  {hold.kind} {hold.name} {hold.version} ({hold.review})"
            for hold in result.expired
        ]
    if result.unused:
        lines += ["", "Holds that cover nothing:"]
        lines += [f"  {hold.kind} {hold.name} {hold.version}" for hold in result.unused]
    if result.errors:
        lines += ["", "Lookup errors:", *(f"  {error}" for error in result.errors)]
    return "\n".join(lines)


def report_json(result: Result, today: date) -> str:
    """Return the JSON report of a result."""

    def hold(value: Hold) -> dict[str, Any]:
        return {**asdict(value), "review": value.review.isoformat()}

    return json.dumps(
        {
            "date": today.isoformat(),
            "failed": result.failed,
            "open": [asdict(finding) for finding in result.open],
            "held": [
                {**asdict(finding), "hold": hold(value)} for finding, value in result.held
            ],
            "expired_holds": [hold(value) for value in result.expired],
            "unused_holds": [hold(value) for value in result.unused],
            "errors": list(result.errors),
        },
        indent=2,
    )


def main(
    argv: Sequence[str] | None = None, fetch: Fetch = http_fetch, today: date | None = None
) -> int:
    """Run the audit, print its result, and return 1 when it fails."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", type=Path, default=CONFIG, help="holds and image rules")
    parser.add_argument("--report", type=Path, help="write the JSON report to this file")
    parser.add_argument(
        "--environment",
        type=Path,
        action="append",
        default=[],
        help="a Python environment whose installed distributions OSV checks",
    )
    parser.add_argument(
        "--only", choices=KINDS, action="append", help="run only these kinds of checks"
    )
    args = parser.parse_args(argv)
    kinds = args.only or list(KINDS)
    config = load_config(args.config.read_text(encoding="utf-8"))
    day = today or date.today()
    findings, errors = audit(kinds, config, fetch, environments=args.environment)
    result = judge(findings, errors, config.holds, day, kinds)
    print(render(result, day))
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(report_json(result, day) + "\n", encoding="utf-8")
    return 1 if result.failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
