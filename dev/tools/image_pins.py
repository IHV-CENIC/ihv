"""Report and update the container image references in our tracked deploy files.

Our own image digests stay written in each manifest, our December 16 decision. This command
keeps those digests and the third-party pins in step:

- ``python3 -m dev.tools.image_pins report`` lists our images with more than one digest in use,
  third-party tags with more than one digest, third-party images with more than one tag, and
  tag-only references whose tag has a digest in another file. A manifest can stay on the build
  that we qualified it with, so the report does not fail.
- ``python3 -m dev.tools.image_pins update NEW [--from OLD] [--dry-run]`` rewrites references
  to ``NEW``, which must name a digest. Without ``--from``, it rewrites each reference with the
  name and tag of ``NEW``. ``OLD`` can name a name and tag, such as ``rclone/rclone:1.75.0``,
  or one digest, such as ``…/ihv-operations@sha256:…``. A reference keeps its own spelling of
  the registry, such as ``docker.io/``, when ``NEW`` names the same image. The command prints
  each reference that it replaces, and exits 1 when no reference matches.

The scan reads tracked files. It leaves out records of the past and test files: CHANGELOG
files, ``tmp/``, ``k8s/archive/``, the SAM3 trial Jobs in ``vision/k8s/sam3-i360-p-*``,
Markdown, and ``tests/``. A digest reference counts in any
scanned file. A tag-only reference counts only where a file sets an image, as
``image_fields`` lists, so a ``name:tag`` text there is an image for sure. Helm values that
split an image into ``registry``, ``repository`` or ``image``, ``tag``, and ``digest`` keys
count as one reference, and ``update`` rewrites their ``tag`` and ``digest`` values in place.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
import re
import subprocess


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
OUR_REGISTRY = "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/"
SKIPPED = re.compile(r"^(?:CHANGELOG|tmp/|k8s/archive/|tests/|vision/k8s/sam3-i360-p-)|\.md$")

_COMPONENT = r"[a-z0-9]+(?:(?:\.|_|__|-+)[a-z0-9]+)*"
_NAME = rf"(?:{_COMPONENT}(?::[0-9]+)?/)?{_COMPONENT}(?:/{_COMPONENT})*"
_TAG = r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}"
# A reference starts after a separator or after the ``:-`` of a ``${NAME:-image}`` default.
_START = r"(?:(?<=:-)|(?<![\w./:@-]))"
_END = r"(?![\w.@/-])"
REFERENCE = re.compile(
    rf"^(?P<name>{_NAME})(?::(?P<tag>{_TAG}))?(?:@(?P<digest>sha256:[0-9a-f]{{64}}))?$"
)
_DIGEST_REFERENCE = re.compile(
    rf"{_START}(?P<ref>{_NAME}(?::{_TAG})?@sha256:[0-9a-f]{{64}}){_END}"
)
# An anchor name before the value, as in ``image: &review-image python:3.14``, is skipped.
_IMAGE_FIELD = re.compile(
    r"^[ \t]*-?[ \t]*(?:image|job_image|[A-Z0-9_]*IMAGE):[ \t]*(?:&\S+[ \t]+)?"
    r"[\"']?(?P<ref>[^\s\"'#]+)",
    re.M,
)
_DOCKERFILE_IMAGE = re.compile(
    r"^(?:FROM[ \t]+(?:--platform=\S+[ \t]+)?|ARG[ \t]+[A-Z0-9_]*IMAGE=)(?P<ref>\S+)", re.M
)
_CODE_IMAGES = (
    re.compile(r"\$\{[A-Z0-9_]*IMAGE:[-=](?P<ref>[^}\s]+)\}"),
    re.compile(
        r"""(?:\b[A-Z0-9_]*IMAGE\b[ \t]*=[ \t]*|["']image["'][ \t]*:[ \t]*)"""
        r"""["'](?P<ref>[^"'\s]+)["']"""
    ),
)
_CODE_SUFFIXES = {".env", ".py", ".sh"}
# One key of a Helm image block, such as ``tag: "1.75.0"``. The value has no spaces.
_SPLIT_KEY = re.compile(
    r"^(?P<indent>[ \t]*)(?P<key>registry|repository|image|tag|digest):[ \t]*"
    r"(?P<quote>[\"']?)(?P<value>[^\s\"'#]*)(?P=quote)[ \t]*(?:#.*)?$"
)


