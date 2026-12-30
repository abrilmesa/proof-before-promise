"""Tests for the claim ledger, missing-evidence register, control matrix, and decision rules."""

import copy
import json
from collections import Counter
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import engine  # noqa: E402
import verify_submission  # noqa: E402
from engine import (  # noqa: E402
    LEDGER, assess_control, build_report, check_integrity, classify_claim, resolve_claims,
)
from verify_citations import verify_report  # noqa: E402


def ledger_copy() -> dict:
    return copy.deepcopy(LEDGER)


def conditions_copy() -> list[dict]:
    return copy.deepcopy(LEDGER["conditions"])


def by_id(items: list[dict], item_id: str) -> dict:
    return next(item for item in items if item["id"] == item_id)


class ClaimStatusTests(unittest.TestCase):
    """Every status in the taxonomy, derived only from evidence effects."""

    def test_contradicted_when_any_evidence_contradicts(self):
        self.assertEqual(classify_claim(["supports", "contradicts"]), "Contradicted")

    def test_supported_only_with_unqualified_support(self):
        self.assertEqual(classify_claim(["supports", "supports", "context"]), "Supported")

    def test_partially_supported_when_support_is_weakened_or_partial(self):
        self.assertEqual(classify_claim(["supports", "weakens"]), "Partially supported")
        self.assertEqual(classify_claim(["partially_supports"]), "Partially supported")

    def test_unsupported_when_record_addresses_claim_without_support(self):
        self.assertEqual(classify_claim(["weakens", "context"]), "Unsupported")

    def test_missing_information_when_record_is_silent(self):
        self.assertEqual(classify_claim([]), "Missing information")

    def test_every_taxonomy_status_is_reachable(self):
        reached = {classify_claim(e) for e in (["contradicts"], ["supports"], ["supports", "weakens"], ["weakens"], [])}
        self.assertEqual(reached, set(engine.STATUSES))

    def test_bundled_statuses_follow_from_evidence(self):
        statuses = {c["id"]: c["status"] for c in build_report()["claims"]}
        self.assertEqual(statuses, {
            "C-01": "Contradicted", "C-02": "Partially supported", "C-03": "Partially supported",
            "C-04": "Contradicted", "C-05": "Partially supported", "C-06": "Unsupported", "C-07": "Contradicted",
        })

    def test_completely_unbiased_claim_is_contradicted(self):
        claim = by_id(build_report()["claims"], "C-01")
        self.assertIn("completely unbiased", claim["claim"])
        self.assertEqual(claim["status"], "Contradicted")

    def test_status_is_derived_not_stored_in_ledger(self):
        self.assertTrue(all("status" not in claim for claim in LEDGER["claims"]))

    def test_every_claim_has_required_ledger_fields(self):
        for claim in build_report()["claims"]:
            for field in ("id", "claim", "claim_source", "evidence", "status", "confidence", "rationale", "would_change_assessment"):
                self.assertTrue(claim.get(field), f"{claim['id']} missing {field}")
            self.assertTrue(0 < claim["confidence"] <= 1)
            self.assertEqual(claim["claim"], claim["claim_source"]["quote"])


