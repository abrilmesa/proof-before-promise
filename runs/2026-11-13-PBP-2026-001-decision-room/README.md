# Decision-room run record — PBP-2026-001 (NON-FINAL)

**This is a demonstration record, not a submission artifact and not a decision.** The vendor is fictional.
Nothing here is legal advice or a certification; a qualified human remains accountable.

| Step | Actor | Output |
|---|---|---|
| a | MCP `evaluate_case` (no satisfied conditions) | `evaluate_case.json` |
| b | `advocate` agent | `reports/1-advocate.md` |
| c | `skeptic` agent (did not see the advocate report) | `reports/2-skeptic.md` |
| d | `decision-officer` agent (given both reports) | `reports/3-decision-officer.md` |
| e | `claim-auditor` agent (audited reports b–d) | `reports/4-claim-auditor.md` |

- `record.json` — inputs and fingerprints, agent roles and allowed tools, deterministic verdict, integrity result,
  every evidence reference with its verbatim check, contradicted claims, missing evidence (kept separate), limitations.
- `verification.json` — result of `python3 scripts/run_record.py verify`, which re-checks the reports independently of the agents.
- `superseded/` — a report replaced during the run, kept unedited, with the reason in `REASONS.json`.

Agent reports are saved verbatim and are **not** edited to fix their findings: the claim auditor's findings
against the advocate report (an overstated "cannot harm applicants", an overstated policy breach, and four
re-cased or trimmed claim labels) are part of the record.

Reproduce the deterministic parts:

```bash
python3 scripts/run_record.py build  runs/2026-11-13-PBP-2026-001-decision-room
python3 scripts/run_record.py verify runs/2026-11-13-PBP-2026-001-decision-room
```

Re-running the agents produces different wording; the engine output, fingerprints, and verification are reproducible.
If `data/`, `ledger/`, or `engine.py` change, verification fails until the decision room is re-run.
