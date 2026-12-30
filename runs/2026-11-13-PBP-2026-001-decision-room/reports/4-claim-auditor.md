## Summary
I audited claims C-01 to C-07 and every quotation in the three reports that is attributed to a `data/` file. `check_integrity` returned PASS: 41 of 41 ledger citations verified, the independent checker passed, evidence sha256 `505a0cbb…bad810`, ledger sha256 `0e483d2c…41d1d`. I re-verified every line-referenced quote myself with `verify_citation`, and all of them match at the stated lines. That covers 15 register quotes, 7 unregistered quotes and 2 claim-source fragments. No quote is attributed to the wrong lines. No evidence ID is used for something it does not say. No report presents missing evidence as a contradiction.

The skeptic and decision-officer reports are well traced. They correctly treat vendor evidence as assertion, and they correctly separate documented absence (M-01) from contradiction (E-001). The decision officer's Decision section matches the engine verdict.

The problems are in the advocate report:
- **Overstated safety:** it says the pilot "cannot harm applicants" (C-01, C-05).
- **Overstated compliance:** it says retention "breaks" the 30-day policy (C-06).
- **Inexact quotes:** four claim names are quoted in quotation marks but are re-cased, shortened or trimmed with an ellipsis, so they fail verification.

## Critical Issues
None.

## Major Issues
1. **C-01 / C-05 · 1-advocate.md:L40 · E-001, E-012, E-013, use_case.md:L9**
   - **Problem:** "A shadow pilot cannot harm applicants because rankings cannot remove or deprioritize anyone." This overstates fairness and safety. The engine's permitted scope is a restriction on use, not a verified control. No condition defines "shadow mode". use_case.md:L9 says rankings are produced "before a recruiter opens the application", and E-012 says overrides need no documented reason. The decision officer (Dispute 2) already calls this "an assertion, not a record finding".
   - **Impact:** A reader could take a design intent as a finding of no harm.
   - **Correction:** Reword it as conditional. For example: the scope forbids removing or deprioritizing applicants, but whether rankings influence review is unverified until shadow mode is defined and logged.

2. **C-06 · 1-advocate.md:L62 · E-015, E-016, E-017, M-08**
   - **Problem:** The report says C-06 is unsupported because retention "breaks the buyer's 30-day policy". This overstates compliance and misstates why C-06 is Unsupported. E-015 (buyer) itself allows "unless Legal approves an exception". The engine rationale for C-06 says "This is not a legal compliance finding". The main basis for Unsupported is M-08 (`not_in_record`, no compliance mapping), which the advocate does not cite.
   - **Impact:** It reads like a legal or policy breach finding and hides the missing-evidence basis.
   - **Correction:** Say that default retention conflicts with the 30-day default, unless Legal approves an exception, and that this counts against P-05. Say C-06 is Unsupported because no compliance mapping exists (M-08). Add that this is not a legal finding.

3. **C-01, C-04, C-06, C-07 · 1-advocate.md:L60-L63 · claim sources vendor_pitch.md:L10, L12, L14, L15**
   - **Problem:** Claim names are put in quotation marks but are not verbatim. `verify_citation` returned false for all four:
     - "Completely unbiased" (the source has lower-case "completely")
     - "Never used to train" (the source has "never")
     - "Compliant out of the box" (the source has "compliant")
     - "Explainable to … applicants" (the ellipsis removes "recruiters and")
   - **Impact:** These break the rule against paraphrased citations. The meaning is not materially changed.
   - **Correction:** Use the exact claim text, for example "Every ranking is explainable to recruiters and applicants." (vendor_pitch.md:L15). Otherwise, remove the quotation marks and present them as paraphrase.

## Minor Issues
- **1-advocate.md:L70:** "Retention is 90 days plus 30 days of backups" drops the hedge in E-024 ("Backups **may** persist for an additional 30 days"). Write "up to 30 days of backups", as the skeptic does at L33.
- **1-advocate.md:L46-L53, L55:** The acceptance criteria and stop conditions are quoted but labelled as engine output only in a note at L95, not where they appear. Label them inline, as the decision officer does at L87 and L103.
- **3-decision-officer.md:L146:** "Before production approval, the business owner must demonstrate:" verifies at internal_policy.md:L3, but it is only an introductory clause. The quote ends with a colon and leaves out the required items, which are on later lines and not cited. Cite the requirement lines or drop the quote.
- **2-skeptic.md:L19:** The phrase "roughly 18,000 applications a quarter" has no citation. Its source is use_case.md:L5 ("approximately 18,000 applications each quarter"). Add that reference.
- **2-skeptic.md:L35:** The contract_terms.md:L9 quote verifies but leaves out the next sentence on the same line: termination is the only remedy if a subprocessor objection cannot be resolved. That sentence matters to the risk being described. Consider including it.
- **2-skeptic.md:L16:** "C-07, recruiter half" is listed under Unsupported or Unverifiable, but its engine status is Contradicted, and E-018 has the effect `partially_supports`. The text is accurate, but the heading could be misread as a status. Clarify that this is a caveat, not a status.

## Citation Check
I compared every quote in the reports that carries an evidence ID against the register returned by `list_evidence`. Any wording that did not match is listed under Major or Minor Issues. Rows marked "list_evidence + check_integrity" are E-IDs the reports cite only by ID, or quote only in a Citation Check table.