def normal_name(name: str) -> str:
    """Return the Docker Hub short form of a name, such as ``python`` or ``rclone/rclone``."""
    for prefix in ("docker.io/library/", "docker.io/", "index.docker.io/library/"):
        if name.startswith(prefix):
            return name.removeprefix(prefix)
    return name


@dataclass(frozen=True)
class Reference:
    """One image reference as written in one file.

    ``name`` is the Docker Hub short form, so ``docker.io/rclone/rclone`` and ``rclone/rclone``
    are one image. ``tag`` and ``digest`` are empty when the text has none.
    """

    path: str
    line: int
    text: str
    name: str
    tag: str
    digest: str

    @property
    def ours(self) -> bool:
        """Return whether our registry publishes the image."""
        return self.name.startswith(OUR_REGISTRY)


def parse(text: str, path: str = "", line: int = 0) -> Reference:
    """Parse ``name[:tag][@sha256:…]``.

    Raises:
        ValueError: If the text is not an image reference.
    """
    match = REFERENCE.fullmatch(text)
    if match is None:
        raise ValueError(f"Not an image reference: {text}")
    return Reference(
        path, line, text, normal_name(match["name"]), match["tag"] or "", match["digest"] or ""
    )


def scanned_files(root: Path) -> list[str]:
    """Return the tracked files that the scan reads, relative to ``root``."""
    listed = subprocess.run(
        ["git", "ls-files", "-z"], cwd=root, capture_output=True, check=True
    ).stdout.decode()
    return [path for path in listed.split("\0") if path and not SKIPPED.search(path)]


