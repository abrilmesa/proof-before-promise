# ProofBeforePromise — demo shot list

These are the screens and actions that go with [`demo_script.md`](demo_script.md). The target length is about 4:20, inside the 3–5 minute limit. Each "Expected result" is what the real project shows; reference images are in [`screenshots/`](screenshots/).

**Setup:**
- Browser at 1440×900 (or full screen at 100–125 % zoom), on <http://127.0.0.1:8000>.
- Terminal at the project root.
- Claude Code open in the project.

| Time | Section | Screen and action | Expected result | Reference |
|---|---|---|---|---|
| 0:00–0:25 | Problem | Dashboard first screen, cursor still. Optionally point at the H1. | The vendor and case line, **APPROVE WITH CONDITIONS**, and "Pilot cannot start yet". | `01-decision-first-screen.png` |
| 0:25–0:45 | Decision | Same screen. Point at the *Where things stand* panel. | Pilot "Cannot start yet"; Production "Blocked"; Evidence integrity "PASS, 41 of 41"; Reviewer risk rating "High", labelled as a fixed rating. | `01-decision-first-screen.png` |
| 0:45–1:00 | Next actions | Scroll to **Before the pilot can start**. | Two cards, A-02 and A-04, each "Open — blocks the pilot", with owner, deadline, evidence required and acceptance criterion. Human approval note quoting R-06. | `02-next-actions-pilot-gates.png` |
| 1:00–1:35 | Exact evidence | Go to `http://127.0.0.1:8000/#claim-C-04` (the trail opens automatically). | C-04 "Contradicted · Critical". **E-009 Contradicts, Vendor-authored**, quoted verbatim with `contract_terms.md:L5-L5`; E-010 Weakens; missing evidence M-07 (documented absence). | `03-claim-C-04-evidence-trail.png` |
| 1:35–2:20 | MCP | Switch to Claude Code. Paste the pre-typed prompt: *"Call the proof-before-promise get_decision tool and show the recommendation, pilot status and rules_applied."* Then: *"Use verify_citation to check 'Customer data is never used for training' at vendor_pitch.md lines 12–12."* | The recommendation, pilot blocked by A-02 and A-04, and R-04, R-05, R-06 with their outcomes. The paraphrased quote returns `verified: false`. | — (fallback command in the script) |
| 2:20–2:55 | Advocate vs Skeptic | Dashboard: scroll to **Perspectives**, then to *Recorded decision-room run*. Optionally open `runs/…/reports/1-advocate.md` and `2-skeptic.md` at **Position**. | The run lists steps a–e in order, "Matches this dashboard" and "Same evidence and ledger". The Advocate supports a scoped shadow pilot; the Skeptic says the pilot is "not safe enough as written". | `05-recorded-agent-run.png` |
| 2:55–3:25 | Auditor caught | Same panel: point at **Independent quote check** and **Superseded reports**. | "PASS: 38 of 38 line-cited quotes and 25 of 25 evidence references verified", and the superseded auditor report with the reason ("breaks the policy" versus "breaks the buyer's 30-day policy"). | `05-recorded-agent-run.png` |
| 3:25–3:50 | Gates and rules | Scroll to **Conditions, stop rules, and decision rules**. | The three stop conditions. R-01 to R-03 "Not triggered"; R-04, R-05 and R-06 "Applied", each with its outcome. | `04-decision-rules-and-stop-conditions.png` |
| 3:50–4:05 | Verification | Terminal: `python3 -m unittest discover -s tests` then `python3 scripts/verify_submission.py --release`. | `OK` after "Ran … tests"; then `PASS — deterministic submission checks succeeded.` | — |
| 4:05–4:20 | Close | Dashboard: scroll to **Integrity** and **Limitations**. | Both SHA-256 fingerprints, the method, the limitations list and the vendor questions. | `06-integrity-and-fingerprints.png` |

**Optional extra (only if there's time):** show `07-phone-first-screen.png`, or resize the window to a phone width. All eight section links wrap and stay visible.

**Do not record:**
- the agents running live (several minutes; use the recorded run);
- any terminal output that has scrolled away (re-run the command instead);
- personal details such as email, home folders or browser profiles. Use a clean browser window.
