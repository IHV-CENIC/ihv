"""Check the TypeScript symbols and references that the code index writes."""

from dataclasses import replace
import json
from pathlib import Path
from typing import Any

import pytest

from dev.analysis.code_index import CodeIndex, build_index, write_index
from dev.analysis.orphans import find_orphans
from dev.analysis.records import write_jsonl
from dev.analysis.review_batches import write_batches
from dev.analysis import typescript_symbols
from dev.analysis.settings import AnalysisConfig, load_config
from tests.support.git_repository_support import GitRepository

TSCONFIG = {
    "compilerOptions": {"jsx": "react-jsx", "paths": {"@/*": ["./src/*"]}},
    "include": ["src", "vite.config.ts"],
}

WEB_FILES = {
    "web/tsconfig.json": json.dumps(TSCONFIG),
    "web/vite.config.ts": 'export default { root: "." };\n',
    "web/src/vite-env.d.ts": '/// <reference types="vite/client" />\n',
    "web/src/main.tsx": (
        'import { createRoot } from "react-dom/client";\n'
        'import { App } from "@/App";\n'
        'import "./styles.css";\n'
        "\n"
        "const page = <App />;\n"
        'createRoot(document.getElementById("root")!).render(page);\n'
    ),
    "web/src/App.tsx": (
        "/** The page of the application. */\n"
        'import { lazy } from "react";\n'
        'import { Button } from "./components/Button";\n'
        'import * as math from "./lib/math";\n'
        "\n"
        'const Dialog = lazy(() => import("./components/Dialog"));\n'
        "\n"
        "/** Show one button. */\n"
        "export function App() {\n"
        "  const label = String(math.double(2));\n"
        "  return <Button label={label} dialog={<Dialog />} />;\n"
        "}\n"
    ),
    "web/src/components/Button.tsx": (
        "type ButtonProps = { label: string; dialog: unknown };\n"
        "\n"
        "/** A button with a label. */\n"
        "export const Button = ({ label }: ButtonProps) => <button>{label}</button>;\n"
        "\n"
        "export function unusedButton() {\n"
        "  return null;\n"
        "}\n"
    ),
    "web/src/components/Dialog.tsx": (
        "export default function Dialog() {\n  return <dialog />;\n}\n"
    ),
    "web/src/lib/math.ts": (
        'export { triple } from "./more";\n'
        "\n"
        "export function double(x: number): number {\n"
        "  return x * 2;\n"
        "}\n"
    ),
    "web/src/lib/more.ts": "export function triple(x: number) {\n  return x * 3;\n}\n",
    "web/src/dead.ts": "/** Nothing uses this file. */\n\nexport const dead = 1;\n",
}


CLIENT = """\
import * as MapLibre from "maplibre-gl";

class Failure extends Error {
  constructor() {
    super("failed");
  }
}

/** Read values. */
export class Client {
  private readonly cache = new Map<string, number>();

  /** Return one value. */
  async value(key: string): Promise<number> {
    return this.read(key);
  }

  private read(key: string): number {
    const found = this.cache.get(key);
    if (found === undefined) throw new Failure();
    return found;
  }

  get size(): number {
    return this.cache.size;
  }

  set size(value: number) {
    this.cache.clear();
  }

  unused(): void {}
}

export class Legend implements MapLibre.IControl {
  onAdd(): HTMLElement {
    return document.createElement("div");
  }

  onRemove(): void {}
}

export const client = new Client();
"""

# Python code whose calls through objects of unknown type share names with the methods.
TOOL = """\
\"\"\"Call methods of unknown objects.\"\"\"


class Box:
    \"\"\"Hold nothing.\"\"\"

    def unused(self) -> None:
        \"\"\"Only the main guard calls this.\"\"\"


def value() -> int:
    \"\"\"Nothing in Python calls this.\"\"\"
    return 1


def run(box) -> None:
    \"\"\"Call a method of an object of unknown type.\"\"\"
    box.unused()


if __name__ == "__main__":
    run(Box())
"""

CLASS_FILES = WEB_FILES | {
    "web/src/lib/client.ts": CLIENT,
    "web/src/use.ts": (
        'import { client, Legend } from "./lib/client";\n'
        "\n"
        "export const legend = new Legend();\n"
        'void client.value("a");\n'
    ),
    "web/src/lib/strict.ts": (
        'import * as client from "./client";\n\nexport class Strict extends client.Client {}\n'
    ),
    "tool.py": TOOL,
}
CLASS_ENTRIES = ("web/src/main.tsx", "web/vite.config.ts", "web/src/use.ts")


