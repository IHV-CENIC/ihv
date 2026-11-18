# Regression comparisons

Use these tools when a change must preserve behavior across two implementations. Keep source
files in their owning directories. Write reports to `tmp/` when a historical record is useful.

## BM25

Compare a trusted baseline source file with a trusted candidate source file:

```sh
python ../mcp/dev/compare_bm25.py /path/to/before.py ../mcp/src/ihv/bm25.py
```

The comparison uses 51 corpus sizes, three scoring configurations, six queries, and five result
limits. It checks index statistics and 4,590 complete search results. Use `--seed` to select
another reproducible corpus. Both input files run as Python code. The tool creates no source or
bytecode files.

## Source and prose

Check executable Python structure after edits to comments or docstrings:

```sh
python dev/checks/check_source_preservation.py /path/to/before.py /path/to/after.py --kind python
```

Check command blocks, inline identifiers, links, and numbers after Markdown edits:

```sh
python dev/checks/check_prose_facts.py /path/to/before.md /path/to/after.md
```

These mechanical checks supplement review. They do not prove that all behavior or meaning is
unchanged.

## Exception handlers

Compare caught exception classes, bindings, and handler bodies:

```sh
python dev/regressions/compare_exception_handlers.py /path/to/before.py /path/to/after.py
```

The tool supports built-in exceptions and explicit imports from `json`, `subprocess`,
`urllib.error`, and `psycopg2`. It rejects shadowed names and dynamic expressions. It does not
execute either source file. This checks handler coverage and bodies, not surrounding control
flow or the rest of the module.

## Development audit reports

Use `python dev/tools/summarize_mypy.py LOG --depth 2` to group a Mypy log by subsystem and
error code. Use `python dev/tools/audit_source_documentation.py --root CHECKOUT` to report
source lengths and missing documentation. Set `--max-lines`, `--shell-min-lines`, or
`--shell-min-comments` to change the audit thresholds. Both tools leave source unchanged.
