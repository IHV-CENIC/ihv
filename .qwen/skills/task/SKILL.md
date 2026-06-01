---
name: task
description: Continue current task workflow (TODO-driven)
source: auto-skill
extracted_at: '2026-06-01T20:05:43.213Z'
---

# /task – Continue Current Task Workflow (TODO-driven)

> NOTE: For large, repo-wide code hygiene or analysis work (symbols, call graph, orphans, duplicates, shared modules), prefer the `/code` agent prompt and follow `.github/AGENT_WORKFLOW.md`. Use this `/task` prompt for general feature/bug/maintenance tasks anchored in `TODO.md`.

**DO NOT RUN CONSOLE COMMANDS >1024 BYTES OR PTY HOST WILL CRASH**

## Workflow

### 1. Identify & Locate Active Task
- Open `TODO.md`.
- Find the **very first** top-level checklist item (`[ ]` or `[/]`).
- Reply with:
  ```
  **Working on:** `[/] …` under <parent heading>
  ```
- Prepend `<!-- working-on: <task text> -->` at the top of `TODO.md` and mark that task `[/]` (in progress).
- **Then immediately move on**—do not wait for confirmation.

### 2. Preflight: Locate Affected Files
- Determine changed-file scope first (e.g., `git diff --name-only` against base).
- Search the repo for files this task touches (by filename patterns, folder conventions, or related symbols).
- List the files once in your response for human/agent visibility.
- **Then immediately move on**—do not ask "shall I start?"

### 3. Overcome Blockers with Quality-First Solutions
- If an obstacle arises, enumerate all reasonable approaches.
- Choose the option that maximizes:
  - Long-term maintainability.
  - Alignment with project conventions (`DEVELOPER.md`, `ARCHITECTURE.md`).
  - Testability and type-safety.
- If you must adopt a non-ideal workaround, document the rationale inline (comment) and in `TODO.md` as a follow-up item.

### 4. Implement & Verify
- Apply changes file by file, updating code, tests, and docs together.
- After updating a file:
  - Keep the current task as `[/]` (in progress) in `TODO.md`.
  - If appropriate in your environment, prepare or perform a commit with a clear, task-referencing message.
- Run the project's lint/tests (or Makefile targets) as needed to validate the changes.

### 5. Update Documentation & Changelogs
- **TODO.md**:
  - Change `[/]` → `[x]` when the task is done.
  - Remove the `<!-- working-on: … -->` tag if no longer applicable.
  - Add any follow-ups as new `[ ]` entries, marking `[/]` if they are your next focus.
- **CHANGELOG.md**:
  - Add a bullet under today's date (or "Unreleased") summarizing the change.
- **README.md** / **ARCHITECTURE.md**:
  - Update any affected examples, design notes, or usage instructions.
- If the task intersects with the LLM-assisted analysis tooling, ensure `.github/AGENT_WORKFLOW.md` remains accurate.

### 6. Audit & Advance
- Scan for top-level `[ ]` or `[/]` items in `TODO.md`.
- If there is a top-priority item:
  - Mark it `[/]` and loop this workflow.
- Otherwise, proceed to the next logical `[ ]` item.

### 7. Scan for Stubs & Placeholders
- Search the repo for typical placeholders: `// TODO`, `/* TODO */`, `@todo`, `FIXME`, etc.
- For each:
  - Decide to address it **now** or **later**.
  - If **now**: Add a top-level `[ ]` item in `TODO.md` (and mark `[/]` if starting immediately).
  - If **later**: Add rationale as a sub-bullet under your current task in `TODO.md`.

### 8. Wrap Up When Complete
- If there are **no** top-level `[ ]` or `[/]` items left in `TODO.md`:
  - Remove any lingering `<!-- working-on: … -->` comment.
  - Reply:
    ```
    Tasks complete—no remaining items in TODO.md.
    ```

---

**Ground Rules**:
- **NO CONFIRMATIONS**—after each instruction above, proceed immediately to action.
- Treat `TODO.md`, `CHANGELOG.md`, `README.md`, `ARCHITECTURE.md` as authoritative.
- Consult them before coding, update them as you move through workflow steps, and verify at the end of every prompt that all relevant docs reflect the changes.
