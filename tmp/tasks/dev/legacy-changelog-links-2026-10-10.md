# Historical changelog link closeout

Date: 2026-10-10

## Result

Convert 180 broken links to 63 retired paths into historical code spans. The dated archive
preserves each path and every heading. One different link label also retains its full
historical target. No retired code returns to the repository.

An exact replacement check proves that all other bytes remain unchanged, apart from one new
context sentence. This proof includes code blocks, dates, commands, and recorded facts. All 323
other Markdown links remain unchanged. The remaining relative targets all exist.

## Verification

The known-span replacement, heading check, other-link comparison, and remaining-target check
pass. Prettier reports no change after the edit.

The raw archive score changes from 3.27 to 3.29. The old linter input counted Markdown file
paths as prose words. The new code spans exclude those same machine paths. The first raw score
assertion therefore failed. With the same path exclusion in both versions, both scores are
3.29. The new context sentence scores 0.00. Existing prose debt and punctuation remain intact.
The archive suffix stays outside the changed-prose checker.

`direnv exec . make lint` passes with the archive edit and both closeout records. Semantic
review is not required for this mechanical markup edit. The exact span proof limits the change
to known broken references and the checked context sentence. No runtime, interface, or recovery
behavior changes.

## Evidence and ownership

The slice owns `CHANGELOG.md.bak`, TODO, changelog, and this record. It preserves all prior
local changes. Scratch evidence is `/tmp/ihv-legacy-changelog-links-20261010/`. The immutable
baseline, original missing-link list, verification script, and hash receipt retain the full
before-and-after proof.