class MissingEvidenceTests(unittest.TestCase):
    """Absence of evidence is recorded separately and never proves a claim false."""

    def setUp(self):
        self.report = build_report()
        self.entries = self.report["missing_evidence"]

    def test_register_covers_all_absence_types(self):
        self.assertEqual({e["absence_type"] for e in self.entries}, {"documented_absence", "not_supplied", "not_in_record"})

    def test_entries_have_required_fields(self):
        for entry in self.entries:
            for field in ("id", "artifact", "why_it_matters", "owner", "requested_evidence", "impact"):
                self.assertTrue(entry[field], f"{entry['id']} missing {field}")

    def test_documented_absence_is_cited_and_silence_is_not(self):
        for entry in self.entries:
            if entry["absence_type"] == "not_in_record":
                self.assertEqual(entry["citations"], [])
            else:
                self.assertTrue(entry["citations"], entry["id"])

    def test_missing_evidence_references_do_not_change_status(self):
        claims = copy.deepcopy(engine.CLAIMS)
        for claim in claims:
            claim["missing_evidence"] = []
        stripped = {c["id"]: c["status"] for c in build_report(claims)["claims"]}
        original = {c["id"]: c["status"] for c in self.report["claims"]}
        self.assertEqual(stripped, original)

    def test_claim_with_only_missing_evidence_is_missing_information_not_false(self):
        claims = copy.deepcopy(engine.CLAIMS)
        by_id(claims, "C-03")["evidence"] = []
        status = by_id(build_report(claims)["claims"], "C-03")["status"]
        self.assertEqual(status, "Missing information")
        self.assertNotIn(status, {"Contradicted", "Unsupported"})

    def test_unsupported_is_distinct_from_missing_information(self):
        claims = copy.deepcopy(engine.CLAIMS)
        by_id(claims, "C-03")["evidence"] = [e for e in by_id(claims, "C-03")["evidence"] if e["effect"] == "weakens"]
        self.assertEqual(by_id(build_report(claims)["claims"], "C-03")["status"], "Unsupported")

    def test_documented_absence_without_citation_fails_integrity(self):
        ledger = ledger_copy()
        by_id(ledger["missing_evidence"], "M-02")["evidence_ids"] = []
        self.assertEqual(check_integrity(resolve_claims(ledger), ledger=ledger)["status"], "FAIL")

    def test_not_in_record_with_citation_fails_integrity(self):
        ledger = ledger_copy()
        by_id(ledger["missing_evidence"], "M-08")["evidence_ids"] = ["E-001"]
        self.assertEqual(check_integrity(resolve_claims(ledger), ledger=ledger)["status"], "FAIL")


class PolicyControlTests(unittest.TestCase):
    """Every control outcome, derived from findings and gaps."""

    def test_fail_on_any_conflict(self):
        self.assertEqual(assess_control(["meets", "conflicts"], []), "FAIL")

    def test_pass_only_when_fully_met(self):
        self.assertEqual(assess_control(["meets"], []), "PASS")

    def test_partial_when_incomplete(self):
        self.assertEqual(assess_control(["meets", "partially_meets"], []), "PARTIAL")
        self.assertEqual(assess_control(["meets"], ["M-01"]), "PARTIAL")

    def test_missing_when_only_gaps(self):
        self.assertEqual(assess_control([], ["M-08"]), "MISSING")

    def test_bundled_matrix(self):
        outcomes = {c["id"]: c["outcome"] for c in build_report()["policy_controls"]}
        self.assertEqual(outcomes, {f"P-0{i}": "FAIL" for i in range(1, 8)} | {"P-08": "PASS"})

    def test_all_outcomes_reachable_through_report(self):
        ledger = ledger_copy()
        by_id(ledger["controls"], "P-01")["findings"] = [{"evidence_id": "E-011", "effect": "partially_meets"}]
        by_id(ledger["controls"], "P-05")["findings"] = []
        by_id(ledger["controls"], "P-05")["gaps"] = ["M-08"]
        outcomes = {c["id"]: c["outcome"] for c in build_report(resolve_claims(ledger), ledger=ledger)["policy_controls"]}
        self.assertEqual({outcomes["P-01"], outcomes["P-02"], outcomes["P-05"], outcomes["P-08"]}, {"PARTIAL", "FAIL", "MISSING", "PASS"})

    def test_every_requirement_is_cited_verbatim(self):
        for control in build_report()["policy_controls"]:
            self.assertEqual(control["requirement"]["file"], "internal_policy.md")
            self.assertTrue(control["findings"] or control["gaps"])

    def test_control_with_no_findings_or_gaps_fails_integrity(self):
        ledger = ledger_copy()
        by_id(ledger["controls"], "P-08")["findings"] = []
        self.assertEqual(check_integrity(resolve_claims(ledger), ledger=ledger)["status"], "FAIL")


