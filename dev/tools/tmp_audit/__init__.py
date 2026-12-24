"""Report stale content in ``tmp/`` and plan or apply its guarded deletion.

``tmp/`` holds local task records, logs, captures, caches, and copies of the repository, as
[dev/TEMPORARY_FILES.md](../../TEMPORARY_FILES.md) says. It grows with each task. This command
sorts its content into units and classes, so that a cleanup reads the same facts each time. It
follows our [rules for deleting data](../../../storage/README.md#deleting-data).

Each module holds one role:

- ``walk``: the facts of one walk of a path, such as its size, its newest change, its
  capture-like files, and its repository copies.
- ``gitcheck``: the Git questions about a repository copy, such as the work that a deletion
  would lose, and the branch or remote that keeps its commits.
- ``names``: the files that name a path below ``tmp/`` or in a session scratchpad.
- ``plan``: the units and classes of ``tmp/``, the report, and the deletion plan.
- ``apply``: the checks of each plan entry before its deletion.
- ``cli``: the command line.

The plan step prints the SHA-256 sum of the plan file. ``--apply`` takes the plan and that sum
in ``--approve``, so it deletes only the plan that we approved, and only a plan of this
checkout.

Run it from the repository root::

    python3 -m dev.tools.tmp_audit --plan tmp/cleanup-plan.json
    python3 -m dev.tools.tmp_audit --apply tmp/cleanup-plan.json --approve SHA256

The first command prints the report, writes the plan, and prints its sum. Git cannot restore
an untracked file. Read the plan and get our approval for it before the second command.
"""
