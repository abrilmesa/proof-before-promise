# ProofBeforePromise — demo script (about 4 to 4½ minutes)

Spoken narration for the recorded demo. The timings and screens are in [`demo_shot_list.md`](demo_shot_list.md). Every number spoken here is what the project actually shows. If something on screen differs on the day, say what the screen shows instead.

**Before recording:**
- Start `python3 app.py`, open <http://127.0.0.1:8000>, and close other tabs.
- Have a terminal at the project root.
- Have Claude Code open in the project with the `proof-before-promise` MCP server approved.
- Set the browser zoom so the first screen fits.

---

### 1. The problem (0:00–0:25)

> Companies are buying AI that ranks job applicants. The vendor says the model is "completely unbiased", that customer data is "never used" to train it, and that it's "compliant out of the box". A fluent AI summary would happily repeat those promises. ProofBeforePromise does the opposite: no promise counts until an exact quotation proves it.

### 2. The decision, in seconds (0:25–1:00)

> This is the decision room for a fictional vendor, TalentSignal AI. The first thing an executive sees is the verdict: Approve with conditions. Right beside it: the pilot cannot start yet. Two gates are open. A-02, a data-use addendum owned by Legal and Procurement. And A-04, a thirty-day retention limit. Each has an owner and a test for when it's met. Production stays blocked until all six conditions are met, and even then, a person has to approve it.

### 3. Exact evidence (1:00–1:35)

> Why? Take claim C-04: "Customer data is never used to train or improve our models." Open the evidence trail. E-009 contradicts it, and it comes from the vendor's own contract, quoted word for word, line 5. The missing evidence sits separately: M-07, there's no testable definition of de-identification. Missing evidence never counts as a contradiction. It just means the claim isn't proven.

### 4. The deterministic decision through MCP (1:35–2:20)

> Claude reaches the same engine through ten read-only MCP tools. I'll ask Claude Code to call get_decision. Same verdict, same gates, and the rules that fired: R-04, R-05 and R-06. And verify_citation checks any quote against the exact lines. A paraphrase fails.

### 5. Advocate and Skeptic disagree (2:20–2:55)

> Then four Claude agents review the case. They're read-only and have to verify every quote. The Advocate argued for a tightly scoped shadow pilot and conceded every contradicted claim. The Skeptic, working independently, said even after both gates the pilot still lacks a fairness threshold, a definition of shadow mode, and notice for applicants. The Decision Officer repeated the engine's verdict exactly, and passed the Skeptic's points to humans as advice. It didn't override the rules.

### 6. The Claim Auditor gets caught too (2:55–3:25)

> Here's the part I trust most. The Claim Auditor checked every quotation and caught the Advocate overstating safety and policy. Then our own code checked the auditor, and found the auditor had misquoted the Advocate: "breaks the policy" instead of "breaks the buyer's 30-day policy". The agent corrected that one quote, and the original is kept with the reason. Code checks Claude. Thirty-eight of thirty-eight quotations verify.

### 7. Gates and rules (3:25–3:50)

> The conditions, stop rules and decision rules are all visible. Every gate has an owner, a phase deadline and an acceptance test. And the pilot stops immediately on an adverse-impact signal, a data-use breach, or a security incident.

### 8. Verification and limits (3:50–4:20)

> Everything is reproducible. All the automated tests pass. Every citation is verbatim. The release check confirms the package matches the verified code, and the plugin passes Claude Code's strict validator. To be clear about the limits: the case is fictional, some summary fields are fixed text, and a person stays accountable. ProofBeforePromise doesn't make the decision. It makes the decision defensible.

---

## Fallback plan if a live Claude call is slow

- **Section 4 (MCP call):** paste the two prompts from the shot list instead of typing them; the tool call itself answers in about a second. If Claude Code is slow, cut to the terminal and run:

  ```bash
  python3 -c "import json, mcp_server; print(json.dumps(mcp_server.get_decision({})['rules_applied'], indent=2))"
  ```

  This calls the same read-only tool function directly, with the same rules output. Say: "This is the same tool, called directly."
- **Sections 5–6 (agents):** **do not run the agents live in the recording.** A full run takes several minutes. Show the recorded run instead:
  - the dashboard's *Recorded decision-room run* panel;
  - `runs/2026-11-13-PBP-2026-001-decision-room/reports/1-advocate.md` and `2-skeptic.md` (Position sections);
  - `superseded/REASONS.json`.

  Say: "This is the recorded run, kept word for word."
- **Section 8 (tests):** the full suite takes about 5 seconds. If the terminal is slow, show `submission/screenshots/` and say the commands are in `START_HERE.md`.
- If anything on screen fails, say so and move on. Never describe a result that didn't appear.