def _config(**changes: Any) -> AnalysisConfig:
    """Return the settings with the example project as the only TypeScript project."""

    settings: dict[str, Any] = {
        "dependents": (),
        "languages": ("python", "typescript"),
        "typescript_projects": ("web",),
        "typescript_entrypoints": ("web/src/main.tsx", "web/vite.config.ts"),
    }
    return replace(load_config(), **(settings | changes))


@pytest.fixture
def web_index(tmp_path: Path, git_repository: GitRepository) -> CodeIndex:
    """Index the example TypeScript project."""

    return build_index(git_repository(tmp_path, WEB_FILES), _config())


def _edges(index: CodeIndex) -> set[tuple[str, str, str]]:
    """Return each reference as a caller, callee, and kind."""

    return {(ref["caller"], ref["callee"], ref["kind"]) for ref in index.references}


def test_typescript_symbols_have_the_fields_of_python_symbols(web_index: CodeIndex) -> None:
    """Record each top-level declaration with its kind, place, signature, and JSDoc."""

    symbols = {row["symbol_id"]: row for row in web_index.symbols}

    assert web_index.failures == []
    button = symbols["web.src.components.Button:Button"]
    assert button["language"] == "typescript"
    assert button["kind"] == "function"
    assert button["module"] == "web.src.components.Button"
    assert button["parent"] == "web.src.components.Button"
    assert button["file"] == "web/src/components/Button.tsx"
    assert (button["start_line"], button["end_line"]) == (4, 4)
    assert button["signature"].startswith("export const Button = ({ label }: ButtonProps)")
    assert button["docstring"] == "A button with a label."
    assert len(button["code_hash"]) == len(button["source_hash"]) == 16
    assert symbols["web.src.components.Button:ButtonProps"]["kind"] == "type"
    assert symbols["web.src.App"]["docstring"] == "The page of the application."
    assert symbols["web.src.dead"]["docstring"] == "Nothing uses this file."
    assert symbols["web.src.dead:dead"]["docstring"] == ""
    assert symbols["web.src.App:Dialog"]["kind"] == "variable"
    assert symbols["web.src.components.Dialog:Dialog"]["kind"] == "function"
    assert symbols["web.src.main"]["runs_on_import"] is True
    assert symbols["web.src.vite-env"]["runs_on_import"] is True
    assert symbols["web.src.dead"]["runs_on_import"] is False


@pytest.fixture
def class_index(tmp_path: Path, git_repository: GitRepository) -> CodeIndex:
    """Index the example TypeScript project with its classes."""

    config = _config(typescript_entrypoints=CLASS_ENTRIES)
    return build_index(git_repository(tmp_path, CLASS_FILES), config)


def test_typescript_methods_have_the_fields_of_python_methods(class_index: CodeIndex) -> None:
    """Record each method below its class, and name a second accessor as a variant."""

    symbols = {row["symbol_id"]: row for row in class_index.symbols}

    assert class_index.failures == []
    value = symbols["web.src.lib.client:Client.value"]
    assert value["kind"] == "method"
    assert value["name"] == "value"
    assert value["qualname"] == "Client.value"
    assert value["parent"] == "web.src.lib.client:Client"
    assert value["module"] == "web.src.lib.client"
    assert (value["start_line"], value["end_line"]) == (14, 16)
    assert value["signature"] == "async value(key: string): Promise<number> {"
    assert value["docstring"] == "Return one value."
    assert len(value["code_hash"]) == len(value["source_hash"]) == 16
    assert symbols["web.src.lib.client:Failure.constructor"]["kind"] == "method"
    assert symbols["web.src.lib.client:Client.size"]["variant_of"] is None
    assert symbols["web.src.lib.client:Client.size@28"]["variant_of"] == (
        "web.src.lib.client:Client.size"
    )
    assert symbols["web.src.lib.client:Client"]["docstring"] == "Read values."
    assert symbols["web.src.lib.client:Failure"]["bases"] == ["Error"]
    assert symbols["web.src.lib.client:Legend"]["bases"] == ["MapLibre.IControl"]
    assert symbols["web.src.lib.strict:Strict"]["bases"] == ["web.src.lib.client:Client"]


