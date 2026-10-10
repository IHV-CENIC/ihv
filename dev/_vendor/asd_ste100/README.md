# asd_ste100 (vendored)

Prose scoring and changed-file prose checking for ASD-STE100 Simplified Technical English.

## Why the repository keeps a copy

The `asd-ste100` skill ships these scripts, but a skill lives in a home directory. The
repository keeps its own copy so that `make prose` and CI can check prose when nobody has
installed that skill.

## Source

- Upstream: the `asd-ste100` skill by Ege Chelebi, version 2.0.
- Reference: <https://www.skills.sh/woosal1337/blog/asd-ste100>
- License: MIT. See [LICENSE](LICENSE).

The MIT license covers this code and the text of the source skill. It does not cover the
ASD-STE100 specification. This project is unofficial, and no part of ASD endorses it.

## Contents

| File             | Purpose                                                    |
| ---------------- | ---------------------------------------------------------- |
| `ste-lint.py`    | Score one or more prose files, and optionally reply shape. |
| `check-prose.py` | Check changed prose against a threshold or a Git base.     |

## Updating

Copy both files from the installed skill, then restore the local patch below and run
`make prose`:

```sh
cp ~/.claude/skills/asd-ste100/scripts/{ste-lint.py,check-prose.py} \
  dev/_vendor/asd_ste100/
```

Keep `ste-lint.py` identical to the upstream skill. The local `check-prose.py` patch skips
automatic unstaged rename inference when callers supply `--rename OLD=NEW`. It preserves
explicit baseline scoring and ordinary rename discovery when no mappings are supplied. Supply
all unstaged rename mappings in that call. Unmapped new files have no inferred baseline. After
an update, run `tests/test_prose_rename.py` to verify this patch.

Repository lint rules do not apply here. `pyproject.toml` excludes this directory from Ruff,
and `dev/audit_python_maintainability.py` skips every `_vendor` path.

## Direct use

```sh
# Score one draft before it enters the repository.
python3 dev/_vendor/asd_ste100/ste-lint.py --fail-over 2.5 draft.md

# Score a reply, including the reply shape.
python3 dev/_vendor/asd_ste100/ste-lint.py --shape --fail-over 2.5 reply.md

# Strict mode for a procedure, runbook, safety text, or error message.
python3 dev/_vendor/asd_ste100/ste-lint.py --strict --fail-over 1.5 runbook.md
```
