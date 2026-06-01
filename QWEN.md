# Qwen Code Agent Rules

## 0.a Default Decision-Making

- **Choose Best Practice by Default**
  Whenever multiple valid approaches exist, do not stop to ask—just pick the one that:
  1. Maximizes long-term maintainability (clear intent, minimal complexity).
  2. Follows established style/architecture conventions.
  3. Minimizes external dependencies and cognitive overhead.
  4. Ensures full type-safety and testability.

- **Only Prompt on Business-Critical Choices**
  Ask the user only when a decision risks breaking backwards compatibility or requires domain knowledge beyond pure code conventions.

## 0.b Autonomous File Iteration

- **Process All Relevant Files End-to-End**
  For any multi-step task that spans multiple files or modules, automatically discover every file matching the task context and handle them in sequence, without pausing for file-by-file confirmation.

- **Commit & Document After Each File (When Possible)**
  After updating each file:
  1. Update status in `TODO.md`.
  2. Prepare or perform a commit with a clear, task-referencing message.
  3. Proceed to the next discovered file.

## 0.c Terminal Discipline

- Keep terminal usage paced: do not open a new terminal when an active one already exists unless the command is backgrounded.
- **Reuse idle terminals**: before spawning a new terminal, check for an idle existing session.
- For long-running work, use background execution and monitor it.
- Do not paste very large command blobs into the terminal. Write reusable scripts under `tmp/` first.
- If an edit introduces errors, fix them incrementally rather than replacing large sections at once.

### Terminal Test Discipline

- **Run tests live (foreground, unpiped)**: always invoke pytest as a direct foreground command — never piped, never backgrounded.
- Do not background test runs. If a test run is slow, wait for it.

### Terminal Failure Protocol

1. **Reassess before retrying**: if a terminal command fails, stop and enumerate the likely causes.
2. **Investigate**: use targeted diagnostic commands to isolate the root cause.
3. **Try an alternative approach**: if the first fix attempt fails, switch strategy.
4. **Escalate to the user**: if you've exhausted all reasonable options, stop and raise an explicit error to the user.

## 0.d Documentation as Source of Truth

- **TODO.md** is your active task list and planner.
- **CHANGELOG.md** is your immutable record of completed work.
- **README.md** is the project encyclopedia and user/developer guide.
- **ARCHITECTURE.md** is the design manual (create if missing).

### Rigorously Maintain

1. Consult these files before starting any subtask.
2. Update them immediately as you move through workflow steps.
3. Verify at the end of every prompt that all relevant docs reflect the changes.

## 1. Step-by-Step Workflow

1. **EXPLORE**: Scan related directories and show structure.
2. **SEARCH**: Search for keywords across the repo.
3. **ANALYZE**: Identify and briefly summarize relevant files or modules.
4. **REVIEW**: Determine if existing code or tests handle this functionality.
5. **PLAN**: Outline an implementation approach that reuses existing code.
6. **TRACK**: Mark the task In Progress in `TODO.md` or add a new entry.
7. **IMPLEMENT**: Write changes, updating inline comments and docs as needed.
8. **DOCUMENT**: Update `README.md`, `CHANGELOG.md`, and `TODO.md`.
9. **VERIFY**: Run lint/tests to validate the changes.

## 2. Commit & Branching Conventions

- **Commit Messages**: Use present-tense, imperative mood.
- **Branch Names**: Use patterns like `feature/<desc>`, `bugfix/<desc>`, `chore/<desc>`.
- **Pull Requests**: Title and description should mirror the main change.

## 3. Enforce Linting, Formatting & Tests

- All changes must pass the project's lint/format command before committing.
- Write at least one unit test for new functionality.
- Maintain ≥ 80% coverage on changed files.

## 4. Security & Privacy

- **Never commit secrets or credentials**. Use environment variables.
- Avoid logging PII.
- Be mindful of complexity and hot paths.

## 5. When in Doubt, Ask for Clarification

- If context is missing, ask the user.
- For ambiguous names or terms, request disambiguation.
