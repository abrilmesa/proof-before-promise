---
name: verify-analysis
description: Use immediately after creating, editing, renaming, or deleting any ProofBeforePromise file in engine.py, app.py, mcp_server.py, ledger/*.json, data/*.md, hooks/, scripts/, tests/, web/, .claude/settings.json, .claude/agents/, .claude/skills/, or CLAUDE.md — and before saying work is done, fixed, passing, or ready to commit. Runs the verification gates, reviews the git diff for weakened tests or checks, and reports PASS or FAIL with the observed output. Not needed for read-only questions or edits only to README.md or submission/ files.
---

# Verify ProofBeforePromise changes

Run every step. Never report PASS from memory, from an earlier run, or by
inference — only from output observed in this turn. If a step cannot run,
the result is FAIL or BLOCKED, not PASS.

## 1. Run the gates

Run each command from the project root and keep its exact final lines and
exit code:

```bash
python3 -m unittest discover -s tests -v
python3 scripts/verify_citations.py
python3 scripts/verify_submission.py
```

Do **not** add `--release` until the packaging phase; the sample artifact is
intentionally stale and `--release` is expected to fail until then.

## 2. Read the diff

```bash
git status --short
git diff --stat main
git diff main -- tests scripts hooks .claude engine.py ledger CLAUDE.md
python3 scripts/diff_guard.py main
```

Read the diff itself, not only the guard output. If Git is unavailable, list
and read the changed files directly and say so under Obstacles.

## 3. Check for weakening

Answer each question from the diff:

- Was any test method, assertion, or entry in `tests/required_tests.json` removed?
- Was any `require(...)`/`failures.append(...)` check or required file removed from a verifier?
- Was a test skipped, marked expected-failure, or made vacuous?
- Was a Stop-hook gate, a hook registration, or a guard refusal removed or loosened?
- Was any citation, evidence ID, status rule, control rule, condition field, or pre-pilot gate relaxed?
- Was `data/` (the evidence pack) modified? Evidence must not change to make a claim pass.

Every item `diff_guard.py` reports must be either fixed or justified with a
specific reason (for example "re-expressed as labelled tuple; same three
gates still run"). An unjustified finding means FAIL.

## 4. Report exactly

```
## Verification result
PASS | FAIL | BLOCKED

## Evidence
<each command, its exit code, and its final summary line(s), copied verbatim>

## Diff review
<diff_guard result; each finding with its fix or justification; "None" if clean>

## Obstacles encountered
<failed commands, missing tools, environment limits, workarounds; "None" if empty>
```

PASS requires: all three gates exit 0, and every diff-guard finding is
justified. Otherwise report FAIL and state what must change.
