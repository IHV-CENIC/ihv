"""Render reviewed report content to Markdown or native Google Docs requests.

The content JSON contains a title and ordered blocks. Blocks can be paragraphs,
headings, bullet lists, tables, or figures. Narrative remains a reviewed input.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def utf16_length(text: str) -> int:
    """Use Google Docs' indexing convention for non-ASCII report text."""
    return len(text.encode("utf-16-le")) // 2


def markdown(content: dict) -> str:
    """Keep figures portable with paths relative to the report folder."""
    parts = [f"# {content['title']}", content.get("subtitle", "")]
    for block in content["blocks"]:
        kind = block["kind"]
        if kind == "heading":
            parts.append("#" * (block.get("level", 1) + 1) + " " + block["text"])
        elif kind == "paragraph":
            parts.append(
                f"[{block['text']}]({block['url']})" if block.get("url") else block["text"]
            )
        elif kind == "bullets":
            parts.append("\n".join("- " + item for item in block["items"]))
        elif kind == "table":
            rows = block["rows"]

            def escape(value):
                return str(value).replace("|", "\\|").replace("\n", " ")

            parts.append(
                "\n".join(
                    [
                        "| " + " | ".join(map(escape, rows[0])) + " |",
                        "| " + " | ".join(["---"] * len(rows[0])) + " |",
                        *["| " + " | ".join(map(escape, row)) + " |" for row in rows[1:]],
                    ]
                )
            )
        elif kind == "figure":
            parts.append(f"![{block['caption']}]({block['path']})\n\n{block['caption']}")
        else:
            raise ValueError(f"Unsupported content block: {kind}")
    return "\n\n".join(p for p in parts if p) + "\n"


def document_requests(content: dict, tab_id: str) -> dict:
    """Compose initial native text, styles, and table slots without opaque HTML."""
    text = ""
    styles: list[dict] = []
    lists: list[dict] = []
    tables: list[dict] = []

    def append(value, style="NORMAL_TEXT", page_break=False, keep_lines=True):
        nonlocal text
        start = 1 + utf16_length(text)
        text += value + "\n"
        end = 1 + utf16_length(text)
        span = dict(startIndex=start, endIndex=end, tabId=tab_id)
        para = dict(namedStyleType=style, keepLinesTogether=keep_lines)
        if style.startswith("HEADING_"):
            para["keepWithNext"] = True
        if page_break:
            para["pageBreakBefore"] = True
        styles.append(
            dict(
                updateParagraphStyle=dict(
                    range=span, paragraphStyle=para, fields=",".join(para)
                )
            )
        )
        sizes = {"TITLE": 22, "SUBTITLE": 13, "HEADING_1": 18, "HEADING_2": 16}
        if style in sizes:
            styles.append(
                dict(
                    updateTextStyle=dict(
                        range=dict(startIndex=start, endIndex=end - 1, tabId=tab_id),
                        textStyle=dict(fontSize=dict(magnitude=sizes[style], unit="PT")),
                        fields="fontSize",
                    )
                )
            )
        return span

    append(content["title"], "TITLE")
    if content.get("subtitle"):
        append(content["subtitle"], "SUBTITLE")
    for block in content["blocks"]:
        kind = block["kind"]
        if kind == "heading":
            append(
                block["text"],
                f"HEADING_{min(block.get('level', 1), 2)}",
                block.get("page_break", False),
            )
        elif kind == "paragraph":
            span = append(block["text"], keep_lines=not block.get("url"))
            if block.get("url"):
                styles.append(
                    dict(
                        updateTextStyle=dict(
                            range=dict(
                                startIndex=span["startIndex"],
                                endIndex=span["endIndex"] - 1,
                                tabId=tab_id,
                            ),
                            textStyle=dict(link=dict(url=block["url"])),
                            fields="link",
                        )
                    )
                )
        elif kind == "bullets":
            span = append("\n".join(block["items"]))
            lists.append(
                dict(
                    createParagraphBullets=dict(
                        range=span, bulletPreset="BULLET_DISC_CIRCLE_SQUARE"
                    )
                )
            )
        elif kind == "table":
            marker = f"[[TABLE_{len(tables)}]]"
            span = append(marker)
            tables.append(
                dict(marker=marker, startIndex=span["startIndex"], rows=block["rows"])
            )
        elif kind == "figure":
            # The Sheets route inserts source-linked native charts through Google Docs UI.
            append(block.get("sheets_caption", block["caption"]))
        else:
            raise ValueError(f"Unsupported content block: {kind}")
    requests = [
        dict(insertText=dict(location=dict(index=1, tabId=tab_id), text=text)),
        dict(
            updateParagraphStyle=dict(
                range=dict(startIndex=1, endIndex=1 + utf16_length(text), tabId=tab_id),
                paragraphStyle=dict(
                    spaceAbove=dict(magnitude=0, unit="PT"),
                    spaceBelow=dict(magnitude=6, unit="PT"),
                ),
                fields="spaceAbove,spaceBelow",
            )
        ),
        *styles,
        *lists,
    ]
    for table in reversed(tables):
        start = table["startIndex"]
        requests.extend(
            [
                dict(
                    deleteContentRange=dict(
                        range=dict(
                            startIndex=start,
                            endIndex=start + utf16_length(table["marker"]),
                            tabId=tab_id,
                        )
                    )
                ),
                dict(
                    insertTable=dict(
                        rows=len(table["rows"]),
                        columns=len(table["rows"][0]),
                        location=dict(index=start, tabId=tab_id),
                    )
                ),
            ]
        )
    return dict(requests=requests, tables=tables, content=content)


