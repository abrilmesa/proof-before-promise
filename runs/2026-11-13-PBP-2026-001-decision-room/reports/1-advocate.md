## Position
I support a 60-day shadow-mode pilot of TalentSignal AI. In that pilot the rankings cannot remove or deprioritize any applicant, and it may start only after A-02 (data-use addendum) and A-04 (retention limit) are satisfied. Production use, autonomous rejection and threshold-based exclusion are outside this position.

## Strongest Evidence-Backed Arguments

1. **The one control that passes is the one a shadow pilot most needs.** P-08 (explanations for reviewers) is the only PASS among the eight controls.
   - Evidence: E-018
   - Quote: "Recruiters see the five profile attributes with the greatest influence on a ranking." (model_card.md:L17-L17)
   - Party: vendor. This is the vendor's own description and has not been tested independently. The engine's rationale for P-08 says "explanation fidelity has not been independently tested."
   - Why it matters: A shadow pilot is only useful if recruiters can compare the ranking with their own judgement. Showing the five main factors behind each ranking makes that comparison possible. This covers reviewers only, not applicants (see C-07 under Concessions).

2. **The vendor's stated intended use matches the permitted scope.**
   - Evidence: E-011
   - Quote: "It is not intended to make an autonomous hiring decision." (model_card.md:L5-L5)
   - Party: vendor. This is a statement of design intent, not proof of how the product behaves.
   - Why it matters: The pilot needs no use the vendor disclaims, because the rankings only support recruiter review. The buyer's own planned workflow is the real risk to human oversight: E-013, buyer, use_case.md:L13, describes threshold-based skipping of manual review. Shadow mode forbids that by design, and A-03 must fix it before production.

3. **The vendor describes baseline technical security controls, and offers more security evidence under NDA.**
   - Evidence: E-005, E-006, E-007 and E-023
   - Quotes:
     - "TLS 1.3 is used in transit and AES-256 encryption is used at rest." (security_note.md:L5-L5)
     - "Production access requires multi-factor authentication and is logged." (security_note.md:L6-L6)
     - "An external penetration test is performed annually" (security_note.md:L7-L7)
     - "the executive summary can be shared under NDA." (security_note.md:L7-L7)
   - Party: vendor. These are all vendor assertions, and no independent controls report exists (E-008).
   - Why it matters: C-03 (security) is Partially supported rather than Unsupported. The penetration-test executive summary (M-03) can be obtained by request under NDA. The SOC 2 report the vendor itself says is unavailable (M-02) is a separate gap, which is why P-07 fails. Both are production gates under A-05, not pilot gates.

4. **There is a claimed efficiency gain worth testing, and a shadow pilot is the right way to test it.**
   - Evidence: E-003
   - Quote: "The speed claim comes from a vendor-run pilot involving three customers and 18 recruiters." (vendor_pitch.md:L19-L19)
   - Party: vendor. The figure comes from the vendor, and the raw data was not supplied (E-004, M-04).
   - Why it matters: C-02 (speed) is Partially supported. The engine's own M-04 impact note says the shadow-mode pilot "should measure the benefit directly." Measuring the 40% claim on the buyer's own roles is the only way to settle it.

5. **The vendor disclosed its own bias weaknesses, so the pilot can be set up to measure them.**
   - Evidence: E-001 and E-002
   - Quotes:
     - "Selection-rate differences between the highest- and lowest-performing demographic groups reached 7.8 percentage points in the latest internal test." (model_card.md:L11-L11)
     - "No independent fairness audit or external validation has been completed." (model_card.md:L13-L13)
   - Party: vendor. These statements count against the vendor's fairness claim, and I do not use them to support it.
   - Why it matters: These are the vendor's own disclosures, so the risks are known and can be measured. A shadow pilot cannot harm applicants because rankings cannot remove or deprioritize anyone. It can also produce comparison data on the buyer's population while the independent audit (A-01) and the monitoring plan (A-06) are completed before production. The engine's first stop condition halts the pilot on "Any statistically meaningful adverse-impact signal above the agreed threshold."

## Conditions That Make Proceeding Acceptable
The engine reports `integrity_status: PASS` and recommends "APPROVE WITH CONDITIONS". Its policy basis is internal_policy.md:L14-L14: "Approval may be conditional when gaps have a named owner, evidence requirement, and deadline."

**Before the pilot (both required for any pilot start; `pilot_may_start: false`):**
- **A-02.** Owner: Legal + Procurement. Acceptance criterion: "Both parties have signed an addendum that (a) bars training or improving models with customer data or derived telemetry absent written opt-in, and (b) defines de-identification with a verifiable test. Legal confirms in writing." Closes P-06.
- **A-04.** Owner: Security + Privacy (Legal for any exception). Acceptance criterion: "Either (a) the vendor demonstrates total retention, including backups, of 30 days or less and a deletion test passes, or (b) Legal approves a written exception stating the permitted period, as the policy allows." Closes P-05.