class DecisionRuleTests(unittest.TestCase):
    """Boundaries of rules R-01 to R-06, including both pre-pilot gates."""

    def decide(self, **kwargs) -> dict:
        return build_report(**kwargs)["decision"]

    def test_default_is_conditional_with_pilot_blocked_by_both_gates(self):
        decision = self.decide()
        self.assertEqual(decision["recommendation"], "APPROVE WITH CONDITIONS")
        self.assertFalse(decision["pilot_may_start"])
        self.assertEqual(decision["pilot_blocked_by"], ["A-02", "A-04"])

    def test_pre_pilot_gates_are_data_use_and_retention(self):
        conditions = {c["id"]: c for c in LEDGER["conditions"]}
        self.assertEqual(conditions["A-02"]["closes_controls"], ["P-06"])
        self.assertEqual(conditions["A-04"]["closes_controls"], ["P-05"])
        self.assertEqual(sorted(c["id"] for c in LEDGER["conditions"] if c["phase"] == "before_pilot"), ["A-02", "A-04"])

    def test_data_use_addendum_alone_does_not_open_pilot(self):
        decision = self.decide(satisfied=["A-02"])
        self.assertFalse(decision["pilot_may_start"])
        self.assertEqual(decision["pilot_blocked_by"], ["A-04"])

    def test_retention_gate_alone_does_not_open_pilot(self):
        decision = self.decide(satisfied=["A-04"])
        self.assertFalse(decision["pilot_may_start"])
        self.assertEqual(decision["pilot_blocked_by"], ["A-02"])

    def test_both_pre_pilot_gates_open_pilot_but_not_production(self):
        decision = self.decide(satisfied=["A-02", "A-04"])
        self.assertTrue(decision["pilot_may_start"])
        self.assertEqual(decision["recommendation"], "APPROVE WITH CONDITIONS")
        self.assertFalse(decision["production_gates_cleared"])
        self.assertEqual(decision["production_blocked_by"], ["A-01", "A-03", "A-05", "A-06"])

    def test_production_gates_never_self_authorize(self):
        decision = self.decide(satisfied=[c["id"] for c in LEDGER["conditions"]])
        self.assertTrue(decision["production_gates_cleared"])
        self.assertIn("human approval", decision["production_status"])

    def test_unknown_satisfied_condition_is_rejected(self):
        with self.assertRaises(ValueError):
            build_report(satisfied=["A-99"])

    def test_each_missing_condition_field_triggers_reject(self):
        for field in ("owner", "evidence_required", "acceptance_criterion", "deadline"):
            conditions = conditions_copy()
            conditions[0][field] = ""
            decision = self.decide(conditions=conditions)
            self.assertEqual(decision["recommendation"], "REJECT", field)
            self.assertEqual(decision["rules_applied"][0]["id"], "R-02")
            self.assertFalse(decision["pilot_may_start"])

    def test_unclosed_non_pass_control_triggers_reject(self):
        conditions = [c for c in conditions_copy() if c["id"] != "A-05"]
        decision = self.decide(conditions=conditions)
        self.assertEqual(decision["recommendation"], "REJECT")
        self.assertIn("P-07", decision["rules_applied"][0]["outcome"])

    def test_integrity_failure_withholds_recommendation(self):
        claims = copy.deepcopy(engine.CLAIMS)
        claims[0]["evidence"][0]["quote"] = "The model is fair."
        decision = self.decide(claims=claims, satisfied=["A-02", "A-04"])
        self.assertTrue(decision["recommendation"].startswith("NO RECOMMENDATION"))
        self.assertFalse(decision["pilot_may_start"])

    def test_approve_requires_all_pass_no_critical_gaps_and_no_conditions(self):
        ledger = ledger_copy()
        for control in ledger["controls"]:
            control["findings"], control["gaps"] = [{"evidence_id": "E-018", "effect": "meets"}], []
        ledger["conditions"], ledger["missing_evidence"] = [], []
        claims = [c for c in resolve_claims(ledger) if c["materiality"] != "Critical"]
        for claim in claims:
            claim["missing_evidence"] = []
        decision = build_report(claims, ledger=ledger)["decision"]
        self.assertEqual(decision["recommendation"], "APPROVE")
        critical = [c for c in resolve_claims(ledger) if c["id"] == "C-01"]
        for claim in critical:
            claim["missing_evidence"] = []
        self.assertEqual(build_report(claims + critical, ledger=ledger)["decision"]["recommendation"], "APPROVE WITH CONDITIONS")


