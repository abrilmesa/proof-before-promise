# ProofBeforePromise — MyGrowthPlan project description

## The problem

Organizations are buying AI that makes or shapes decisions about people. In hiring, the AI Act lists AI for recruitment and selection among its high-risk use cases, as the European Commission's AI Act Service Desk explains [1]. Vendors promise that their models are "completely unbiased", that customer data is "never used" for training, and that products are "compliant out of the box". The evidence that would prove or disprove those promises is scattered across pitches, model cards, contracts and policies. A fluent AI summary can make this worse by repeating a vendor's claim as if it were a finding.

## What I built

ProofBeforePromise is an evidence-first decision room for AI procurement. No vendor promise counts until an exact quotation proves it:

- Every claim is linked to an evidence ledger of verbatim quotations, each checked word for word at its cited lines.
- Missing evidence is kept separate and never treated as a contradiction.
- Fixed, visible rules derive the decision and the gates that must be met before a pilot or production use.

On a fictional hiring-AI vendor, the result is **APPROVE WITH CONDITIONS**. The pilot cannot start until a data-use addendum and a 30-day retention limit are in place, and production stays blocked until six conditions are met and a person approves.

## How I used Claude

I built it with Claude Code from an earlier prototype:

- **A read-only MCP server** with ten tools gives Claude the deterministic engine.
- **Four Claude agents** — Advocate, Skeptic, Decision Officer and Claim Auditor — debate and audit the case. They are read-only and must verify every quotation.
- **A skill and hooks** stop Claude from finishing while any check fails and block unsafe commands.
- **A self-contained plugin** packages everything. It passes Claude Code's strict validator.
- **Code checks Claude.** In the recorded run, the Claim Auditor caught the Advocate overstating safety, and the project's own verifier caught the Auditor misquoting the Advocate. The correction is kept on record.

## Validation and result

- 290 automated tests pass.
- All 84 cited quotations are verbatim at their cited lines; engine integrity is 41/41.
- The recorded agent run verifies 38/38 line-cited quotations and 25/25 evidence references.
- The plugin passed 12/12 checks when loaded into an unrelated project with real Claude Code.
- The dashboard passed keyboard, mobile-width, print and no-JavaScript checks in a real browser.

The case is fictional, and the system supports — never replaces — accountable human decisions.

[1] European Commission, AI Act Service Desk, "Employment" (Annex III, point 4(a), Regulation (EU) 2024/1689): https://ai-act-service-desk.ec.europa.eu/en/employment-0
