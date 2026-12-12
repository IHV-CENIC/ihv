"""Verify source-preserving literal formatting across Python string syntax."""

import ast

from dev.tools.format_python_literals import wrap_literals


def test_wrap_preserves_escapes_and_unicode_values() -> None:
    """Formatting must retain the exact value, including regex escapes and Unicode."""
    value = 'quote" slash\\ newline\n café ' * 8
    source = f"value = {value!r}\n"
    result = wrap_literals(source)
    assert result != source
    assert ast.dump(ast.parse(result)) == ast.dump(ast.parse(source))
    assert max(map(len, result.splitlines())) <= 95


def test_adjacent_literals_and_docstrings_remain_valid() -> None:
    """Handle legal implicit concatenation without adding invalid parentheses."""
    source = repr("documentation " * 20) + "\nx = ('prefix' " + repr("value " * 30) + ")\n"
    result = wrap_literals(source)
    assert ast.dump(ast.parse(result)) == ast.dump(ast.parse(source))
    assert ast.get_docstring(ast.parse(result)) == ast.get_docstring(ast.parse(source))


def test_fstring_expression_is_not_evaluated_or_rewritten() -> None:
    """Expression-bearing strings are outside constant-literal wrapping."""
    source = 'value = f"' + "padding " * 20 + '{undefined_name()}"\n'
    assert wrap_literals(source) == source


def test_multiline_embedded_code_retains_exact_text() -> None:
    """Wrapping an embedded script must retain newlines and indentation byte for byte."""
    source = "code = '''import json\nprint(" + repr("text " * 30) + ")\n'''\n"
    result = wrap_literals(source)
    assert result != source
    assert ast.dump(ast.parse(result)) == ast.dump(ast.parse(source))
