"""Check the duplicate groups that ``dev.analysis.duplicates`` joins to the code index."""

from dataclasses import replace
import json
from pathlib import Path
import re
import textwrap
from typing import Any

import pytest

from dev.analysis.code_index import build_index
from dev.analysis.settings import AnalysisConfig, load_config
from dev.analysis.duplicates import find_duplicates
from tests.support.git_repository_support import GitRepository


def _sha256(docstring: str, block: str) -> str:
    """Return one file hash function that reads blocks of ``block`` bytes."""

    return textwrap.dedent(
        f'''\
        import hashlib


        def sha256(path):
            """{docstring}"""
            digest = hashlib.sha256()
            with open(path, "rb") as handle:
                for chunk in iter(lambda: handle.read({block}), b""):
                    digest.update(chunk)
            return digest.hexdigest()
        '''
    )


_LOAD_TABLE = "    rows = [1, 2, 3]\n    return {row: row * 2 for row in rows}\n"
_PARSE = (
    '{indent}fields = [part.strip() for part in text.split(",") if part.strip()]\n'
    "{indent}values = {{name: index for index, name in enumerate(fields)}}\n"
    "{indent}return sorted(values, key=values.get, reverse={reverse})\n"
)
_TOTALS = textwrap.dedent(
    """\
    total = 0
    for item in items:
        if item.ready:
            total += item.size * 2
        else:
            total -= item.size
    count = len(items) + total
    return {"total": total, "count": count, "ready": [i for i in items if i.ready]}
    """
)

DUPLICATE_FILES = {
    "pkg/__init__.py": "",
    "pkg/hashes.py": _sha256("Hash a file.", "1024 * 1024"),
    "pkg/copied_hashes.py": _sha256("Hash a file in blocks.", "1024 * 1024"),
    "pkg/digests.py": _sha256("Digest a file.", "1024 * 64").replace(
        "def sha256", "def file_digest"
    ),
    "pkg/cached.py": (
        f"import functools\n\n\n@functools.lru_cache\ndef load_table():\n{_LOAD_TABLE}"
    ),
    "pkg/plain.py": f"def load_table():\n{_LOAD_TABLE}",
    "pkg/reader.py": "class Reader:\n    def parse(self, text):\n"
    + _PARSE.format(indent="        ", reverse="True"),
    "pkg/parsing.py": "def parse(text):\n" + _PARSE.format(indent="    ", reverse="False"),
    "pkg/outer.py": "def outer(items):\n    def inner(items):\n"
    + textwrap.indent(_TOTALS, "        ")
    + "    return inner(items)\n",
    "tests/test_hashes.py": _sha256("Hash a test file.", "1024 * 1024"),
}


@pytest.fixture
def duplicate_repo(tmp_path: Path, git_repository: GitRepository) -> Path:
    """Stage the duplicate example repository and return its root."""

    return git_repository(tmp_path, DUPLICATE_FILES)


def _groups(root: Path) -> dict[frozenset[str], dict[str, Any]]:
    """Index the example repository and return its duplicate groups by member IDs."""

    config = load_config()
    groups = find_duplicates(root, config, build_index(root, config).symbols)
    return {
        frozenset(member["symbol_id"] for member in group["members"]): group
        for group in groups
    }


def test_exact_copies_group_by_symbol_id_and_a_decorator_starts_the_symbol(
    duplicate_repo: Path,
) -> None:
    """Join each copy of one body to its index symbol, also when a decorator comes first."""

    group = _groups(duplicate_repo)[
        frozenset({"pkg.cached:load_table", "pkg.plain:load_table"})
    ]

    assert re.fullmatch(r"dup-[0-9a-f]{12}", group["group_id"])
    assert group["kind"] == "exact"
    assert group["size"] == 2
    assert group["score"] == 1.0
    members = {member["symbol_id"]: member for member in group["members"]}
    assert members["pkg.cached:load_table"]["start_line"] == 4
    assert members["pkg.cached:load_table"]["file"] == "pkg/cached.py"
    assert (
        members["pkg.cached:load_table"]["body_hash"]
        == (members["pkg.plain:load_table"]["body_hash"])
    )
    assert [pair["match"] for pair in group["pairs"]] == ["exact"]


def test_exact_and_near_copies_with_other_names_form_one_group(duplicate_repo: Path) -> None:
    """Link two equal hash functions and a renamed near copy into one review unit."""

    group = _groups(duplicate_repo)[
        frozenset({"pkg.hashes:sha256", "pkg.copied_hashes:sha256", "pkg.digests:file_digest"})
    ]

    assert group["kind"] == "similar"
    assert group["size"] == 3
    assert {pair["match"] for pair in group["pairs"]} == {"exact", "cross-name"}
    assert 0.72 <= group["score"] < 1
    hashes = {member["symbol_id"]: member["body_hash"] for member in group["members"]}
    assert hashes["pkg.hashes:sha256"] == hashes["pkg.copied_hashes:sha256"]
    assert hashes["pkg.digests:file_digest"] != hashes["pkg.hashes:sha256"]


def test_a_method_and_a_function_with_one_name_and_near_bodies_pair(
    duplicate_repo: Path,
) -> None:
    """Name a method by its class in a same-name pair."""

    group = _groups(duplicate_repo)[
        frozenset({"pkg.reader:Reader.parse", "pkg.parsing:parse"})
    ]

    assert group["kind"] == "similar"
    assert [pair["match"] for pair in group["pairs"]] == ["same-name"]


