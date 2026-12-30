> **Historical document.** This is the original pre-build plan, kept unchanged as a record of intent. Where it differs from what was built (for example, it treats the MCP server as optional, "if time permits"; the project now has a ten-tool MCP server), `README.md` and `CLAUDE.md` describe the current design.

# Delivery plan

## Definition of done

The project is ready to submit when the demo runs locally, the evidence ledger is reproducible, all automated checks pass, and the write-up, artifacts, and demo script are complete.

## Phase 1 — Evidence package

- Create a fictional recruitment-AI vendor profile.
- Add a pitch, model card, security note, contract excerpt, use-case brief, and internal AI policy.
- Seed realistic omissions and contradictions without using confidential or personal data.

## Phase 2 — Analysis engine

- Parse the bundled evidence package.
- Extract material claims.
- Match claims to evidence excerpts.
- Classify support and confidence.
- Run Advocate, Skeptic, and Decision Officer perspectives.
- Produce a final structured decision object.

## Phase 3 — Executive demo

- Build a polished local web interface.
- Show the decision first, followed by scorecard, claim ledger, adversarial debate, vendor questions, conditions, and limitations.
- Make citations explorable from every finding.

## Phase 4 — Claude workflow assets

- Add specialized subagent definitions with structured stopping conditions.
- Add reusable verification and evidence-audit skills.
- Add hooks for post-edit checks and a final stop gate.
- Package the reusable workflow as a plugin.
- Add an MCP integration design and a minimal demonstrable server if time permits.

## Phase 5 — Validation

- Unit-test claim classification and decision rules.
- Add a deliberately misleading claim and confirm it is rejected.
- Run a cold review against the actual diff.
- Record limitations and failure modes.

## Phase 6 — Submission

- Write the 2–3 page report.
- Prepare a 3–5 minute demo script and shot list.
- Create a clean ZIP/GitHub-ready artifact.
- Update MyGrowthPlan and submit through the Competition tab.

## Scope controls

- The demonstration uses synthetic documents so it is safe and reproducible.
- The MVP evaluates one high-impact use case deeply instead of many use cases superficially.
- The tool does not make legal claims or automate the final procurement decision.