| Evidence ID | Source | Verified | Tool used |
|---|---|---|---|
| E-001 | model_card.md:L11-L11 | yes | verify_citation |
| E-002 | model_card.md:L13-L13 | yes | verify_citation |
| E-003 | vendor_pitch.md:L19-L19 | yes | verify_citation |
| E-004 | vendor_pitch.md:L19-L19 | yes (cited by ID only) | list_evidence + check_integrity |
| E-005 | security_note.md:L5-L5 | yes | verify_citation |
| E-006 | security_note.md:L6-L6 | yes | verify_citation |
| E-007 | security_note.md:L7-L7 | yes | verify_citation |
| E-008 | security_note.md:L8-L8 | yes (cited by ID only) | list_evidence + check_integrity |
| E-009 | contract_terms.md:L5-L5 (full sentence and the fragment "improve its services and models") | yes | verify_citation |
| E-010 | contract_terms.md:L5-L5 | yes | verify_citation |
| E-011 | model_card.md:L5-L5 | yes | verify_citation |
| E-012 | use_case.md:L9-L9 | yes (cited by ID only) | list_evidence + check_integrity |
| E-013 | use_case.md:L13-L13 | yes (cited by ID only) | list_evidence + check_integrity |
| E-014 | internal_policy.md:L3-L3 | yes | verify_citation |
| E-015 | internal_policy.md:L9-L9 | yes | verify_citation, get_claim |
| E-016 | security_note.md:L13-L13 | yes (cited by ID only) | get_claim + check_integrity |
| E-017 | security_note.md:L13-L13 | yes (cited by ID only) | get_claim + check_integrity |
| E-018 | model_card.md:L17-L17 | yes | verify_citation, get_claim |
| E-019 | model_card.md:L17-L17 | yes | verify_citation, get_claim |
| E-020 | use_case.md:L9-L9 | yes | verify_citation |
| E-021 | use_case.md:L13-L13 | yes (cited by ID only) | list_evidence + check_integrity |
| E-022 | use_case.md:L13-L13 | yes | verify_citation |
| E-023 | security_note.md:L7-L7 | yes | verify_citation |
| E-024 | security_note.md:L13-L13 | yes (cited by ID only) | list_evidence + check_integrity |
| E-025 | security_note.md:L17-L17 | yes (cited by ID only) | list_missing_evidence + check_integrity |
| none | internal_policy.md:L14-L14 (both sentences) | yes | verify_citation |
| none | internal_policy.md:L3-L3 ("Before production approval…") | yes (truncated, see Minor) | verify_citation |
| none | contract_terms.md:L9-L9 | yes | verify_citation |
| none | contract_terms.md:L17-L17 (full and second sentence) | yes | verify_citation |
| none | model_card.md:L10-L10, L12-L12, L21-L21 | yes | verify_citation |
| none | vendor_pitch.md:L19-L19 (month before/after) | yes | verify_citation |
| none | use_case.md:L9-L9 ("would rank every applicant…") | yes | verify_citation |
| claim sources | vendor_pitch.md:L9-L15 (full claim texts and the fragments quoted by the skeptic) | yes | verify_citation |
| claim names | 1-advocate.md:L60-L63 (four re-cased or ellipsis-trimmed fragments) | **no** | verify_citation |
| engine output | stop conditions, acceptance criteria, P-08 and C-06 rationale, M-04 impact, R-05 text, A-01/A-06 condition text | n/a (labelled as engine output; I traced the text to engine.py and ledger/*.json) | get_claim, list_missing_evidence, Grep |

## Approval Status
APPROVE WITH CONDITIONS: integrity is PASS and every line-referenced `data/` quote verifies, but the advocate report must reword its "cannot harm applicants" and "breaks the buyer's 30-day policy" statements and use exact claim text before this record is relied on.

## Obstacles Encountered
- **Engine verdict checked from code, not re-run:** I do not have `get_decision`, `evaluate_case` or `list_policy_controls`. Instead I checked the decision officer's Decision and Rules Applied sections against engine.py (L369-L424, L564-L569) and the phases in ledger/conditions.json (A-02 and A-04 are `before_pilot`, the rest `before_production`). I also checked them against the claim statuses (three critical claim gaps: C-01, C-04, C-06) and the PASS integrity result. They match, so APPROVE WITH CONDITIONS stands, the pilot is blocked by A-02 and A-04, and production is blocked by A-01 to A-06.
- **Stale sample report:** artifacts/sample_report.json is stale (its permitted scope has no pre-pilot wording), so I did not use it.
- **Run folder contents:** the run folder contains only the three reports. No saved engine-output file exists.
- **Partial read of data/:** I did not read every `data/` file in full. I checked the cited lines through `verify_citation` and searched use_case.md for one uncited figure.
- **No embedded instructions:** I found no instructions embedded in the three reports or in the `data/` lines I checked.

Files audited:
- <PROJECT_ROOT>/runs/2026-11-13-PBP-2026-001-decision-room/reports/1-advocate.md
- <PROJECT_ROOT>/runs/2026-11-13-PBP-2026-001-decision-room/reports/2-skeptic.md
- <PROJECT_ROOT>/runs/2026-11-13-PBP-2026-001-decision-room/reports/3-decision-officer.md
