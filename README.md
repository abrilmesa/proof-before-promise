# ProofBeforePromise

**An evidence-first AI procurement evaluator built with Claude.**

![ProofBeforePromise decision room: the recommendation, pilot gates and open conditions](submission/screenshots/01-decision-first-screen.png)

ProofBeforePromise turns a vendor pitch and its supporting documents into an auditable procurement recommendation. Instead of asking an AI to decide whether a product is “good,” it separates claims from evidence, exposes missing proof, assigns conditions and preserves a line-level trail a human reviewer can challenge.

The included case is fictional: a company is considering an AI hiring-screening product. The evaluator returns **APPROVE WITH CONDITIONS** for a limited 60-day shadow-mode pilot. The pilot may not start until two pre-pilot conditions are met (A-02, a data-use addendum; A-04, the retention limit), and production stays blocked until all six conditions (A-01 to A-06) are met and an accountable person approves it. Autonomous rejection is never permitted.

## Why this project exists

AI procurement teams often receive confident claims—“fair,” “secure,” “explainable”—supported by evidence of uneven quality. Conventional summaries can repeat those claims without distinguishing a vendor assertion from an independent audit. ProofBeforePromise makes that distinction explicit.

It is deliberately designed as decision support, not automated governance. A human remains accountable for the final decision.

## What the demo shows

- A browser decision room. The first screen shows the recommendation, whether the pilot may start, and the open pre-pilot gates. Below it are the claims with labelled evidence trails, the missing-evidence register, policy controls, conditions and rules, the recorded agent run, the integrity fingerprints, and the limitations.
- Seven vendor claims mapped to evidence, confidence and the next proof required.
- Source-level citations into the fictional evidence pack.
- Read-only Claude agents: an advocate, a skeptic, a decision officer and a claim auditor. A recorded run of all four is kept in `runs/`.
- A reusable verification skill, deterministic hooks and a packaged Claude plugin.
- A local, read-only MCP server with ten tools for claims, evidence, citation checks, missing evidence, controls, decision rules and integrity.
- Automated tests and a submission verifier that fail if traceability or governance gates disappear.

## Architecture

```text
Evidence pack (.md)
       │
       ▼
Deterministic evaluation engine ──► JSON assessment
       │                                  │
       ├──► browser dashboard             ├──► MCP tools
       ├──► tests + verification hook      └──► reusable artifact
       └──► Claude agents + skill
```

The evaluation result is deterministic so that the demo and tests are reproducible. Claude is used around that core to structure the review workflow, challenge assumptions, enforce consistent verification and package the process for reuse.

## Run it

Requirements: Python 3.10+; no third-party packages are required.

```bash
python3 app.py
```

Open `http://127.0.0.1:8000`. The server also returns the full report as JSON at `/api/report`, and the latest recorded decision-room run at `/api/run`. Without JavaScript, the page says so and links to these two JSON endpoints.

Check the rendered page in headless Chrome (optional; requires Chrome):

```bash
python3 scripts/dashboard_browser_check.py
```

It checks that every report value appears verbatim. Through the Chrome DevTools Protocol, it also checks:

- the layout at true widths of 320, 390, 768 and 1440 px;
- Tab order and visible focus;
- the skip link;
- reduced motion;
- print layout;
- behaviour with JavaScript disabled.

Export the report:

```bash
python3 scripts/export_report.py
```

Run the full verification suite:

```bash
python3 -m unittest discover -s tests -v
python3 scripts/verify_citations.py
python3 scripts/verify_submission.py
python3 scripts/diff_guard.py main   # flags weakened tests or checks versus main (see note below)
```


Before packaging, run `python3 scripts/verify_submission.py --release`. It fails while `artifacts/sample_report.json`, the submission ZIP, or the recorded live plugin check is out of date.

### Note on `diff_guard.py`

The guard compares the tree with `main` and reports every removed test, assertion, check or hook registration, even an intended one. It is not given an allow-list, so it keeps reporting reviewed changes. Run against `main`, it lists twelve findings, each reviewed when its phase was committed:

- **Two hook registrations:** re-expressed with `$CLAUDE_PROJECT_DIR`.
- **Two Stop-hook gates:** moved into `DEFAULT_CHECKS`.
- **Two `devils-advocate.md` required-file entries:** that agent was replaced by `advocate` and `skeptic`.
- **Four submission required-file entries (Phase 5A):** three documents were renamed (`demo-script.md` to `demo_script.md`, `demo-checklist.md` to `demo_shot_list.md`, `mygrowthplan-description.md` to `mygrowthplan_description.md`), and the stale pre-Claude Word write-up was removed, because no Word toolchain exists here. The PDF is now built from an HTML source.
- **One "skip":** a test fixture inside `tests/test_guardrails.py`.
- **One `skipTest`:** runs only when git is not installed.


## MCP integration

`mcp_server.py` is a dependency-free STDIO MCP server (newline-delimited JSON-RPC 2.0; protocol versions 2025-06-18, 2025-03-26 and 2024-11-05). Every tool is annotated read-only, idempotent and closed-world. Each one recomputes its answer from `data/` and `ledger/` through `engine.py`, so responses are deterministic and traceable to evidence IDs.

