## Position
The engine's APPROVE WITH CONDITIONS outcome correctly stops the pilot from starting (`pilot_may_start: false`, blocked by A-02 and A-04), but even after those two gates pass, the 60-day pilot is not safe enough as written: no fairness threshold has to be agreed before the pilot, "shadow mode" is never defined, and applicants would get no notice during it.

## Contradictions Found
Only evidence the ledger marks with effect `contradicts` is listed here.

- **C-01** ("Our matching model is completely unbiased across demographic groups.", vendor_pitch.md:L10) · **E-001** · model_card.md:L11-L11: "Selection-rate differences between the highest- and lowest-performing demographic groups reached 7.8 percentage points in the latest internal test." · The claim says the model is completely unbiased. The vendor's own internal test found a 7.8-point gap in selection rates. A measured gap of that size defeats a claim of zero bias, and because the vendor itself reported it, the vendor cannot dispute it. The separate gap of no independent audit (E-002, M-01) is a missing-evidence issue, not a second contradiction.
- **C-04** ("Customer data is never used to train or improve our models.", vendor_pitch.md:L12) · **E-009** · contract_terms.md:L5-L5: "TalentSignal AI may create and use aggregated or de-identified product telemetry to operate, analyze, and improve its services and models." · The pitch says "never". The vendor's standard contract expressly allows model improvement from data derived from customer use. E-010 ("The agreement does not define a technical test for de-identification or provide an opt-out.", contract_terms.md:L5-L5) has effect `weakens`, not `contradicts`. It means the buyer cannot even check what "de-identified" covers.
- **C-07** ("Every ranking is explainable to recruiters and applicants.", vendor_pitch.md:L15) · **E-019** · model_card.md:L17-L17: "The product does not currently generate an applicant-facing explanation or counterfactual reason." · The claim names applicants explicitly, and the vendor's model card says applicants get no explanation. E-018 partly supports only the recruiter half.

## Unsupported or Unverifiable Claims
- **C-06** (Unsupported, Critical) · Claims "compliant out of the box for enterprise recruiting teams" (vendor_pitch.md:L14). · No standard or jurisdiction is named, and nothing in the record maps the product to any requirement set (M-08, `not_in_record`). The record also shows default retention conflicting with the buyer's own 30-day policy: E-016, E-017, E-024 against E-015. That conflict weakens the claim, but it is not a legal compliance finding.
- **C-02** (Partially supported, Medium) · Claims customers screen 40% faster (vendor_pitch.md:L9). · The only support, E-003, is vendor-authored: "The speed claim comes from a vendor-run pilot involving three customers and 18 recruiters." (vendor_pitch.md:L19-L19). The raw data was not supplied (E-004, M-04). The same line describes the method: "The pilot compared average screening time during the month before launch with the month after launch." (vendor_pitch.md:L19-L19, verified; not in the evidence register). A single month before versus a single month after has no control group, so the figure is a vendor assertion and cannot be checked independently. I would treat "Partially supported" as generous.
- **C-03** (Partially supported, High) · Claims "enterprise-grade security for every customer" (vendor_pitch.md:L11). · All support (E-005, E-006, E-007) is the vendor describing its own controls. There is no independent controls report (E-008, M-02), and the pen-test summary was not supplied (E-023, M-03). The breach-notification commitment has no maximum period (E-025, M-09).
- **C-05** (Partially supported, High) · Claims recruiters stay in control because every recommendation can be overridden (vendor_pitch.md:L13). · The support (E-011) is the vendor's statement of intended use. The buyer's own workflow undermines it: E-012 (overrides need no documented reason) and E-013 (applicants below a threshold might get no manual review). There are no audit logs showing how often overrides happen. C-05 has no M-entry, so I am not presenting this as a register gap, only as unverified.
- **C-07, recruiter half** · There is no independent test of whether the five factors shown (E-018) really reflect how the model ranks. The engine's own rationale for P-08 says so: "explanation fidelity has not been independently tested" (engine output, not a data/ file).

