"""Keep each relative link in our Markdown on a tracked file and, with an anchor, on a heading.

A rename leaves links to the old path. On December 30, 23 links in ``CHANGELOG.md`` still named
``yolo/`` after the folder became ``vision/``, and one named a heading that had changed. A link
into ``tmp/`` names an untracked record, so the test skips it.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import cache
import posixpath
from pathlib import Path
import re
import subprocess
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[2]
# The archive of the changelog before September 6 keeps its links as they were.
SKIPPED = frozenset({"CHANGELOG.md.bak"})
LINK = re.compile(r"\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
SCHEME = re.compile(r"[a-z][a-z0-9+.-]*:")
HEADING = re.compile(r"#{1,6}\s+(.*?)\s*#*\s*")
HTML_ID = re.compile(r"""<a\s+(?:id|name)=["']([^"']+)["']""")


def _tracked() -> list[str]:
    output = subprocess.check_output(["git", "-C", str(ROOT), "ls-files", "-z"])
    return [path for path in output.decode().split("\0") if path]


def heading_anchors(text: str) -> set[str]:
    """Return the anchors that GitHub and GitLab give the headings and HTML ids of a document.

    Args:
        text: Markdown text.

    Returns:
        The anchor of each heading outside a code block. A repeated one gets ``-1``, ``-2``.
    """
    anchors: set[str] = set(HTML_ID.findall(text))
    seen: dict[str, int] = {}
    fenced = False
    for line in text.splitlines():
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
            continue
        match = None if fenced else HEADING.fullmatch(line)
        if match is None:
            continue
        title = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", match.group(1)).replace("`", "")
        slug = re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-")
        count = seen.get(slug, 0)
        seen[slug] = count + 1
        anchors.add(slug if count == 0 else f"{slug}-{count}")
    return anchors


@cache
def _anchors_of(path: str) -> frozenset[str]:
    return frozenset(heading_anchors((ROOT / path).read_text(errors="replace")))


def broken_links(
    document: str,
    text: str,
    tracked: set[str],
    folders: set[str],
    anchors_of: Callable[[str], frozenset[str]] = _anchors_of,
) -> list[str]:
    """Return each relative link of one document whose file or heading is missing.

    Args:
        document: Repository path of the document.
        text: Its Markdown text.
        tracked: Every tracked path.
        folders: Every folder that holds a tracked path.
        anchors_of: Returns the anchors of a tracked Markdown file.

    Returns:
        The broken link targets, in document order.
    """
    broken = []
    for match in LINK.finditer(text):
        target = match.group(1)
        if SCHEME.match(target) or target.startswith("<"):
            continue
        path, _, anchor = target.partition("#")
        resolved = (
            posixpath.normpath(posixpath.join(posixpath.dirname(document), unquote(path)))
            if path
            else document
        )
        if resolved == "tmp" or resolved.startswith(("tmp/", "../")):
            continue
        if resolved not in tracked and resolved.rstrip("/") not in folders:
            broken.append(target)
        elif (
            anchor and resolved.endswith(".md") and unquote(anchor) not in anchors_of(resolved)
        ):
            broken.append(target)
    return broken


def test_each_relative_markdown_link_reaches_a_tracked_file_and_heading() -> None:
    """A link that a rename or a new heading broke fails here, with its document.

    A link to a file that Git ignores on purpose, such as a private ``STUDIO.md``, is skipped.
    """
    paths = _tracked()
    tracked = set(paths)
    folders = {posixpath.dirname(path) for path in paths}
    folders |= {parent for folder in folders for parent in _parents(folder)}
    found: dict[str, list[str]] = {}
    for document in paths:
        if (
            document.endswith(".md")
            and not document.startswith("tmp/")
            and document not in SKIPPED
            and (ROOT / document).is_file()
        ):
            text = (ROOT / document).read_text(errors="replace")
            if links := broken_links(document, text, tracked, folders):
                found[document] = links
    targets = {
        target: posixpath.normpath(
            posixpath.join(posixpath.dirname(document), unquote(target.partition("#")[0]))
        )
        for document, links in found.items()
        for target in links
        if target.partition("#")[0]
    }
    ignored = _ignored(set(targets.values()))
    found = {
        document: kept
        for document, links in found.items()
        if (kept := [link for link in links if targets.get(link) not in ignored])
    }
    assert found == {}


def _ignored(paths: set[str]) -> set[str]:
    """Return the paths that the ignore rules of Git name."""
    if not paths:
        return set()
    result = subprocess.run(
        ["git", "-C", str(ROOT), "check-ignore", "--stdin", "-z"],
        input="\0".join(sorted(paths)) + "\0",
        capture_output=True,
        text=True,
        check=False,
    )
    return {path for path in result.stdout.split("\0") if path}


def _parents(folder: str) -> list[str]:
    parts = folder.split("/")
    return ["/".join(parts[:index]) for index in range(1, len(parts))]


def test_heading_anchors_follow_the_rules_of_the_git_hosts() -> None:
    """Code, links, and punctuation leave the anchor. A repeated heading gets a number."""
    text = (
        "# Daily `rclone` copies\n"
        "## Steps: [run](x.md) it\n"
        "```\n# not a heading\n```\n"
        "## Steps: run it\n"
        '<a id="kept"></a>\n'
    )
    assert heading_anchors(text) == {
        "daily-rclone-copies",
        "steps-run-it",
        "steps-run-it-1",
        "kept",
    }


def test_a_missing_file_or_heading_is_broken_and_tmp_is_skipped() -> None:
    """Only the missing file and the missing headings are broken."""
    tracked = {"docs/a.md", "docs/b.md"}
    text = (
        "[file](b.md#steps) [folder](../docs/) [gone](c.md) [heading](b.md#gone) "
        "[record](../tmp/x/README.md#y) [web](https://example.com) [self](#top) [no](#nowhere)"
    )
    anchors = {"docs/a.md": frozenset({"top"}), "docs/b.md": frozenset({"steps"})}

    found = broken_links("docs/a.md", text, tracked, {"docs"}, anchors.__getitem__)

    assert found == ["c.md", "b.md#gone", "#nowhere"]