def test_nested_functions_and_test_files_form_no_group(duplicate_repo: Path) -> None:
    """Leave out a function paired with its own inner function, and test-suite code."""

    members = {member for key in _groups(duplicate_repo) for member in key}

    assert not {"pkg.outer:outer", "pkg.outer:outer.inner"} & members
    assert not any(member.startswith("tests.") for member in members)


def test_group_id_stays_when_lines_move_and_changes_with_the_members(
    duplicate_repo: Path,
) -> None:
    """Keep a group's ID when its code moves, so a settled review stays settled."""

    key = frozenset({"pkg.cached:load_table", "pkg.plain:load_table"})
    before = _groups(duplicate_repo)[key]
    plain = duplicate_repo / "pkg" / "plain.py"

    plain.write_text(f"# Moved down.\n\n\ndef load_table():\n{_LOAD_TABLE}")
    moved = _groups(duplicate_repo)[key]

    assert moved["group_id"] == before["group_id"]
    assert {member["start_line"] for member in moved["members"]} == {4}

    plain.write_text(f"def load_table():\n{_LOAD_TABLE}\n\ndef load_rows():\n{_LOAD_TABLE}")
    groups = _groups(duplicate_repo)

    assert key not in groups
    assert groups[key | {"pkg.plain:load_rows"}]["group_id"] != before["group_id"]


def test_a_function_that_the_index_does_not_hold_stops_the_report(
    duplicate_repo: Path,
) -> None:
    """Ask for a new index when the source has a duplicate that the index lacks."""

    config = load_config()
    symbols = build_index(duplicate_repo, config).symbols
    (duplicate_repo / "pkg" / "plain.py").write_text(
        f"def load_table():\n{_LOAD_TABLE}\n\ndef load_rows():\n{_LOAD_TABLE}"
    )

    with pytest.raises(ValueError, match="dev.analysis.code_index"):
        find_duplicates(duplicate_repo, config, symbols)


_TS_TOTAL = """\
  let total = 0;
  for (const item of items) {
    if (item.ready) total += item.size * 2;
    else total -= item.size;
  }
  return total;
"""
_TS_FIELDS = """\
  const fields = text.split(",").map((part) => part.trim()).filter((part) => part.length > 0);
  const values = new Map(fields.map((name, index) => [name, index]));
  return [...values.keys()].sort((left, right) => values.get(left)! - values.get(right)!);
"""
_TS_RENAMES = {
    "fields": "parts",
    "values": "order",
    "part": "piece",
    "name": "key",
    "index": "position",
    "left": "a",
    "right": "b",
    "text": "line",
}

TYPESCRIPT_FILES = {
    "web/tsconfig.json": json.dumps({"include": ["src"]}),
    "web/src/sums.ts": f"export function total(items: Item[]): number {{\n{_TS_TOTAL}}}\n",
    "web/src/copy.ts": (
        "// Add the sizes.\n"
        "export function sum(items: Item[]): number\n"
        "{\n"
        "  let total = 0\n"
        "  for (const item of items) {\n"
        "    // Double a ready item.\n"
        "    if (item.ready) total += item.size * 2\n"
        "    else total -= item.size\n"
        "  }\n"
        "  return total\n"
        "}\n"
    ),
    "web/src/client.ts": (
        "export class Totals {\n"
        "  /** Add the sizes. */\n"
        f"  total(items: Item[]): number {{\n{textwrap.indent(_TS_TOTAL, '  ')}  }}\n"
        "}\n"
    ),
    "web/src/fields.ts": (
        f"export function parseFields(text: string): string[] {{\n{_TS_FIELDS}}}\n"
    ),
    "web/src/parts.ts": "export function readParts(line: string): string[] {\n"
    + re.sub(r"\b\w+\b", lambda word: _TS_RENAMES.get(word[0], word[0]), _TS_FIELDS)
    + "}\n",
}


def _typescript_config() -> AnalysisConfig:
    """Return the settings with the example TypeScript project."""

    return replace(
        load_config(),
        dependents=(),
        languages=("python", "typescript"),
        typescript_projects=("web",),
        typescript_entrypoints=(),
    )


def test_typescript_functions_and_methods_group_on_bodies_without_format(
    tmp_path: Path, git_repository: GitRepository
) -> None:
    """Group TypeScript copies that differ only in format and comments, methods too."""

    root = git_repository(tmp_path, TYPESCRIPT_FILES)
    config = _typescript_config()
    groups = {
        frozenset(member["symbol_id"] for member in group["members"]): group
        for group in find_duplicates(root, config, build_index(root, config).symbols)
    }

    exact = groups[
        frozenset({"web.src.sums:total", "web.src.copy:sum", "web.src.client:Totals.total"})
    ]
    assert exact["kind"] == "exact"
    assert {pair["match"] for pair in exact["pairs"]} == {"exact"}
    assert len({member["body_hash"] for member in exact["members"]}) == 1
    assert all(
        re.fullmatch(r"[0-9a-f]{16}", member["body_hash"]) for member in exact["members"]
    )
    assert len({member["tokens"] for member in exact["members"]}) == 1
    renamed = groups[frozenset({"web.src.fields:parseFields", "web.src.parts:readParts"})]
    assert renamed["kind"] == "similar"
    assert [pair["match"] for pair in renamed["pairs"]] == ["cross-name"]
    assert len(groups) == 2