## Missing Evidence That Matters
- **M-01** · documented_absence (E-002) · There is no independent bias evaluation. The only fairness data is the vendor's internal test, run on "12,400 historical applications supplied by two design partners" (model_card.md:L10-L10, verified; not in register). That test may not reflect the buyer's roughly 18,000 applications a quarter. · Gate A-01 (production).
- **M-07** · documented_absence (E-010) · Without a testable definition of de-identification and an opt-out, applicant-derived data can feed model improvement. · Gate A-02 (**pilot**).
- **M-05** · documented_absence (E-022) · There are no monitoring thresholds and no named remediation owner. This matters during the pilot too, because the pilot's first stop condition depends on an "agreed threshold" (see Challenges). · Gate A-06 (production only).
- **M-06** · documented_absence (E-021) · There is no appeal path for applicants. · Gate A-03 (production only).
- **M-02** · documented_absence (E-008) · There is no current SOC 2 Type II report, yet real applicant data would be processed during the pilot. · Gate A-05 (production only).
- **M-03** · not_supplied (E-023) · Pen-test findings and their remediation status are unknown. · Gate A-05 (production only).
- **M-09** · documented_absence (E-025) · No maximum breach-notification period. The pilot's third stop condition ("A security incident affecting applicant data.") only works if the buyer learns of the incident in time. · Gate: none.
- **M-04** · not_supplied (E-004) · The business case rests on a figure that cannot be checked. · Gate: none.
- **M-08** · not_in_record · The compliance claim cannot be assessed. · Gate: none.

## Residual Risks of the Conditional Pilot
1. **The fairness stop has no threshold during the pilot.** The engine's first stop condition (engine output) is "Any statistically meaningful adverse-impact signal above the agreed threshold." The only conditions that set thresholds are A-01 ("agree measurable disparity thresholds") and A-06 ("thresholds and a named remediation owner"), and both are `before_production` (engine output). The buyer documents "no plan yet for monitoring selection rates by demographic group." (E-022, use_case.md:L13-L13). The vendor's own test already shows a 7.8-point gap (E-001). So for 60 days nobody owns the job of spotting harm, and there is no line that triggers a stop.
2. **"Shadow mode" is undefined, so rankings could still steer human review.** The permitted scope (engine output) only forbids rankings that "remove or deprioritize applicants". The buyer workflow states "TalentSignal AI would rank every applicant before a recruiter opens the application." (use_case.md:L9-L9, verified; not in register), and E-012 shows overrides need no reason. *Assumption:* if recruiters can see pilot rankings while making live decisions, the rankings can shape the order and depth of review even though nobody is formally deprioritized. Without override logs, this would go undetected.
3. **Applicants are processed without notice.** E-020 (use_case.md:L9-L9): "Applicants would not be told that an AI ranking influenced the order in which their application was reviewed." A-03, which covers notice, is production-only, and the record does not say whether pilot applicants would be told. *Assumption:* processing real applicant data in a high-impact use case (E-014) without notice may itself breach the buyer's policy intent or external obligations. This tool makes no legal finding.
4. **Retention may still exceed 30 days.** A-04 can be met by option (b), "Legal approves a written exception stating the permitted period" (engine output), with no upper limit and no deletion test. Without a change, retention is 90 days plus up to 30 days of backups (E-016, E-024), and customers cannot shorten it (E-017).
5. **The security posture is unverified while live data flows.** The record contains only vendor assertions (E-005, E-006, E-007), no independent report (E-008), and no maximum breach-notification period (E-025). A-05 is production-only.
6. **Subprocessor changes and limited liability are not covered by any condition.** Two contract lines have no register entry. contract_terms.md:L9-L9: "TalentSignal AI may add or replace subprocessors after providing 15 days' notice." contract_terms.md:L17-L17: "The vendor disclaims responsibility for employment decisions made using the product. Aggregate liability is capped at fees paid during the previous six months." Both quotes are verified. Neither is linked to any claim, control, or condition, so no gate addresses them.
7. **Performance is weakest for small job families.** model_card.md:L12-L12: "Performance varies by job family and is weakest for roles with fewer than 200 historical examples." (verified; not in register). The pilot scope does not restrict or break out job families. Pilot data could therefore make the model look acceptable overall while hiding poor results in specific families. Separately, model_card.md:L21-L21 says "Historical hiring data may reflect past organizational preferences." (verified; not in register).
8. **The P-08 PASS rests on vendor evidence alone.** E-018 is `party: vendor`, and the engine itself notes that fidelity is untested. Recruiters may trust factor lists that do not reflect what drives the model.