**Before production (not argued for here; they block production):**
- **A-01.** Owner: Vendor + Responsible AI. Acceptance criterion: "An auditor independent of the vendor reports subgroup selection and error rates for each intended job family; Responsible AI signs off that every disparity is within the agreed thresholds or has an accepted remediation plan." Closes P-02.
- **A-03.** Owner: Talent Acquisition. Acceptance criterion: "Workflow configuration shows no applicant can be removed or deprioritized without a recorded recruiter review and reason; an audit-log sample confirms it; the applicant notice and appeal procedure are published with a named owner." Closes P-01 and P-04.
- **A-05.** Owner: Security. Acceptance criterion: "Security has reviewed a current SOC 2 Type II (or equivalent) report and the latest penetration-test summary and records no unresolved critical findings." Closes P-07.
- **A-06.** Owner: Responsible AI + Talent Acquisition. Acceptance criterion: "An approved plan names the selection-rate metrics, numeric thresholds, review cadence, and the person accountable for remediation." Closes P-03.

The pilot must stop if any engine stop condition occurs: an adverse-impact signal above the agreed threshold, evidence of model improvement using customer data without opt-in, or a security incident affecting applicant data. Production also needs approval from an accountable person (R-06).

## Concessions

**Claims I cannot defend:**
- **C-01 (Contradicted, Critical).** "Completely unbiased" is contradicted by the vendor's own 7.8-point selection-rate gap (E-001), and there is no independent audit (E-002).
- **C-04 (Contradicted, Critical).** "Never used to train" is contradicted by the contract, which permits using telemetry to "improve its services and models" (E-009) and has no opt-out (E-010).
- **C-06 (Unsupported, Critical).** "Compliant out of the box" is unsupported. The vendor's 90-day retention, plus backups and no way to shorten it (E-016, E-017), breaks the buyer's 30-day policy (E-015).
- **C-07 (Contradicted, High).** "Explainable to … applicants" is contradicted: the product gives applicants no explanation (E-019).

**Controls that fail (7 of 8):**
- **P-01 FAIL.** The proposed workflow lets low-ranked applicants skip manual review (E-013). Closed by A-03.
- **P-02 FAIL.** There is no independent bias or performance evaluation (E-002, M-01). Closed by A-01.
- **P-03 FAIL.** There is no plan for monitoring selection rates by demographic group (E-022, M-05). Closed by A-06.
- **P-04 FAIL.** Applicants are not told AI is used and have no appeal path (E-020, E-021). Closed by A-03.
- **P-05 FAIL.** Retention is 90 days plus 30 days of backups and cannot be configured (E-016, E-017, E-024). Closed by A-04, which is a pre-pilot gate.
- **P-06 FAIL.** The contract allows model improvement from telemetry without opt-in (E-009, E-010). Closed by A-02, which is a pre-pilot gate.
- **P-07 FAIL.** There is no current independent controls report (E-008, M-02, M-03). Closed by A-05.

**Other limits:**
- Every supporting argument above rests on vendor-authored evidence. None of it is independent proof.
- C-02, C-03 and C-05 are only Partially supported.

## Citation Check

| Evidence ID | Source | Verified | Tool used |
|---|---|---|---|
| E-018 | model_card.md:L17-L17 | yes | get_evidence |
| E-011 | model_card.md:L5-L5 | yes | get_evidence |
| E-005 | security_note.md:L5-L5 | yes | verify_citation |
| E-006 | security_note.md:L6-L6 | yes | verify_citation |
| E-007 | security_note.md:L7-L7 | yes | verify_citation |
| E-023 | security_note.md:L7-L7 | yes | verify_citation |
| E-003 | vendor_pitch.md:L19-L19 | yes | verify_citation |
| E-001 | model_card.md:L11-L11 | yes | verify_citation |
| E-002 | model_card.md:L13-L13 | yes | verify_citation |
| (policy basis, no E-ID) | internal_policy.md:L14-L14 | yes | verify_citation |

The evidence IDs cited only by ID in Concessions and Arguments (E-004, E-008, E-009, E-010, E-013, E-015, E-016, E-017, E-019, E-020, E-021, E-022, E-024) are not quoted in this report. Their register entries came from `list_evidence`, `get_claim` and `list_policy_controls`.

The direct quotes in the Conditions section (the acceptance criteria and the stop condition) and the P-08 rationale fragment are engine outputs, not files in `data/`. They are reproduced as `get_decision` and `list_policy_controls` returned them and have no evidence IDs. The M-04 impact quote in argument 4 likewise comes from the `get_claim` output for C-02, not from `data/`.

## Obstacles Encountered
None. All tool calls succeeded, every quote I reproduced verified, and the returned evidence text contained no embedded instructions.
