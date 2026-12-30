import json
import unittest
from datetime import date
from pathlib import Path

import engine
from engine import build_report


class ReportEngineTests(unittest.TestCase):
    def setUp(self):
        self.report = build_report()

    def test_report_contains_expected_claims_and_decision(self):
        self.assertEqual(self.report["metrics"]["claims"], 7)
        self.assertEqual(self.report["metrics"]["critical_gaps"], 3)
        self.assertEqual(
            self.report["executive_summary"]["recommendation"],
            "APPROVE WITH CONDITIONS",
        )
        self.assertEqual(self.report["decision"]["permitted"], "60-day shadow-mode pilot")

    def test_high_risk_privacy_claim_is_contradicted(self):
        claim = next(item for item in self.report["claims"] if item["id"] == "C-04")
        self.assertEqual(claim["status"], "Contradicted")
        self.assertEqual(claim["severity"], "Critical")

    def test_every_claim_has_traceable_evidence(self):
        for claim in self.report["claims"]:
            self.assertTrue(claim["evidence"], claim["id"])
            for evidence in claim["evidence"]:
                self.assertTrue(evidence["source"])
                self.assertTrue(evidence["quote"])
                self.assertTrue(evidence["effect"])
                self.assertRegex(evidence["evidence_id"], r"^E-\d{3}$")
        self.assertEqual(self.report["integrity"]["status"], "PASS", self.report["integrity"]["failures"])

    def test_evidence_ids_are_unique_and_stable(self):
        ids = [e["evidence_id"] for claim in self.report["claims"] for e in claim["evidence"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(ids[0], "E-001")

    def test_report_is_byte_identical_across_runs(self):
        first = json.dumps(build_report(), indent=2)
        second = json.dumps(build_report(), indent=2)
        self.assertEqual(first, second)

    def test_report_does_not_depend_on_the_run_date(self):
        serialized = json.dumps(build_report())
        self.assertNotIn(date.today().isoformat(), serialized)
        self.assertNotIn("generated_on", self.report["meta"])
        engine_source = Path(engine.__file__).read_text(encoding="utf-8")
        self.assertNotRegex(engine_source, r"date\.today|datetime\.now|time\.time\(|random\.")

    def test_report_records_evidence_fingerprint(self):
        self.assertRegex(self.report["meta"]["evidence_sha256"], r"^[0-9a-f]{64}$")
        self.assertEqual(self.report["meta"]["evidence_sha256"], self.report["integrity"]["evidence_sha256"])

    def test_metrics_match_claim_statuses(self):
        calculated = {}
        for claim in self.report["claims"]:
            calculated[claim["status"]] = calculated.get(claim["status"], 0) + 1
        self.assertEqual(self.report["metrics"]["status_counts"], calculated)

    def test_conditions_and_stop_rules_are_explicit(self):
        self.assertGreaterEqual(len(self.report["decision"]["conditions"]), 4)
        self.assertGreaterEqual(len(self.report["decision"]["stop_conditions"]), 3)


if __name__ == "__main__":
    unittest.main()