def test_typescript_method_references_follow_this_and_unknown_objects(
    class_index: CodeIndex,
) -> None:
    """Attribute the uses in a method to it, and link calls through objects by name."""

    edges = _edges(class_index)

    assert (
        "web.src.lib.client:Client.value",
        "web.src.lib.client:Client.read",
        "call",
    ) in edges
    assert ("web.src.lib.client:Client.read", "web.src.lib.client:Failure", "call") in edges
    assert ("web.src.use", "web.src.lib.client:client", "call") in edges
    assert ("web.src.use", "?.value", "call") in edges
    assert ("web.src.lib.client:Client.size", "?.size", "read") in edges
    assert not any(callee == "?.get" for _, callee, _ in edges)


def test_typescript_methods_live_as_their_callers_and_bases_say(
    class_index: CodeIndex,
) -> None:
    """Keep called methods, constructors, and methods of outside bases; report the rest.

    A call through an object of unknown type reaches only the methods of its own language.
    """

    config = _config(typescript_entrypoints=CLASS_ENTRIES)
    found = find_orphans(class_index.symbols, class_index.references, config)

    assert {row["symbol_id"] for row in found} == {
        "web.src.components.Button:unusedButton",
        "web.src.dead",
        "web.src.lib.more:triple",
        "web.src.lib.client:Client.size",
        "web.src.lib.client:Client.unused",
        "web.src.lib.strict",
        "tool:value",
    }


def test_a_class_keeps_its_code_hash_with_its_methods_indexed(
    tmp_path: Path, git_repository: GitRepository
) -> None:
    """Hash a class with its methods, so a method change also changes the class hash."""

    config = _config(typescript_entrypoints=CLASS_ENTRIES)
    before = build_index(git_repository(tmp_path / "a", CLASS_FILES), config)
    changed = dict(CLASS_FILES)
    changed["web/src/lib/client.ts"] = CLIENT.replace(
        "unused(): void {}", "unused(): void {\n    return;\n  }"
    )
    after = build_index(git_repository(tmp_path / "b", changed), config)

    def code_hash(index: CodeIndex, symbol_id: str) -> str:
        return next(row["code_hash"] for row in index.symbols if row["symbol_id"] == symbol_id)

    for symbol_id in ("web.src.lib.client:Client", "web.src.lib.client:Client.unused"):
        assert code_hash(before, symbol_id) != code_hash(after, symbol_id)
    assert code_hash(before, "web.src.lib.client:Client.value") == code_hash(
        after, "web.src.lib.client:Client.value"
    )


def test_typescript_references_follow_imports_aliases_and_reexports(
    web_index: CodeIndex,
) -> None:
    """Resolve relative and ``@/`` imports, namespace members, re-exports, and lazy imports."""

    edges = _edges(web_index)

    assert ("web.src.main", "web.src.App", "import") in edges
    assert ("web.src.main:page", "web.src.App:App", "call") in edges
    assert ("web.src.main", "web.src.main:page", "read") in edges
    assert ("web.src.App:App", "web.src.components.Button:Button", "call") in edges
    assert ("web.src.App:App", "web.src.lib.math:double", "call") in edges
    assert ("web.src.App:Dialog", "web.src.components.Dialog:Dialog", "call") in edges
    assert ("web.src.App:App", "web.src.App:Dialog", "call") in edges
    assert (
        "web.src.components.Button:Button",
        "web.src.components.Button:ButtonProps",
        "read",
    ) in edges
    assert ("web.src.lib.math", "web.src.lib.more", "import") in edges
    assert not any(callee.startswith("?.") for _, callee, _ in edges)


def test_typescript_orphans_start_from_the_configured_entry_files(
    tmp_path: Path, git_repository: GitRepository
) -> None:
    """Keep the code that the entry files reach, and report the rest."""

    config = _config()
    index = build_index(git_repository(tmp_path, WEB_FILES), config)
    found = find_orphans(index.symbols, index.references, config)

    assert {row["symbol_id"] for row in found} == {
        "web.src.components.Button:unusedButton",
        "web.src.dead",
        "web.src.lib.more:triple",
    }