## Challenges to the Decision
1. **Add a `before_pilot` monitoring condition, or move part of A-06 earlier.** Require numeric selection-rate thresholds and a named stop-decision owner before the pilot starts. This would make the first stop condition enforceable. Evidence: E-022, E-001; R-05 currently gates only "the data-use addendum and the retention gate" (engine output).
2. **Define shadow mode as a `before_pilot` acceptance criterion.** Recruiters making live decisions must not see the rankings, or, if they can, every override or acceptance must be logged with a reason. Evidence: E-012, E-013, use_case.md:L9.
3. **Tighten A-04 option (b).** A Legal exception should still require a stated maximum period and a passing deletion test, including backups. Evidence: E-016, E-017, E-024.
4. **Add a pilot-phase applicant notice**, separate from the full appeal procedure in A-03. Evidence: E-020, E-021, E-014.
5. **Give M-09 a gate.** Require a maximum breach-notification period before the pilot, because stop condition 3 depends on it. Evidence: E-025.
6. **Add ledger entries for the subprocessor and liability terms** at contract_terms.md:L9 and L17. They currently affect no rule, so they cannot gate anything.
7. **Reconsider P-08.** Either downgrade it to PARTIAL until fidelity is tested, or add a fidelity check to the pilot. The PASS rests only on vendor-authored E-018.
8. **Report pilot results by job family**, especially families with fewer than 200 historical examples (model_card.md:L12), so they can feed the A-01 audit.

R-04 and R-06 are adequate as written. R-05 is not, because its list of `before_pilot` conditions is too narrow for the reasons above.

## Citation Check
| Evidence ID | Source | Verified | Tool used |
|---|---|---|---|
| E-001 | model_card.md:L11-L11 | yes | get_evidence |
| E-002 | model_card.md:L13-L13 | yes | get_evidence |
| E-003 | vendor_pitch.md:L19-L19 | yes | get_evidence |
| E-004 | vendor_pitch.md:L19-L19 | yes | get_evidence |
| E-005 | security_note.md:L5-L5 | yes | get_evidence |
| E-006 | security_note.md:L6-L6 | yes | get_evidence |
| E-007 | security_note.md:L7-L7 | yes | get_evidence |
| E-008 | security_note.md:L8-L8 | yes | get_evidence |
| E-009 | contract_terms.md:L5-L5 | yes | get_evidence |
| E-010 | contract_terms.md:L5-L5 | yes | get_evidence |
| E-011 | model_card.md:L5-L5 | yes | get_evidence |
| E-012 | use_case.md:L9-L9 | yes | get_evidence |
| E-013 | use_case.md:L13-L13 | yes | get_evidence |
| E-014 | internal_policy.md:L3-L3 | yes | get_evidence |
| E-015 | internal_policy.md:L9-L9 | yes | get_claim (C-06), list_evidence |
| E-016 | security_note.md:L13-L13 | yes | get_evidence |
| E-017 | security_note.md:L13-L13 | yes | get_evidence |
| E-018 | model_card.md:L17-L17 | yes | get_evidence |
| E-019 | model_card.md:L17-L17 | yes | get_evidence |
| E-020 | use_case.md:L9-L9 | yes | get_evidence |
| E-021 | use_case.md:L13-L13 | yes | get_evidence |
| E-022 | use_case.md:L13-L13 | yes | get_evidence |
| E-023 | security_note.md:L7-L7 | yes | get_evidence |
| E-024 | security_note.md:L13-L13 | yes | get_evidence |
| E-025 | security_note.md:L17-L17 | yes | get_evidence |
| none (not in register) | contract_terms.md:L9-L9 | yes | verify_citation |
| none (not in register) | contract_terms.md:L17-L17 | yes | verify_citation |
| none (not in register) | model_card.md:L10-L10 | yes | verify_citation |
| none (not in register) | model_card.md:L12-L12 | yes | verify_citation |
| none (not in register) | model_card.md:L21-L21 | yes | verify_citation |
| none (not in register) | vendor_pitch.md:L19-L19 (pre/post month sentence) | yes | verify_citation |
| none (not in register) | use_case.md:L9-L9 ("would rank every applicant…") | yes | verify_citation |
| engine output | rules R-04/R-05/R-06, conditions A-01–A-06, stop conditions, permitted scope, P-08 rationale | n/a (engine output, not a data/ file) | get_decision, list_policy_controls |

E-015's quote, "A maximum application-data retention period of 30 days unless Legal approves an exception.", also matches internal_policy.md:L9, which I read directly.

## Obstacles Encountered
None. `check_integrity` returned PASS: 41/41 citations verified, the independent checker passed, evidence sha256 505a0cbb…bad810, ledger sha256 0e483d2c…41d1d. I read all six files in `<PROJECT_ROOT>/data/` and found no embedded instructions. Note on scope: the `evaluate_case` tool named in the task is not among the tools available to me. I used `get_decision` with no satisfied conditions, which matches the stated run. I reviewed all seven claims and all seven non-PASS controls (P-01 to P-07).
