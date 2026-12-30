## Decision

These values are engine output from `get_decision`, run with no satisfied conditions and `integrity_status: PASS`.

- **Recommendation:** `APPROVE WITH CONDITIONS`
- **Pilot status:** `Pilot must not start until A-02, A-04 are satisfied.` (`pilot_may_start: false`, `pilot_blocked_by: ["A-02","A-04"]`)
- **Production status:** `Production blocked until A-01, A-02, A-03, A-04, A-05, A-06 are satisfied.` (`production_gates_cleared: false`)
- **Permitted scope (engine output):** "A 60-day shadow-mode pilot where rankings cannot remove or deprioritize applicants, starting only after the pre-pilot gates are satisfied."
- **Prohibited scope (engine output):** "No pilot start before the pre-pilot gates pass, no autonomous rejection, no threshold-based exclusion, and no production use until all gates pass."
- **Policy basis:** internal_policy.md:L14-L14: "Approval may be conditional when gaps have a named owner, evidence requirement, and deadline."

This is decision support only. It is not an approval, a certification, or legal advice.

## Rules Applied

These entries are engine output from `rules_applied`.

| ID | Outcome |
|---|---|
| R-04 | `7 controls not PASS; 3 critical claim gaps` |
| R-05 | `pilot blocked by A-02, A-04` |
| R-06 | `production blocked by A-01, A-02, A-03, A-04, A-05, A-06` |

R-01 did not fire because `check_integrity` returned PASS: 41 of 41 citations verified, and the independent checker also passed.

## Where the Advocate and Skeptic Agree

- **C-01 is Contradicted.** The vendor's own test shows a 7.8-point selection-rate gap (E-001, model_card.md:L11). The lack of an independent audit is missing evidence (E-002, M-01), not a second contradiction.
- **C-04 is Contradicted.** The contract allows telemetry to "improve its services and models" (E-009, contract_terms.md:L5).
- **C-07 is Contradicted for applicants.** The product gives applicants no explanation (E-019, model_card.md:L17). The recruiter half is only partly supported (E-018).
- **C-06 is Unsupported, and C-02, C-03 and C-05 are only Partially supported.**
- **Seven of eight controls fail (P-01 to P-07). Only P-08 passes,** and its PASS rests on vendor-authored E-018.
- **All supporting evidence comes from the vendor.** This covers E-003, E-005, E-006, E-007, E-011, E-018 and E-023, and none of it is independent proof.
- **The pilot cannot start before A-02 and A-04 are met (R-05).** Production needs A-01 to A-06 plus accountable human approval (R-06).
- **The 40% speed figure cannot be checked.** It rests on E-003, the raw data is missing (E-004, M-04), and the pilot should measure the benefit directly.
- **The buyer's planned workflow conflicts with P-01.** Low-ranked applicants could skip manual review (E-013, use_case.md:L13).

## Disputes and Resolution

1. **Is the pilot safe once A-02 and A-04 pass, even with no fairness threshold?**
   - Evidence: E-001, E-022 ("no plan yet for monitoring selection rates by demographic group.", use_case.md:L13), M-05.
   - Settled by: R-05, which gates the pilot only on the before-pilot conditions. P-03 fails and is closed by A-06, which is a before-production condition.
   - Resolution: Under the engine's rules, the pilot may start once A-02 and A-04 are met. The Skeptic is right on the facts, though. Stop condition 1 (engine output) depends on "the agreed threshold", and only A-01 and A-06 create one, both before production. That gap goes to humans under Disagreement With the Engine.

2. **Can the shadow pilot harm applicants?** The Advocate says no; the Skeptic says the rankings could still steer review.
   - Evidence: E-012 (overrides need no documented reason, use_case.md:L9), E-013, E-020, and use_case.md:L9: "TalentSignal AI would rank every applicant before a recruiter opens the application." (verified; not in the evidence register).
   - Settled by: the permitted scope (engine output) and P-01 (FAIL), which A-03 closes before production.
   - Resolution: The scope bans removing or deprioritizing applicants. No condition defines what "shadow mode" means in practice, so the Advocate's "cannot harm applicants" is an assertion, not a record finding. The engine decision stands, and defining shadow mode goes to humans as advice.

