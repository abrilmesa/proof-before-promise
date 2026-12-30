# ProofBeforePromise — start here

**ProofBeforePromise** is an evidence-first decision room for buying high-stakes AI. It takes a vendor's promises, tests each one against exact quotations from the evidence, keeps missing evidence separate from contradictions, and produces a recommendation with enforceable gates. Claude agents argue the case and audit each other, and code checks every quotation they make.

The case, the vendor (TalentSignal AI) and its documents are **fictional**. The system supports accountable human decisions and does not replace them. It is not legal advice and not a certification.

## The five-minute judge walkthrough

1. **Read** [`ProofBeforePromise_Writeup.pdf`](ProofBeforePromise_Writeup.pdf) (3 pages).
2. **Run the dashboard.** You need Python 3.10 or newer; no packages to install. From the project folder:

   ```bash
   python3 app.py
   ```

   Open <http://127.0.0.1:8000>. The first screen shows the verdict, **APPROVE WITH CONDITIONS**, with "Pilot cannot start yet" beside it. Below that are the two open gates, A-02 and A-04, each with its owner and acceptance criterion.
3. **Open the evidence.** Visit <http://127.0.0.1:8000/#claim-C-04>. The claim "Customer data is never used to train or improve our models." is contradicted by the vendor's own contract (E-009, `contract_terms.md:L5-L5`), quoted word for word.
4. **See Claude being checked.** Scroll to *Perspectives → Recorded decision-room run*. It shows:
   - the four agents in order;
   - the verdict matching the engine;
   - 38/38 quotations verified;
   - the Claim Auditor's own misquotation, caught by code and corrected, with the original kept.
5. **Reproduce the verification.** In a second terminal:

   ```bash
   python3 -m unittest discover -s tests          # expected: "Ran 290 tests ... OK"
   python3 scripts/verify_citations.py            # expected: "PASS — all 84 citations are verbatim at their cited lines."
   python3 scripts/verify_submission.py --release # expected: "PASS — deterministic submission checks succeeded."
   ```

Screenshots of steps 2–4 are in [`screenshots/`](screenshots/).

## The idea: proof before promise

Vendors promise that a model is "completely unbiased", that customer data is "never used" for training, and that a product is "compliant out of the box". ProofBeforePromise accepts none of that until an exact excerpt proves it.

- **The evidence ledger** (`ledger/`) records 25 evidence items. Each is a quotation with its file and line numbers, its author (vendor or buyer), and its effect: supports, weakens or contradicts.
- **Exact citation verification.** Every quotation must appear word for word at its cited lines. Two independent checkers enforce this: the engine's own, and `scripts/verify_citations.py`. Paraphrased, shortened, misplaced or invented quotations fail.
- **Missing evidence is not a contradiction.** The 9 gaps live in their own register, each typed as a documented absence, not supplied, or not in the record. A gap leaves a claim unverified; it never makes the claim false.
- **Deterministic rules** derive every claim status, every policy-control outcome, and the decision. The rules, R-01 to R-06, are shown in full on the dashboard.

**The verified result:**
- Recommendation: **APPROVE WITH CONDITIONS**.
- **Pilot:** it must not start until A-02 (the data-use addendum) and A-04 (the 30-day retention limit) are satisfied.
- **Production:** blocked until A-01 to A-06 are all satisfied, and then it still needs accountable human approval.
- **Claims:** 3 Contradicted, 3 Partially supported, 1 Unsupported, and 0 fully substantiated.
- **Policy controls:** 7 of 8 fail.
- **Citation integrity:** PASS, 41/41.

## How Claude is used

| Part | Where | What it does |
|---|---|---|
| **10 read-only MCP tools** | `mcp_server.py`, `.mcp.json` | `evaluate_case`, `get_decision`, `list_claims`, `get_claim`, `list_evidence`, `get_evidence`, `verify_citation`, `list_missing_evidence`, `list_policy_controls`, `check_integrity`. Each is read-only, schema-checked and deterministic. |
| **Four agents** | `.claude/agents/` | The **Advocate** builds the strongest honest case to proceed. The **Skeptic** hunts contradictions and risks. The **Decision Officer** reconciles both and repeats the engine's verdict verbatim. The **Claim Auditor** re-verifies every quotation. All four are read-only and must verify quotes through MCP. |
| **Recorded run** | `runs/2026-11-13-PBP-2026-001-decision-room/` | The agents' verbatim reports, a structured record, and an independent verification (`scripts/run_record.py`). It is marked non-final. |
| **`verify-analysis` skill** | `.claude/skills/verify-analysis/` | Runs every gate, reads the diff, and fails on any weakened test or check. |
| **Safety hooks** | `hooks/`, `.claude/settings.json` | A **Stop** hook blocks Claude from finishing while any check fails. A **Bash** guard refuses pushes to `main` and destructive commands. |
| **Self-contained plugin** | `proof-before-promise-plugin/` | Bundles the agents, skill, hooks, MCP server and evidence. It passes `claude plugin validate --profile directory --strict`, and was loaded into an unrelated project with real Claude Code (12/12 checks; `runs/2026-11-13-plugin-isolated-install/`). |

**Deterministic versus Claude-generated:**
- The engine, MCP tools, verifiers, hooks and dashboard are deterministic.
- The four agents' reports are Claude-generated. They are kept verbatim, and code checks them.

## Optional: run it inside Claude Code

Open Claude Code in the project folder and approve the `proof-before-promise` MCP server when asked. Then, for example:

- ask it to "call `get_decision`";
- ask it to "use the skeptic agent to red-team the assessment";
- run `/verify-analysis`.

The project hooks are active in that session.

To try the plugin in any other folder:

```bash
claude --plugin-dir /path/to/proof-before-promise-plugin
```

## Honest limitations

- The case is fictional and small. Evidence effects are analyst judgments: code proves a quotation exists at its lines, not that it was interpreted correctly.
- Some report fields are fixed text in the engine, not derived from evidence: the risk rating and scores, the headline, the three short perspective summaries, the stop conditions and the vendor questions. The dashboard labels them honestly.
- Agent output is language-model text. Re-running the agents produces different wording; the engine output, fingerprints and verification are reproducible.
- The Bash guard is a pattern checker, not a sandbox.
- `python3 scripts/diff_guard.py main` needs the git history, so it is not usable from the ZIP. In the repository it lists twelve reviewed findings (renames, re-expressed hooks and test fixtures), explained in `README.md`.
- **Privacy redaction in this distribution:** four recorded agent reports listed the files they read by absolute path. In this ZIP only, that path is replaced by the literal `<PROJECT_ROOT>` (9 replacements; nothing else changed).
  - `DISTRIBUTION_REDACTIONS.json`, at the root of the unzipped project, declares each file with its canonical and redacted SHA-256.
  - The run verifier accepts a redacted report only when it matches that manifest exactly.
  - The canonical, unredacted run stays in the source repository and verifies against the hashes in `record.json`.
- `PLAN.md` and `PROJECT_BRIEF.md` are the original pre-build plan and brief, kept as a record of intent. `README.md` and `CLAUDE.md` describe what was built.

More detail: [`../README.md`](../README.md) for the architecture, and [`../CLAUDE.md`](../CLAUDE.md) for the rules Claude works under.