def _read(root: Path, path: str) -> str | None:
    """Return the text of one file, or ``None`` for a binary or missing file."""
    try:
        return (root / path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def _line(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


@dataclass(frozen=True)
class SplitImage:
    """One image that Helm values split into keys of one mapping.

    The keys are ``registry``, ``repository`` or ``image``, ``tag``, and ``digest``.

    ``text`` joins the keys as ``registry/repository:tag[@digest]``. ``spans`` maps each key
    to the offsets of its value in the file, without quotes, so an update keeps the layout.
    """

    line: int
    name: str
    tag: str
    digest: str
    spans: dict[str, tuple[int, int]]

    @property
    def text(self) -> str:
        """Return the joined reference, with the digest from either key."""
        return f"{self.name}:{self.tag}{'@' + self.digest if self.digest else ''}"


def _block_lines(lines: Sequence[str], index: int, indent: str) -> list[int]:
    """Return the lines of the mapping that holds ``lines[index]`` at exactly ``indent``.

    The search runs both ways from ``index`` over blank lines, comments, and deeper lines. It
    stops at the first line with less indent or at a list item with the same indent.
    """
    found = [index]
    for step in (-1, 1):
        other = index + step
        while 0 <= other < len(lines):
            body = lines[other].strip()
            depth = len(lines[other]) - len(lines[other].lstrip(" \t"))
            if body and not body.startswith("#"):
                if depth < len(indent) or (depth == len(indent) and body.startswith("-")):
                    break
                if depth == len(indent):
                    found.append(other)
            other += step
    return sorted(found)


def split_images(path: str, text: str) -> list[SplitImage]:
    """Return the images that YAML values split into keys, such as Bitnami and GitLab charts.

    A mapping with a ``tag`` and a ``repository`` or ``image`` value is one image. Its optional
    ``registry`` prefixes the name, and its digest comes from the tag, as Bitnami charts write
    it, or from a ``digest`` key.
    """
    if Path(path).suffix not in {".yaml", ".yml"}:
        return []
    lines = text.splitlines(keepends=True)
    starts = [0]
    for line in lines:
        starts.append(starts[-1] + len(line))
    found = []
    for index, line in enumerate(lines):
        tag = _SPLIT_KEY.match(line.rstrip("\r\n"))
        if tag is None or tag["key"] != "tag" or not tag["value"]:
            continue
        values: dict[str, str] = {}
        spans: dict[str, tuple[int, int]] = {}
        for other in _block_lines(lines, index, tag["indent"]):
            key = _SPLIT_KEY.match(lines[other].rstrip("\r\n"))
            if key is not None and key["indent"] == tag["indent"]:
                values[key["key"]] = key["value"]
                spans[key["key"]] = (
                    starts[other] + key.start("value"),
                    starts[other] + key.end("value"),
                )
        repository = values.get("repository") or values.get("image")
        if not repository:
            continue
        name = f"{values['registry']}/{repository}" if values.get("registry") else repository
        version, _, in_tag = values["tag"].partition("@")
        image = SplitImage(index + 1, name, version, in_tag or values.get("digest", ""), spans)
        if REFERENCE.fullmatch(image.text):
            found.append(image)
    return found


def _inside(offset: int, spans: Iterable[tuple[int, int]]) -> bool:
    return any(start <= offset < end for start, end in spans)


def _split_spans(images: Iterable[SplitImage]) -> list[tuple[int, int]]:
    return [span for image in images for span in image.spans.values()]


def image_fields(path: str, text: str) -> list[tuple[int, str]]:
    """Return the line and text of each image that one file sets.

    The scan reads YAML ``image:`` and ``*IMAGE:`` values, Dockerfile ``FROM`` images and
    ``ARG *IMAGE=`` defaults, and in Python, shell, and ``.env`` files the quoted values of
    ``*IMAGE`` names and ``"image"`` keys and the defaults of ``${*IMAGE:=…}`` and
    ``${*IMAGE:-…}``. A YAML value counts after its anchor name, as in
    ``image: &review-image python:3.14``. A value that holds a template, a ``REPLACE_ME/``
    example, a YAML alias, or a mapping is left out, such as ``__SORTER_IMAGE__``,
    ``${BASE}``, ``*review-image``, or ``registry:``. Helm values that split an image into
    keys give one image at their ``tag`` line, as ``split_images`` joins them, in place of
    their parts.
    """
    suffix = Path(path).suffix
    split: list[tuple[int, str]] = []
    if suffix in {".yaml", ".yml"}:
        images = split_images(path, text)
        parts = _split_spans(images)
        split = [(image.line, image.text) for image in images]
        fields: Iterable[re.Match[str]] = (
            match
            for match in _IMAGE_FIELD.finditer(text)
            if not _inside(match.start("ref"), parts)
        )
    elif "Dockerfile" in Path(path).name:
        fields = _DOCKERFILE_IMAGE.finditer(text)
    elif suffix in _CODE_SUFFIXES:
        # A code value with no tag, registry path, or digest, such as a log fallback of
        # ``unknown``, is not an image.
        fields = (
            match
            for pattern in _CODE_IMAGES
            for match in pattern.finditer(text)
            if re.search(r"[:/@]", match["ref"])
        )
    else:
        return []
    return sorted(
        [
            (_line(text, match.start("ref")), match["ref"])
            for match in fields
            if not re.search(r"\$|__|\{\{|^[*&]|:$|^REPLACE_ME/", match["ref"])
        ]
        + split
    )


def file_references(path: str, text: str) -> list[Reference]:
    """Return the digest references and the tag-only image references in one file.

    A split Helm image counts once, as its joined reference, and not as the ``tag@digest``
    text of its ``tag`` key.
    """
    images = split_images(path, text)
    parts = _split_spans(images)
    # The pattern tries each word start. Only about one file in ten holds a digest, and the
    # check first cuts the repository scan from about 5.4 s to 0.3 s.
    matches = _DIGEST_REFERENCE.finditer(text) if "@sha256:" in text else ()
    found = [
        parse(match["ref"], path, _line(text, match.start()))
        for match in matches
        if not _inside(match.start("ref"), parts)
    ]
    found += [parse(image.text, path, image.line) for image in images if image.digest]
    for line, ref in image_fields(path, text):
        if "@" not in ref and REFERENCE.fullmatch(ref) and ":" in ref.rsplit("/", 1)[-1]:
            found.append(parse(ref, path, line))
    return found


def references(root: Path = REPOSITORY_ROOT) -> list[Reference]:
    """Return every reference in the scanned files of ``root``."""
    found: list[Reference] = []
    for path in scanned_files(root):
        text = _read(root, path)
        if text is not None:
            found.extend(file_references(path, text))
    return found


def digests_by_tag(refs: Iterable[Reference]) -> dict[tuple[str, str], dict[str, list[str]]]:
    """Map each image name and tag with more than one digest to the files of each digest."""
    files: dict[tuple[str, str], dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    for ref in refs:
        if ref.digest:
            files[(ref.name, ref.tag)][ref.digest].add(ref.path)
    return {
        key: {digest: sorted(paths) for digest, paths in sorted(by_digest.items())}
        for key, by_digest in sorted(files.items())
        if len(by_digest) > 1
    }


def tags_by_name(refs: Iterable[Reference]) -> dict[str, list[str]]:
    """Map each third-party image with more than one tag in use to its sorted tags."""
    tags: dict[str, set[str]] = defaultdict(set)
    for ref in refs:
        if not ref.ours and ref.tag:
            tags[ref.name].add(ref.tag)
    return {name: sorted(found) for name, found in sorted(tags.items()) if len(found) > 1}


def unpinned(refs: Sequence[Reference]) -> list[Reference]:
    """Return the tag-only references whose name and tag have a digest in another reference."""
    pinned = {(ref.name, ref.tag) for ref in refs if ref.digest}
    return [ref for ref in refs if not ref.digest and (ref.name, ref.tag) in pinned]


def report(refs: Sequence[Reference]) -> str:
    """Return the drift report text."""
    ours = digests_by_tag(ref for ref in refs if ref.ours)
    theirs = digests_by_tag(ref for ref in refs if not ref.ours)
    lines = [f"{len(refs)} references to {len({(r.name, r.tag) for r in refs})} images."]
    for title, drift in (
        ("Our images with more than one digest in use", ours),
        ("Third-party tags with more than one digest", theirs),
    ):
        lines += ["", f"{title}: {len(drift)}"]
        for (name, tag), by_digest in drift.items():
            lines.append(f"  {name}{':' + tag if tag else ''}")
            for digest, paths in by_digest.items():
                lines.append(f"    {digest[7:19]} in {len(paths)}: {', '.join(paths)}")
    spread = tags_by_name(refs)
    lines += ["", f"Third-party images with more than one tag in use: {len(spread)}"]
    lines += [f"  {name}: {', '.join(tags)}" for name, tags in spread.items()]
    loose = unpinned(refs)
    lines += ["", f"Tag-only references with a digest in another file: {len(loose)}"]
    lines += [f"  {ref.path}:{ref.line}: {ref.text}" for ref in loose]
    return "\n".join(lines)


@dataclass(frozen=True)
class Change:
    """One replaced reference."""

    path: str
    line: int
    old: str
    new: str


def _replacement(written: str, new: Reference) -> str:
    """Return ``new`` with the registry spelling of ``written`` when both name one image."""
    name = REFERENCE.fullmatch(written)
    assert name is not None
    spelled = name["name"] if normal_name(name["name"]) == new.name else new.text.split("@")[0]
    spelled = spelled.rsplit(":", 1)[0] if ":" in spelled.rsplit("/", 1)[-1] else spelled
    return f"{spelled}{':' + new.tag if new.tag else ''}@{new.digest}"


def _matches(text: str, old: Reference) -> Iterable[re.Match[str]]:
    """Yield the spans in ``text`` that ``old`` names, digest and tag-only spellings alike."""
    for match in _DIGEST_REFERENCE.finditer(text):
        ref = parse(match["ref"])
        if (ref.name, ref.tag) == (old.name, old.tag) and old.digest in ("", ref.digest):
            yield match
    if old.tag and not old.digest:
        spellings = {old.name, f"docker.io/{old.name}"}
        if "/" not in old.name:
            spellings.add(f"docker.io/library/{old.name}")
        names = "|".join(re.escape(spelling) for spelling in sorted(spellings))
        pattern = rf"{_START}(?P<ref>(?:{names}):{re.escape(old.tag)}){_END}"
        yield from re.finditer(pattern, text)


def _split_edits(
    image: SplitImage, old: Reference, new: Reference
) -> tuple[str, list[tuple[int, int, str]]] | None:
    """Return the new joined text and the value edits that move one split image to ``new``.

    The image must have the name and tag of ``old`` and the digest of ``old`` when it names
    one. A split image keeps its name keys, so it moves only to a ``new`` of the same name. The
    digest stays in the key that holds it: a filled ``digest`` key, or else the tag.
    """
    ref = parse(image.text)
    if (ref.name, ref.tag) != (old.name, old.tag) or old.digest not in ("", ref.digest):
        return None
    if new.name != ref.name:
        return None
    version = new.tag or image.tag
    moved = SplitImage(image.line, image.name, version, new.digest, image.spans)
    if moved.text == image.text:
        return None
    tag_start, tag_end = image.spans["tag"]
    digest_span = image.spans.get("digest")
    if digest_span is not None and digest_span[0] < digest_span[1]:
        return moved.text, [(tag_start, tag_end, version), (*digest_span, new.digest)]
    return moved.text, [(tag_start, tag_end, f"{version}@{new.digest}")]


def update(
    new_text: str,
    old_text: str | None = None,
    *,
    root: Path = REPOSITORY_ROOT,
    write: bool = True,
) -> list[Change]:
    """Rewrite each reference that ``old_text`` names to ``new_text``.

    Raises:
        ValueError: If ``new_text`` names no digest or either text is not a reference.
    """
    new = parse(new_text)
    if not new.digest:
        raise ValueError(f"The new reference must name a digest: {new_text}")
    old = parse(old_text) if old_text else Reference("", 0, "", new.name, new.tag, "")
    changes: list[Change] = []
    for path in scanned_files(root):
        text = _read(root, path)
        if text is None:
            continue
        images = split_images(path, text)
        parts = _split_spans(images)
        edits: list[tuple[int, int, str]] = []
        spans = {(match.start("ref"), match.end("ref")) for match in _matches(text, old)}
        for start, end in sorted(spans):
            written = text[start:end]
            replacement = _replacement(written, new)
            if not _inside(start, parts) and replacement != written:
                changes.append(Change(path, _line(text, start), written, replacement))
                edits.append((start, end, replacement))
        for image in images:
            image_edits = _split_edits(image, old, new)
            if image_edits:
                changes.append(Change(path, image.line, image.text, image_edits[0]))
                edits += image_edits[1]
        updated = text
        for start, end, replacement in sorted(edits, reverse=True):
            updated = updated[:start] + replacement + updated[end:]
        if write and updated != text:
            (root / path).write_text(updated, encoding="utf-8")
    return sorted(changes, key=lambda change: (change.path, change.line))


def main(argv: Sequence[str] | None = None) -> int:
    """Run ``report`` or ``update`` from the command line on ``REPOSITORY_ROOT``.

    The command reads ``REPOSITORY_ROOT`` when it runs, so a test can point it at a copy.
    """
    parser = argparse.ArgumentParser(
        prog="python3 -m dev.tools.image_pins", description=__doc__
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("report", help="list digest drift and tag-only references")
    rewrite = commands.add_parser("update", help="rewrite references to one new reference")
    rewrite.add_argument("new", help="new reference, name[:tag]@sha256:…")
    rewrite.add_argument(
        "--from", dest="old", help="references to replace: name[:tag] or a digest"
    )
    rewrite.add_argument("--dry-run", action="store_true", help="print the changes only")
    args = parser.parse_args(argv)
    if args.command == "report":
        print(report(references(REPOSITORY_ROOT)))
        return 0
    try:
        changes = update(args.new, args.old, root=REPOSITORY_ROOT, write=not args.dry_run)
    except ValueError as error:
        parser.error(str(error))
    for change in changes:
        print(f"{change.path}:{change.line}: {change.old} -> {change.new}")
    print(f"{len(changes)} references in {len({c.path for c in changes})} files.")
    return 0 if changes else 1


if __name__ == "__main__":
    raise SystemExit(main())