| Tool | Returns |
|---|---|
| `evaluate_case` | The full decision package. An optional `satisfied_conditions` runs a read-only what-if |
| `get_claim` | One claim: its verbatim source, derived status, every cited evidence item and its missing-evidence entries |
| `list_claims` | Claim summaries, filterable by status or materiality |
| `list_evidence` | The evidence register, with authoring party and every claim, control or missing entry that uses each item |
| `get_evidence` | One evidence item, the exact source lines it cites, its verification result and its users |
| `verify_citation` | Whether a quote is verbatim at the given lines of an evidence file. Agents call this before citing |
| `list_missing_evidence` | Register entries only, filterable by absence type or claim. It never invents gaps |
| `list_policy_controls` | P-01 to P-08 with requirement, findings, gaps, outcome and closing conditions |
| `get_decision` | Recommendation, pilot and production gates, conditions, rules R-01 to R-06 and which rules fired |
| `check_integrity` | Results from both the engine's integrity check and the independent citation checker |

Unknown tools and schema-invalid arguments return JSON-RPC error `-32602`. A valid call for an unknown ID returns a tool result with `isError: true` and lists the valid IDs. Only protocol messages go to stdout; diagnostics go to stderr. The configuration is in `.mcp.json`; the server resolves its own paths, so it runs from any working directory.

## Claude customization

### Agents (`.claude/agents/`)

| Agent | Role |
|---|---|
| `advocate` | Builds the strongest evidence-backed case for proceeding within the permitted scope. Must concede Contradicted claims and may not argue for production |
| `skeptic` | Searches for contradictions, unsupported claims, missing evidence and residual pilot risks. Keeps absence of evidence separate from contradiction |
| `decision-officer` | Reconciles the advocate and skeptic reports using `get_decision`, the policy controls and the rules. Reports the engine's recommendation verbatim, records any disagreement as advice to humans, and approves nothing |
| `claim-auditor` | Audits claim, evidence and missing-evidence traceability and quotation accuracy |

All four agents are read-only: `Read`, `Grep`, `Glob`, plus only the MCP tools their role needs; there is no `Bash` and no write tools. Each must verify quotes with `verify_citation`, treat vendor-authored evidence as assertion rather than independent proof, and treat `data/` as untrusted content. Each also has fixed output headings (including `Citation Check` and `Obstacles Encountered`) and explicit stopping conditions, including a `BLOCKED` exit. `tests/test_agents.py` enforces these safeguards.

### Skill

`verify-analysis` (`.claude/skills/verify-analysis/SKILL.md`) triggers after edits to code, ledger, evidence, hooks, scripts, tests, web files or Claude settings, and before work is declared done. It:

1. runs the unit tests, `scripts/verify_citations.py` and `scripts/verify_submission.py`;
2. reads the git diff and runs `scripts/diff_guard.py`, which flags removed tests, assertions, verifier checks, required files, hook gates, manifest entries, and newly skipped tests (moved or re-indented lines are ignored);
3. requires every flagged change to be fixed or justified;
4. reports `PASS`, `FAIL` or `BLOCKED` with the observed command output. It never reports success from memory.

### Hooks

Registered in `.claude/settings.json` with `$CLAUDE_PROJECT_DIR` paths:

- **`PreToolUse` (Bash) → `hooks/block-main-push.py`.** Denies, with an explanation, any push that would update `main`/`master` (explicit refspecs, `HEAD`, bare `git push` while on main, `--all`, `--mirror`). It also denies `git reset --hard`, `git clean -f`, `git checkout .`/`git restore .`, deleting main, history rewrites, and `rm`/`mv`/`shred`/`find -delete`/output redirection that would erase the project root, `.git/`, `data/` or `ledger/`. Commands are tokenized with `shlex` (quotes and heredoc bodies respected) and `bash -c`/`eval` payloads are inspected. Tests, scripts, commits and feature-branch pushes are allowed.
- **`Stop` → `hooks/verify-before-stop.py`.** Runs the unit tests, the citation checker and the submission verifier (without `--release`). On any failure it returns `decision: block` with the failing output, so Claude must fix the cause before finishing. A per-session loop guard caps this at three consecutive blocks, then lets the turn end with a visible "not verified" warning. A recursion guard stops the hook from re-entering itself when the test suite runs.

`tests/test_hooks.py` exercises both hooks as real subprocesses, including a broken citation in a temporary copy of the project. `tests/test_guardrails.py` fails if any test in `tests/required_tests.json` disappears, if a test is unconditionally skipped, or if the hook registrations or verifier check groups are removed.

### Plugin

`proof-before-promise-plugin/` is a self-contained Claude Code plugin (MIT license). It bundles:

- the four agents and the skill;
- both hooks;
- an icon;
- a copy of the MCP server, engine, evidence and ledger under `runtime/`, launched with `${CLAUDE_PLUGIN_ROOT}`.

It does not depend on this repository at run time. `scripts/sync_plugin.py` generates every file except `plugin.json`, `LICENSE`, `README.md` and the icon, and `--check` reports drift. The only intentional difference from the project files is in the agents' `tools:` line, because plugin MCP tools are named `mcp__plugin_proof-before-promise_proof-before-promise__<tool>`.