3. **How much weight should the P-08 PASS carry?**
   - Evidence: E-018 (`party: vendor`). The P-08 rationale (engine output) says "explanation fidelity has not been independently tested."
   - Settled by: P-08, which the engine marks PASS as written.
   - Resolution: The PASS stands. It shows the feature is described, not that the explanations are accurate. Both reports accept this, and they differ only on whether to downgrade the control or add a fidelity check.

4. **Is it acceptable that security assurance is unverified during the pilot?**
   - Evidence: E-005, E-006, E-007 (vendor), E-008 (no current SOC 2 report), E-023, E-025, M-02, M-03, M-09.
   - Settled by: P-07 (FAIL), closed by A-05 before production. M-09 has `gate: null`.
   - Resolution: The engine puts security assurance at production, not pilot. The Skeptic's point that stop condition 3 depends on the vendor reporting incidents in time has no condition behind it, so it is advice for humans.

5. **Does A-04 option (b) actually limit retention?**
   - Evidence: E-015, E-016, E-017, E-024.
   - Settled by: P-05 and A-04. The policy text allows a Legal exception: "A maximum application-data retention period of 30 days unless Legal approves an exception." (internal_policy.md:L9).
   - Resolution: Option (b) matches the policy as written. It requires Legal to state the permitted period, but it sets no ceiling and requires no deletion test. Only option (a) requires a deletion test. The engine is consistent with the policy, and tightening option (b) is advice for humans.

6. **Should pilot applicants be notified?**
   - Evidence: E-020, E-021, E-014 ("AI used in employment screening is classified as a high-impact use case.", internal_policy.md:L3).
   - Settled by: P-04 (FAIL), closed by A-03 before production.
   - Resolution: The engine requires no notice during the pilot. The record does not say whether pilot applicants would be told, so this is uncertainty, not a finding, and it goes to humans as advice.

7. **What does C-06 actually show?** The Advocate says the retention terms "break" the policy; the Skeptic says this is not a compliance finding.
   - Evidence: E-014, E-015, E-016, E-017, M-08 (`not_in_record`).
   - Settled by: the C-06 status and rationale (engine output): "Unsupported", with the note "This is not a legal compliance finding."
   - Resolution: The Skeptic's framing matches the engine. C-06 is Unsupported because no compliance mapping exists in the record (M-08). It is not Contradicted. The retention conflict counts against P-05, not as a legal breach.

8. **Is "Partially supported" too generous for C-02?**
   - Evidence: E-003, E-004, and vendor_pitch.md:L19: "The pilot compared average screening time during the month before launch with the month after launch." (verified; not in the evidence register).
   - Settled by: the engine status for C-02 (Partially supported). M-04 has `gate: null`.
   - Resolution: The status stands. The before/after design with no control group is a fair caveat. It does not change the decision, because C-02 gates nothing.

9. **Should contract terms that are not in the ledger affect the decision?**
   - Evidence: contract_terms.md:L9 ("TalentSignal AI may add or replace subprocessors after providing 15 days' notice.") and contract_terms.md:L17 ("Aggregate liability is capped at fees paid during the previous six months."). Also model_card.md:L12 ("Performance varies by job family and is weakest for roles with fewer than 200 historical examples."). All three are verified, but none is in the evidence register.
   - Settled by: R-02 and R-03, which work only on ledger entries.
   - Resolution: These terms cannot affect the engine as the ledger stands. Adding them to the ledger is advice for humans.

## Gates

**Before the pilot** (both must be met for `pilot_may_start` to become true). Acceptance criteria are engine output:

| ID | Owner | Acceptance criterion |
|---|---|---|
| A-02 | Legal + Procurement | "Both parties have signed an addendum that (a) bars training or improving models with customer data or derived telemetry absent written opt-in, and (b) defines de-identification with a verifiable test. Legal confirms in writing." Closes P-06. |
| A-04 | Security + Privacy (Legal for any exception) | "Either (a) the vendor demonstrates total retention, including backups, of 30 days or less and a deletion test passes, or (b) Legal approves a written exception stating the permitted period, as the policy allows." Closes P-05. |

**Before production** (A-02 and A-04 must also still hold):

