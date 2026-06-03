---
name: test
description: Run full test, lint & coverage workflow via Make targets
source: auto-skill
extracted_at: '2026-06-01T20:05:43.213Z'
---

# /test – Run Full Test, Lint & Coverage Workflow

> NOTE: Prefer this `/test` prompt when the primary job is getting the test/lint/coverage pipeline green. For broader refactor/analysis tasks, coordinate with `/code` and the LLM-assisted workflow in `.github/AGENT_WORKFLOW.md`.

**DO NOT RUN CONSOLE COMMANDS >1024 BYTES OR PTY HOST WILL CRASH**

## Workflow

### 0. Discover Makefile Targets (once per run)
- Read the `Makefile` to learn available targets/flags:
  - `make help`, `make -n`, or `make -qp` (if available).
- Prefer project-provided targets over tool-specific commands (e.g.: `make test`, `make lint`, `make fmt`, `make unit`, `make integration`, `make e2e`, `make coverage`).

### 1. Kickoff (choose one initial target from preflight scope)
- Determine changed-file scope first (for example `git diff --name-only` against your base).
- Choose exactly one initial target:
  - `make all` when scope is broad/cross-stack (backend + frontend, infra/CI, Docker, or multiple subsystems).
  - `make coverage` when scope is narrow and coverage-focused (tests or small module changes where branch coverage is the primary risk).
- Run only the selected target first. Do **not** automatically run the other target immediately after as a default second kickoff.
- Treat **warnings as failures**: enable "warnings-as-errors" or strict mode target if supported.
- Do **not** pause; if anything fails or produces warnings, go straight into diagnosis.

### 2. Diagnose & Resolve (iterate until green)
When `make all` surfaces issues:

- **Tests failing**
  - Identify root causes (flaky tests, API changes, outdated fixtures/mocks, logic regressions).
  - Use targeted Makefile commands for faster loops, e.g.: `make test`, `make unit`, `make integration`, `make e2e`.
  - Use file- or pattern-scoped test targets if provided (e.g., `make test FILE=path/to/test`).
  - Fix code/tests; re-run `make all` after each fix or small batch of fixes.

- **Lint/format/type errors or warnings**
  - Use Makefile targets to auto-fix or check: `make fmt`, `make lint`, `make typecheck` (names may vary).
  - Never add blanket ignore directives; fix root causes or use the project's documented minimal exceptions.
  - Re-run `make all` after each set of fixes.

- **Build/tooling warnings**
  - Resolve deprecations and noisy warnings where possible.
  - If a third-party warning cannot be cleaned up via supported configuration:
    - Document the exception (see §4) and link to an upstream issue if relevant.

### 3. Coverage: Ensure ≥ 80% on Changed Files
- Generate coverage using the Makefile target (e.g., `make coverage`), or rely on `make all` if it already produces a report.
- If **changed** file is < 80%:
  - Add/augment tests for missed branches, error paths, and edge cases.
  - Use any Makefile support for focused coverage runs (e.g., `make coverage FILE=...`).
  - Iterate until every changed file is ≥ 80%.
- Keep tests fast and deterministic; avoid brittle timing or network dependencies.

### 4. Update Core Docs (Keep in Lockstep with Changes)
When changing code/tests to get the pipeline green:

- **CHANGELOG.md**: Add an entry under today's date (or "Unreleased"), e.g., "Fix failing tests, resolve warnings, raise coverage for <module>."
- **TODO.md**: Add any follow-ups (e.g. "harden test X", "refactor flaky helper"). Mark progress on tasks tied to the fixes.
- **README.md**: Update test/run instructions if commands or workflows changed.
- **ARCHITECTURE.md**: Note any testing architecture or harness updates.
- **DEVELOPER.md**: Record testing conventions, strict/warnings policy, coverage thresholds, and Makefile targets relied on.
- If work touches the analysis pipeline (e.g., regenerating `/data/*.jsonl` or related tools), update `.github/AGENT_WORKFLOW.md` as needed.

### 5. Final Verification & Reporting
Confirm that running `make all` now:
- Passes all tests.
- Is lint/type/format clean with no warnings.
- Achieves ≥ 80% coverage on changed files.

If something is genuinely unfixable (external dependency, upstream bug):
- Add an inline code comment explaining the exception and link to the tracker.
- Note it in `CHANGELOG.md` with context and remediation plan.
- Proceed only if the project's policy allows such exceptions.

---

**Ground Rules**:
- **Start with one kickoff target** (`make all` or `make coverage`) chosen from changed-file preflight scope. No automatic back-to-back kickoff runs.
- **No confirmations**: proceed immediately to action without asking permission.
- **Warnings count as failures** unless the `Makefile` explicitly exempts them.
- **Prefer `make` targets** over direct tool invocations; fall back to raw commands only when necessary.
- **Docs are the source of truth**: keep `TODO.md`, `CHANGELOG.md`, `README.md`, `ARCHITECTURE.md`, `DEVELOPER.md`, and `.github/AGENT_WORKFLOW.md` in sync with what changed and how to reproduce it.