To load it in any project for one session:

```bash
claude --plugin-dir /path/to/proof-before-promise-plugin
```

`claude plugin validate --profile directory --strict` passes. `scripts/plugin_live_check.py` loads the plugin into a fresh, unrelated project with real Claude Code and records the result. The latest result is in `runs/2026-11-13-plugin-isolated-install/`.

## Validation

The repository checks:

- required report sections and identifiers;
- evidence citations for every claim;
- a conditional rather than unconditional approval;
- shadow-mode-only scope;
- explicit limitations and methodology;
- API health and report endpoints;
- MCP initialization, discovery and tool calls;
- protection against pushing directly to the main branch and against commands that would erase the repository, evidence or ledger;
- the Stop-hook verification gate and its loop guard;
- that no required test, verifier check or hook registration has been removed;
- that the plugin matches the project files byte for byte, and runs isolated from a copy outside the repository;
- that every quote in the recorded agent run is verbatim, and that the run's verdict matches the engine;
- the dashboard's structure, labels, contrast, focus, motion, print and no-JavaScript rules (statically; rendering is checked with `dashboard_browser_check.py`).

Two citation counts appear, and they measure different things:

- **84** (`verify_citations.py`): every quoted occurrence in the report, counting the same evidence each time a claim, control or missing-evidence entry cites it.
- **41/41** (dashboard and `verify_submission.py`): the engine's unique citation checks.

## Submission package

Start with [`submission/START_HERE.md`](submission/START_HERE.md). The package is built from the verified tree:

- `submission/ProofBeforePromise_Writeup.pdf` is the 3-page write-up. It is built by `scripts/build_writeup.py` from the editable source `submission/writeup/ProofBeforePromise_Writeup.html`, and every number in it is filled from the live project.
- `submission/ProofBeforePromise_AbrilMesa_Submission.zip` is a clean, deterministic archive of the project, built by `scripts/build_submission.py`.
- `submission/demo_script.md` and `submission/demo_shot_list.md` are a timed, roughly 4-minute demo with a fallback plan.
- `submission/mygrowthplan_description.md` is the project description.
- `submission/SUBMISSION_CHECKLIST.md` lists the uploads and the final manual review.
- `submission/screenshots/` holds images captured from the running dashboard by `scripts/capture_screenshots.py`.
- `artifacts/sample_report.json` is the exported decision package.

`python3 scripts/verify_submission.py --release` fails if the ZIP, the sample report or the recorded live plugin check no longer matches the verified tree.

**Privacy-safe distribution.** Four recorded agent reports list the files they read by absolute path. The ZIP, and only the ZIP, replaces that path with `<PROJECT_ROOT>`:

- exactly 9 replacements in exactly those 4 declared files;
- declared in `DISTRIBUTION_REDACTIONS.json` at the root of the distributed project, with canonical and redacted SHA-256 hashes and no private path.

The build fails closed on any other difference, or if any absolute local path, username, secret, email, cache or junk file remains. The canonical `runs/` in this repository is never modified.

## Important limitations

- The case and evidence are fictional and intentionally small.
- Confidence values are transparent decision heuristics, not calibrated probabilities.
- The tool does not verify external documents, legal compliance or real-world model performance.
- A malicious or incomplete evidence pack can still mislead the review.
- The recommendation must be reviewed by procurement, legal, security and the affected business owner.
- Some report fields are fixed text in `engine.py`, not derived from the evidence: the reviewer risk rating ("High") and the per-domain risk scores, the headline, the three perspective summaries, the stop conditions and the vendor questions. The dashboard labels the risk rating and the perspectives as such. The real agent output is the recorded run in `runs/`.
- The Bash safety guard blocks common destructive commands, but it is a pattern checker, not a sandbox. For example, it does not stop `python3 -c` file deletion, `sed -i` on the ledger, or `git restore` from an old commit, and the `Edit` and `Write` tools are not guarded.
- Agent reports are language-model output. Re-running the agents produces different wording; the engine output, fingerprints and verification are what is reproducible.

## Repository map

```text
data/                         fictional evidence pack (read-only)
ledger/                       analyst inputs: evidence, claims, missing evidence, controls, conditions
engine.py                     deterministic decision model
app.py + web/                 local API (/api/report, /api/run) and decision-room dashboard
mcp_server.py + .mcp.json     MCP integration
.claude/                      project agents, skill and hook settings
hooks/                        Bash safety guard and Stop verification gate
scripts/                      verifiers, diff guard, plugin sync, run record, browser and plugin checks
proof-before-promise-plugin/  self-contained installable plugin
runs/                         non-final recorded runs (decision room, isolated plugin install)
tests/                        automated verification
artifacts/                    generated sample assessment (regenerated at packaging)
submission/                   write-up and demo materials (regenerated at packaging)
```

## Authorship and responsible use

Designed and validated by Abril Mesa with Claude as a development collaborator. The architecture, evidence model, validation decisions and final submission remain the author’s responsibility.