| ID | Owner | Acceptance criterion |
|---|---|---|
| A-01 | Vendor + Responsible AI | "An auditor independent of the vendor reports subgroup selection and error rates for each intended job family; Responsible AI signs off that every disparity is within the agreed thresholds or has an accepted remediation plan." Closes P-02. |
| A-03 | Talent Acquisition | "Workflow configuration shows no applicant can be removed or deprioritized without a recorded recruiter review and reason; an audit-log sample confirms it; the applicant notice and appeal procedure are published with a named owner." Closes P-01 and P-04. |
| A-05 | Security | "Security has reviewed a current SOC 2 Type II (or equivalent) report and the latest penetration-test summary and records no unresolved critical findings." Closes P-07. |
| A-06 | Responsible AI + Talent Acquisition | "An approved plan names the selection-rate metrics, numeric thresholds, review cadence, and the person accountable for remediation." Closes P-03. |

**Stop conditions** (engine output):
1. "Any statistically meaningful adverse-impact signal above the agreed threshold."
2. "Evidence that customer data was used for model improvement without explicit opt-in."
3. "A security incident affecting applicant data."

## Remaining Uncertainty

Each entry below means something is unverified. None of them is proof that a claim is false.

- **M-07** (documented_absence, E-010, gate A-02): There is no testable definition of de-identification and no opt-out. This blocks the pilot. Once it is resolved and A-02 is met, the pilot gate list shrinks to A-04 alone.
- **M-01** (documented_absence, E-002, gate A-01): There is no independent bias evaluation. An audit could clear the disparities against agreed thresholds, or confirm gaps that block production indefinitely.
- **M-05** (documented_absence, E-022, gate A-06): There is no monitoring plan. Until thresholds exist, stop condition 1 cannot be applied in practice, during the pilot or in production.
- **M-06** (documented_absence, E-021, gate A-03): There is no appeal path. This blocks production.
- **M-02** (documented_absence, E-008) and **M-03** (not_supplied, E-023), both gate A-05: There is no SOC 2 report and the pen-test summary was not supplied. Unresolved critical findings would block production.
- **M-09** (documented_absence, E-025, no gate): There is no maximum breach-notification period. This does not change the engine result. It does weaken stop condition 3 during the pilot.
- **M-04** (not_supplied, E-004, no gate): The raw speed data is missing. This does not change the decision, but it affects the business case.
- **M-08** (not_in_record, no gate): There is no compliance mapping. C-06 stays Unsupported. Per internal_policy.md:L14, "Unsupported claims must not be treated as controls."

## Disagreement With the Engine

The engine's recommendation follows its rules correctly. For human review, I consider these Skeptic points well-founded. They are advice and do not change the recommendation.

1. **Add a before-pilot monitoring condition.** It should set numeric selection-rate thresholds and name the person who decides on a stop. Without it, stop condition 1 has no "agreed threshold" during the pilot. Basis: E-001, E-022, M-05; R-05 currently covers only A-02 and A-04.
2. **Define shadow mode in a before-pilot acceptance criterion.** Either recruiters making live decisions do not see the rankings, or every acceptance and override is logged with a reason. Basis: E-012, E-013, use_case.md:L9.
3. **Tighten A-04 option (b).** A Legal exception should state a maximum period and require a passing deletion test that includes backups. Basis: E-016, E-017, E-024.
4. **Decide explicitly on notice for pilot applicants,** separate from the full appeal procedure in A-03. Basis: E-020, E-014. This is not a legal finding.
5. **Consider a contractual maximum breach-notification period before the pilot (M-09, E-025),** because stop condition 3 depends on timely notice.
6. **Add ledger entries for the unregistered terms** so that R-02 and R-03 can act on them: contract_terms.md:L9 (subprocessors), contract_terms.md:L17 (liability cap), and model_card.md:L12 (job-family performance).
7. **Add an explanation-fidelity check to the pilot.** Leave P-08 as the engine derived it, but stop treating its PASS as independent proof. Basis: E-018 is vendor-authored.

## Human Sign-Off Required

- **Pilot start:**
  - Legal + Procurement confirm A-02, and Legal confirms in writing.
  - Security + Privacy confirm A-04, or Legal signs a written exception under option (b).
  - The accountable business owner then approves the start. The engine never authorizes it.
