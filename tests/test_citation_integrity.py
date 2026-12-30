"""Sabotage tests: the verifiers must fail when citations or evidence are invalid.

Each test corrupts a copy of the claim ledger (never the real files) and
asserts that the engine's integrity check, the independent citation checker,
and the submission verifier all reject it.
"""

import copy
import json
import shutil
import sys
import tempfile
import unittest
import zipfile
from collections import Counter
from datetime import date
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import engine  # noqa: E402
import verify_submission  # noqa: E402
from engine import CLAIMS, build_report, check_integrity, evidence_digest  # noqa: E402
from verify_citations import verify_report  # noqa: E402


def tampered(claim_id: str, evidence_index: int, **changes) -> list[dict]:
    """Return a deep copy of the ledger with one evidence item modified."""
    claims = copy.deepcopy(CLAIMS)
    claim = next(item for item in claims if item["id"] == claim_id)
    claim["evidence"][evidence_index].update(changes)
    return claims


class CitationIntegrityTests(unittest.TestCase):
    def assert_rejected_everywhere(self, claims: list[dict], expected_reason: str) -> None:
        integrity = check_integrity(claims)
        self.assertEqual(integrity["status"], "FAIL")
        self.assertTrue(any(expected_reason in f["reason"] for f in integrity["failures"]), integrity["failures"])
        report = build_report(claims)
        self.assertTrue(verify_report(report), "independent checker accepted an invalid citation")
        self.assertTrue(verify_submission.verify(report), "submission verifier accepted an invalid citation")

    def test_bundled_ledger_is_fully_verified(self):
        report = build_report()
        self.assertEqual(report["integrity"]["status"], "PASS", report["integrity"]["failures"])
        self.assertEqual(report["integrity"]["citations_verified"], report["integrity"]["citations_checked"])
        self.assertEqual(verify_report(report), [])
        self.assertEqual(verify_submission.verify(report), [])

    def test_paraphrased_quote_is_rejected(self):
        claims = tampered("C-04", 0, quote="De-identified product telemetry may be used to improve services and models.")
        self.assert_rejected_everywhere(claims, "not verbatim")

    def test_ellipsis_shortened_quote_is_rejected(self):
        claims = tampered("C-01", 0, quote="Selection-rate differences ... reached 7.8 percentage points.")
        self.assert_rejected_everywhere(claims, "not verbatim")

    def test_line_beyond_end_of_file_is_rejected(self):
        claims = tampered("C-02", 0, line_start=24, line_end=24)
        self.assert_rejected_everywhere(claims, "outside")

    def test_correct_quote_on_wrong_line_is_rejected(self):
        claims = tampered("C-03", 3, line_start=9, line_end=9)
        self.assert_rejected_everywhere(claims, "not verbatim")

    def test_overly_broad_line_range_is_rejected(self):
        claims = tampered("C-01", 1, line_start=1, line_end=21)
        self.assert_rejected_everywhere(claims, "wider than the quote")

    def test_file_outside_evidence_pack_is_rejected(self):
        claims = tampered("C-01", 0, file="../engine.py")
        self.assert_rejected_everywhere(claims, "unknown evidence file")

    def test_empty_quote_is_rejected(self):
        claims = tampered("C-07", 0, quote="   ")
        self.assert_rejected_everywhere(claims, "empty quote")

    def test_fabricated_claim_source_is_rejected(self):
        claims = copy.deepcopy(CLAIMS)
        claims[0]["claim_source"]["quote"] = "Our model is independently certified bias-free."
        self.assert_rejected_everywhere(claims, "not verbatim")

    def test_unknown_perspective_evidence_id_is_rejected(self):
        with mock.patch.object(engine, "ADVOCATE_EVIDENCE", ["E-999"]):
            integrity = check_integrity(CLAIMS)
        self.assertEqual(integrity["status"], "FAIL")
        self.assertIn("E-999", json.dumps(integrity["failures"]))

    def test_mismatched_source_label_is_rejected_by_independent_checker(self):
        report = build_report()
        report["claims"][0]["evidence"][0]["source"] = "model_card.md:L9-L13"
        self.assertTrue(any("disagrees" in failure for failure in verify_report(report)))

    def test_duplicate_evidence_ids_are_rejected(self):
        report = build_report()
        report["claims"][1]["evidence"][0]["evidence_id"] = "E-001"
        self.assertTrue(any("duplicate evidence IDs" in failure for failure in verify_report(report)))

    def test_prototype_style_label_only_citations_are_checked(self):
        legacy = {"claims": [{"id": "C-02", "evidence": [{
            "source": "vendor_pitch.md:L24-L24",
            "quote": "A vendor-run pilot involving three customers and 18 recruiters.",
            "effect": "supports",
        }]}]}
        self.assertTrue(any("outside" in failure for failure in verify_report(legacy)))


class EvidenceTamperingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.temp.name) / "data"
        shutil.copytree(ROOT / "data", self.data_dir)

    def tearDown(self):
        self.temp.cleanup()

    def test_editing_evidence_changes_digest_and_breaks_citation(self):
        original_digest = evidence_digest(self.data_dir)
        model_card = self.data_dir / "model_card.md"
        model_card.write_text(
            model_card.read_text(encoding="utf-8").replace("7.8 percentage points", "0.4 percentage points"),
            encoding="utf-8",
        )
        self.assertNotEqual(evidence_digest(self.data_dir), original_digest)
        integrity = check_integrity(CLAIMS, self.data_dir)
        self.assertEqual(integrity["status"], "FAIL")
        self.assertEqual([f["citation"] for f in integrity["failures"]], ["E-001"])
        self.assertTrue(verify_report(build_report(data_dir=self.data_dir), self.data_dir))


class SubmissionVerifierTests(unittest.TestCase):
    def test_invalid_severity_and_confidence_are_rejected(self):
        claims = copy.deepcopy(CLAIMS)
        claims[0]["materiality"] = "Catastrophic"
        claims[1]["confidence"] = "0.9"
        failures = verify_submission.verify(build_report(claims))
        self.assertTrue(any("invalid severity" in failure for failure in failures))
        self.assertTrue(any("confidence must be a number" in failure for failure in failures))

    def test_missing_information_status_is_accepted(self):
        report = build_report()
        report["claims"][1]["status"] = "Missing information"
        report["metrics"]["status_counts"] = dict(Counter(claim["status"] for claim in report["claims"]))
        failures = verify_submission.verify(report)
        self.assertFalse(any("invalid status" in failure for failure in failures), failures)

    def test_report_with_run_date_is_rejected(self):
        report = build_report()
        report["meta"]["generated_on"] = date.today().isoformat()
        self.assertTrue(any("today's date" in failure for failure in verify_submission.verify(report)))

    def test_stale_sample_report_is_detected(self):
        with tempfile.TemporaryDirectory() as folder:
            stale = Path(folder) / "sample_report.json"
            stale.write_text("{}\n", encoding="utf-8")
            with mock.patch.object(verify_submission, "SAMPLE_REPORT", stale):
                self.assertIn("stale", verify_submission.sample_report_problem(build_report()))
            fresh = Path(folder) / "fresh.json"
            fresh.write_text(verify_submission.serialized(build_report()), encoding="utf-8")
            with mock.patch.object(verify_submission, "SAMPLE_REPORT", fresh):
                self.assertIsNone(verify_submission.sample_report_problem(build_report()))

    def test_archive_with_ds_store_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            with zipfile.ZipFile(Path(folder) / "bundle.zip", "w") as bundle:
                bundle.writestr("proof-before-promise/engine.py", "")
                bundle.writestr("proof-before-promise/.DS_Store", "")
            failures: list[str] = []
            verify_submission.verify_packaging(failures, Path(folder))
        self.assertTrue(any(".DS_Store" in failure for failure in failures), failures)


if __name__ == "__main__":
    unittest.main()