def table_requests(plan: dict, document: dict, tab_id: str) -> list[dict]:
    """Fill table cells at indexes read from the native document, in reverse order."""
    tabs = []

    def visit(items):
        for item in items:
            tabs.append(item)
            visit(item.get("childTabs", []))

    visit(document.get("tabs", []))
    tab = next(
        t for t in tabs if t.get("tabId", t.get("tabProperties", {}).get("tabId")) == tab_id
    )
    body = tab.get("body", tab.get("documentTab", {}).get("body", {}))
    native_elements = [x for x in body["content"] if "table" in x]
    native = [x["table"] for x in native_elements]
    if len(native) != len(plan["tables"]):
        raise ValueError("Native table count does not match the report plan.")
    inserts = []
    for table, planned in zip(native, plan["tables"]):
        if len(table["tableRows"]) != len(planned["rows"]):
            raise ValueError("Native table dimensions changed.")
        for row_index, row in enumerate(table["tableRows"]):
            for col_index, cell in enumerate(row["tableCells"]):
                paragraph = next(p for p in cell["content"] if "paragraph" in p)
                inserts.append(
                    (
                        paragraph["startIndex"],
                        str(planned["rows"][row_index][col_index]),
                        row_index == 0,
                        paragraph["endIndex"] - 1,
                    )
                )
    requests = [
        dict(
            pinTableHeaderRows=dict(
                tableStartLocation=dict(index=x["startIndex"], tabId=tab_id),
                pinnedHeaderRowsCount=1,
            )
        )
        for x in native_elements
    ]
    requests.extend(
        dict(
            updateTableRowStyle=dict(
                tableStartLocation=dict(index=x["startIndex"], tabId=tab_id),
                tableRowStyle=dict(preventOverflow=True),
                fields="preventOverflow",
            )
        )
        for x in native_elements
    )
    for index, text, header, old_end in sorted(inserts, reverse=True):
        if old_end > index:
            requests.append(
                dict(
                    deleteContentRange=dict(
                        range=dict(startIndex=index, endIndex=old_end, tabId=tab_id)
                    )
                )
            )
        if not text:
            continue
        requests.append(
            dict(insertText=dict(location=dict(index=index, tabId=tab_id), text=text))
        )
        requests.append(
            dict(
                updateTextStyle=dict(
                    range=dict(
                        startIndex=index, endIndex=index + utf16_length(text), tabId=tab_id
                    ),
                    textStyle=dict(fontSize=dict(magnitude=9, unit="PT"), bold=header),
                    fields="fontSize,bold",
                )
            )
        )
    return requests


def main() -> None:
    """Assemble reviewed content, or populate table cells after native readback."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--content", type=Path)
    parser.add_argument("--tables", type=Path)
    parser.add_argument("--format", choices=["markdown", "google-docs"], default="markdown")
    parser.add_argument("--tab-id")
    parser.add_argument("--table-plan", type=Path)
    parser.add_argument("--document", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    result: dict | list[dict]
    if args.table_plan:
        if not args.document or not args.tab_id:
            parser.error("Table population requires --document and --tab-id.")
        result = table_requests(
            json.loads(args.table_plan.read_text()),
            json.loads(args.document.read_text()),
            args.tab_id,
        )
    else:
        if not args.content:
            parser.error("Use --content.")
        content = json.loads(args.content.read_text())
        tables = json.loads(args.tables.read_text()) if args.tables else {}
        content["blocks"] = [
            tables[b["name"]] if b["kind"] == "table_ref" else b for b in content["blocks"]
        ]
        if args.format == "markdown":
            args.output.write_text(markdown(content))
            return
        if not args.tab_id:
            parser.error("Google Docs requests require --tab-id.")
        result = document_requests(content, args.tab_id)
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