class ReproducibilityAndTamperTests(unittest.TestCase):
    def test_identical_output_on_rerun_with_and_without_gates(self):
        for satisfied in ((), ("A-02", "A-04")):
            first = json.dumps(build_report(satisfied=satisfied), indent=2)
            self.assertEqual(first, json.dumps(build_report(satisfied=satisfied), indent=2))

    def test_mutating_a_report_never_changes_the_ledger(self):
        snapshot = json.dumps(LEDGER, sort_keys=True)
        report = build_report()
        by_id(report["decision"]["conditions"], "A-04")["phase"] = "before_production"
        report["claims"][0]["missing_evidence"].append("M-99")
        report["policy_controls"][0]["gaps"].append("M-99")
        report["missing_evidence"][0]["related_claims"].append("C-99")
        self.assertEqual(json.dumps(LEDGER, sort_keys=True), snapshot)
        self.assertEqual(build_report()["decision"]["pilot_blocked_by"], ["A-02", "A-04"])

    def test_ledger_fingerprint_is_recorded(self):
        report = build_report()
        self.assertRegex(report["meta"]["ledger_sha256"], r"^[0-9a-f]{64}$")

    def test_tampered_register_entry_is_rejected(self):
        ledger = ledger_copy()
        ledger["evidence"]["E-016"]["quote"] = "Application content is retained for 30 days."
        report = build_report(resolve_claims(ledger), ledger=ledger)
        self.assertEqual(report["integrity"]["status"], "FAIL")
        self.assertTrue(verify_report(report))
        self.assertTrue(verify_submission.verify(report))

    def test_claim_citation_diverging_from_register_is_rejected(self):
        claims = copy.deepcopy(engine.CLAIMS)
        claims[0]["evidence"][0].update(evidence_id="E-002")
        failures = check_integrity(claims)["failures"]
        self.assertTrue(any("does not match the evidence register" in f["reason"] for f in failures))

    def test_hand_edited_status_is_rejected(self):
        report = build_report()
        report["claims"][0]["status"] = "Supported"
        report["metrics"]["status_counts"] = dict(Counter(c["status"] for c in report["claims"]))
        self.assertTrue(any("does not follow from its evidence" in f for f in verify_submission.verify(report)))

    def test_hand_edited_control_outcome_is_rejected(self):
        report = build_report()
        by_id(report["policy_controls"], "P-06")["outcome"] = "PASS"
        self.assertTrue(any("P-06: outcome" in f for f in verify_submission.verify(report)))

    def test_moving_retention_gate_after_pilot_is_rejected(self):
        report = build_report()
        by_id(report["decision"]["conditions"], "A-04")["phase"] = "before_production"
        self.assertTrue(any("retention gate must be satisfied before the pilot" in f for f in verify_submission.verify(report)))

    def test_pilot_marked_startable_with_open_gates_is_rejected(self):
        report = build_report()
        report["decision"]["pilot_may_start"] = True
        self.assertTrue(any("startable while pre-pilot gates are open" in f for f in verify_submission.verify(report)))

    def test_missing_entry_without_owner_is_rejected(self):
        report = build_report()
        report["missing_evidence"][0]["owner"] = ""
        self.assertTrue(any("missing owner" in f for f in verify_submission.verify(report)))


if __name__ == "__main__":
    unittest.main()