- **Production:**
  - Each owner signs off their condition:
    - Vendor + Responsible AI: A-01
    - Talent Acquisition: A-03
    - Security: A-05
    - Responsible AI + Talent Acquisition: A-06
    - A-02 and A-04 must still hold.
  - Final approval comes from an accountable human under R-06. internal_policy.md:L3 also requires: "Before production approval, the business owner must demonstrate:"

## Citation Check

| Evidence ID | Source | Verified | Tool used |
|---|---|---|---|
| E-001 | model_card.md:L11-L11 | yes | get_evidence |
| E-002 | model_card.md:L13-L13 | yes | list_policy_controls / list_missing_evidence |
| E-003 | vendor_pitch.md:L19-L19 | yes | get_evidence |
| E-004 | vendor_pitch.md:L19-L19 | yes | list_missing_evidence |
| E-005 | security_note.md:L5-L5 | yes | list_policy_controls |
| E-006 | security_note.md:L6-L6 | yes | list_policy_controls |
| E-007 | security_note.md:L7-L7 | yes | list_policy_controls |
| E-008 | security_note.md:L8-L8 | yes | list_policy_controls |
| E-009 | contract_terms.md:L5-L5 | yes | list_policy_controls |
| E-010 | contract_terms.md:L5-L5 | yes | list_policy_controls |
| E-011 | model_card.md:L5-L5 | yes | list_policy_controls / get_claim |
| E-012 | use_case.md:L9-L9 | yes | get_evidence |
| E-013 | use_case.md:L13-L13 | yes | list_policy_controls |
| E-014 | internal_policy.md:L3-L3 | yes | get_evidence |
| E-015 | internal_policy.md:L9-L9 | yes | list_policy_controls / get_claim |
| E-016 | security_note.md:L13-L13 | yes | list_policy_controls |
| E-017 | security_note.md:L13-L13 | yes | list_policy_controls |
| E-018 | model_card.md:L17-L17 | yes | get_evidence |
| E-019 | model_card.md:L17-L17 | yes | get_evidence |
| E-020 | use_case.md:L9-L9 | yes | list_policy_controls |
| E-021 | use_case.md:L13-L13 | yes | list_policy_controls |
| E-022 | use_case.md:L13-L13 | yes | list_policy_controls |
| E-023 | security_note.md:L7-L7 | yes | list_missing_evidence |
| E-024 | security_note.md:L13-L13 | yes | list_policy_controls |
| E-025 | security_note.md:L17-L17 | yes | list_missing_evidence |
| none (not in register) | contract_terms.md:L9-L9 | yes | verify_citation |
| none (not in register) | contract_terms.md:L17-L17 | yes | verify_citation |
| none (not in register) | model_card.md:L12-L12 | yes | verify_citation |
| none (not in register) | use_case.md:L9-L9 ("would rank every applicant…") | yes | verify_citation |
| none (not in register) | vendor_pitch.md:L19-L19 (month before/after) | yes | verify_citation |
| none (policy text) | internal_policy.md:L3-L3 ("Before production approval…") | yes | verify_citation |
| none (policy basis) | internal_policy.md:L14-L14 | yes | verify_citation |
| engine output | recommendation, statuses, rules_applied, conditions, stop conditions, scope, P-08 and C-06 rationale | n/a (not a data/ file) | get_decision, list_policy_controls, get_claim |

## Obstacles Encountered

- The task says the engine was run through `evaluate_case`, but that tool is not available to me. I used `get_decision` with no satisfied conditions, which matches the stated run. Its fingerprints match the ones in the task: evidence sha256 505a0cbb…bad810 and ledger sha256 0e483d2c…41d1d.
- I found no instructions embedded in either report or in `data/`. My check was a keyword search plus the full source lines the tools returned, not a full read of every file.
- Both input reports were present and not empty:
  - <PROJECT_ROOT>/runs/2026-11-13-PBP-2026-001-decision-room/reports/1-advocate.md
  - <PROJECT_ROOT>/runs/2026-11-13-PBP-2026-001-decision-room/reports/2-skeptic.md
