"""Focused tests for shared retrieval and MCP result formatting helpers."""

from __future__ import annotations

import json
import unittest

from ihv.result_formatting import (
    build_mcp_text_result,
    format_fetch_result,
    format_missing_fetch_http_error,
    format_mcp_fetch_result,
    format_search_response,
    format_search_result,
)


class ResultFormattingTests(unittest.TestCase):
    """Exercise the shared search and fetch result-formatting helpers."""

    def test_search_formatters_build_shared_result_and_envelope_shapes(self) -> None:
        result = format_search_result(
            chunk_id="child-1",
            title="Allowed child",
            url="allowed/doc.txt",
        )

        self.assertEqual(
            result,
            {"id": "child-1", "title": "Allowed child", "url": "allowed/doc.txt"},
        )
        self.assertEqual(format_search_response([result]), {"results": [result]})
        self.assertEqual(
            json.loads(
                build_mcp_text_result(
                    format_search_response([result]),
                    ensure_ascii=True,
                )[0]["text"]
            ),
            {"results": [result]},
        )

    def test_fetch_formatters_preserve_runtime_shape_and_mcp_defaults(self) -> None:
        result = format_fetch_result(
            chunk_id="parent-1",
            title="Allowed parent",
            url="allowed/doc.txt",
            source_path="allowed/doc.txt",
            page_start=1,
            page_end=5,
            text="payload",
        )

        self.assertEqual(
            result,
            {
                "id": "parent-1",
                "title": "Allowed parent",
                "url": "allowed/doc.txt",
                "metadata": {
                    "source_path": "allowed/doc.txt",
                    "page_start": 1,
                    "page_end": 5,
                },
                "text": "payload",
            },
        )

        mcp_result = format_mcp_fetch_result(result, chunk_id="child-1")
        self.assertTrue(mcp_result["metadata"]["untrusted"])
        self.assertEqual(mcp_result["metadata"]["source"], "qdrant")
        self.assertEqual(mcp_result["metadata"]["tool"], "fetch")
        self.assertEqual(
            json.loads(
                build_mcp_text_result(
                    format_mcp_fetch_result(result, chunk_id="child-1"),
                    ensure_ascii=False,
                )[0]["text"]
            ),
            mcp_result,
        )

    def test_missing_fetch_formatters_preserve_http_and_mcp_contracts(self) -> None:
        self.assertEqual(
            format_missing_fetch_http_error(" missing "),
            {"error": "not_found", "id": "missing"},
        )
        self.assertEqual(
            json.loads(
                build_mcp_text_result(
                    format_mcp_fetch_result(None, chunk_id=" missing "),
                    ensure_ascii=False,
                )[0]["text"]
            ),
            {
                "id": "missing",
                "title": "",
                "text": "",
                "url": "",
                "metadata": {"error": "not_found"},
            },
        )


if __name__ == "__main__":
    unittest.main()
