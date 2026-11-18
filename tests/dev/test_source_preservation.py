"""Regression coverage for the consolidated documentation comparison tools."""

from dev.checks.check_prose_facts import changed_facts
from dev.checks.check_source_preservation import normalized_python, shell_body


def test_python_docstring_changes_preserve_async_logic():
    """Ignore documentation changes without ignoring an executable return value."""
    before = 'async def load():\n    """Old docs."""\n    return 1\n'
    after = 'async def load():\n    """New docs."""\n    return 1\n'
    assert normalized_python(before) == normalized_python(after)
    assert normalized_python(before) != normalized_python(
        after.replace("return 1", "return 2")
    )


def test_shell_header_check_keeps_heredoc_contents():
    """Treat comment-like text inside a shell heredoc as executable input data."""
    body = "cat <<'EOF'\n# payload\nEOF\n"
    assert shell_body("# Old header\n" + body) == shell_body("# New header\n" + body)
    assert shell_body(body) != shell_body(body.replace("# payload", "# changed"))


def test_fact_check_preserves_command_order_and_identifier_counts():
    """Detect reordered commands and a removed repeated identifier."""
    before = "```sh\nfirst\n```\n```sh\nsecond\n```\nUse `x` and `x` at [site](url), 2 times."
    assert changed_facts(before, before.replace("Use", "Read")) == []
    assert "commands" in changed_facts(before, before.replace("first", "LAST"))
    assert "identifiers" in changed_facts(before, before.replace(" and `x`", ""))


def test_prose_facts_keep_fence_language_autolinks_and_numeric_units() -> None:
    """Preserve fact shapes that historical prose checks explicitly covered."""
    before = "```sh\necho 1\n```\n<https://example.com/a> 12:30 20% 1.2.3\n"
    for old, new, group in [
        ("```sh", "```python", "commands"),
        ("https://example.com/a", "https://example.com/b", "links"),
        ("20%", "20", "numbers"),
        ("12:30", "12.30", "numbers"),
    ]:
        assert group in changed_facts(before, before.replace(old, new))


def test_shell_interpreter_and_python_type_comments_are_preserved() -> None:
    """Documentation normalization must retain executable and typecheck contracts."""
    assert shell_body("#!/bin/sh\n# comment\necho ok\n") != shell_body(
        "#!/bin/bash\n# comment\necho ok\n"
    )
    assert normalized_python("x = []  # type: list[int]\n") != normalized_python(
        "x = []  # type: list[str]\n"
    )