def test_a_review_batch_shows_typescript_source_as_typescript(
    tmp_path: Path, git_repository: GitRepository
) -> None:
    """Mark the source of a TypeScript orphan with the language of its file."""

    config = _config()
    root = git_repository(tmp_path / "repo", WEB_FILES)
    index = build_index(root, config)
    output = tmp_path / "analysis"
    write_index(index, output, commit="example")
    write_jsonl(
        output / "orphans.jsonl", find_orphans(index.symbols, index.references, config)
    )

    paths = write_batches(
        root, output, tmp_path / "decisions.jsonl", batch_size=8, source_lines=40
    )

    text = "\n".join(path.read_text(encoding="utf-8") for path in paths)
    assert "```tsx\nexport function unusedButton() {" in text
    assert "```ts\nexport function triple(x: number) {" in text
    assert "```python" not in text


def test_a_typescript_code_hash_ignores_format_and_comments(
    tmp_path: Path, git_repository: GitRepository
) -> None:
    """Keep the code hash when only the format or a comment of a declaration changes."""

    before = build_index(git_repository(tmp_path / "a", WEB_FILES), _config())
    changed = dict(WEB_FILES)
    changed["web/src/lib/more.ts"] = (
        "// Three times.\nexport function triple( x : number )\n{\n  return x*3\n}\n"
    )
    after = build_index(git_repository(tmp_path / "b", changed), _config())

    def code_hash(index: CodeIndex) -> str:
        return next(
            row["code_hash"]
            for row in index.symbols
            if row["symbol_id"] == "web.src.lib.more:triple"
        )

    assert code_hash(before) == code_hash(after)


def test_the_index_reads_only_python_by_default(
    tmp_path: Path, git_repository: GitRepository
) -> None:
    """Leave TypeScript projects and shell scripts out unless ``languages`` names them."""

    settings = tmp_path / "analysis.toml"
    text = (Path(__file__).parents[3] / "dev/analysis/analysis.toml").read_text()
    line = 'languages = ["python", "typescript", "shell"]\n'
    assert line in text
    settings.write_text(text.replace(line, ""))
    files = {
        **WEB_FILES,
        "web/build.sh": "#!/bin/bash\nbuild() {\n  npm run build\n}\nbuild\n",
    }

    config = replace(load_config(settings), dependents=())
    index = build_index(git_repository(tmp_path / "repo", files), config)

    assert config.languages == ("python",)
    assert not any(row["language"] in {"typescript", "shell"} for row in index.symbols)


def test_a_typescript_file_that_does_not_parse_is_a_failure(
    tmp_path: Path, git_repository: GitRepository
) -> None:
    """Name the file that the parser refused, and index the other files."""

    files = dict(WEB_FILES)
    files["web/src/broken.ts"] = "export function (\n"

    index = build_index(git_repository(tmp_path, files), _config())

    assert [failure["file"] for failure in index.failures] == ["web/src/broken.ts"]
    assert any(row["symbol_id"] == "web.src.App:App" for row in index.symbols)


def test_a_language_without_a_reader_stops_the_settings(tmp_path: Path) -> None:
    """Refuse a ``languages`` value that the index cannot read, and name it."""

    settings = tmp_path / "analysis.toml"
    text = (Path(__file__).parents[3] / "dev/analysis/analysis.toml").read_text()
    line = 'languages = ["python", "typescript", "shell"]'
    assert line in text
    settings.write_text(text.replace(line, 'languages = ["python", "ruby"]'))

    with pytest.raises(ValueError, match="unknown languages: ruby"):
        load_config(settings)


def test_an_entry_file_outside_the_projects_is_a_failure(
    tmp_path: Path, git_repository: GitRepository
) -> None:
    """Name a configured entry file that the index does not read, so a typo does not hide."""

    config = _config(typescript_entrypoints=("web/src/main.tsx", "web/src/mian.tsx"))

    index = build_index(git_repository(tmp_path, WEB_FILES), config)

    assert index.failures == [
        {"file": "web/src/mian.tsx", "error": "the entry file is not in a TypeScript project"}
    ]


def test_a_facts_script_that_fails_is_a_failure(
    tmp_path: Path, git_repository: GitRepository, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Name the facts script when Node stops, and keep the Python records."""

    monkeypatch.setattr(typescript_symbols, "FACTS_SCRIPT", tmp_path / "gone.mjs")
    files = dict(WEB_FILES)
    files["web/tool.py"] = "def tool():\n    return 1\n"

    index = build_index(git_repository(tmp_path / "repo", files), _config())

    assert [failure["file"] for failure in index.failures] == ["gone.mjs"]
    assert index.failures[0]["error"]
    assert {row["language"] for row in index.symbols} == {"python"}
