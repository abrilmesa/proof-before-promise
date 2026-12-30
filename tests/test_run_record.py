"""Non-final decision-room run records under runs/ must stay verifiable and separate from the submission."""

import json
import sys
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import run_record  # noqa: E402
from engine import load_sources  # noqa: E402
from mcp_server import evaluate_case  # noqa: E402

RUNS = sorted(path for path in (ROOT / "runs").glob("*") if (path / "record.json").is_file())
REQUIRED_KEYS = {"run_id", "status", "inputs", "steps", "deterministic_verdict", "integrity",
                 "evidence_references", "contradicted_claims", "missing_evidence", "limitations"}


class RunRecordTests(unittest.TestCase):
    def test_at_least_one_run_record_exists(self):
        self.assertTrue(RUNS, "no run record under runs/")

    def test_every_run_record_verifies(self):
        for run_dir in RUNS:
            result = run_record.verify_run(run_dir)
            self.assertEqual(result["result"], "PASS", f"{run_dir.name}: {result['failures']}")
            self.assertGreater(result["line_cited_quotes_checked"], 0)

    def test_record_structure_roles_and_order(self):
        for run_dir in RUNS:
            record = json.loads((run_dir / "record.json").read_text(encoding="utf-8"))
            self.assertLessEqual(REQUIRED_KEYS, set(record))
            self.assertIn("NON-FINAL", record["status"])
            self.assertEqual([s["step"] for s in record["steps"]], list("abcde"))
            self.assertEqual([s["actor"] for s in record["steps"]],
                             ["mcp:evaluate_case", "advocate", "skeptic", "decision-officer", "claim-auditor"])
            for step in record["steps"][1:]:
                self.assertTrue((run_dir / step["report"]).is_file(), step["report"])
                self.assertTrue(step["allowed_tools"], step["actor"])
            self.assertEqual(record["integrity"]["status"], "PASS")

    def test_missing_evidence_is_recorded_separately_from_contradictions(self):
        for run_dir in RUNS:
            record = json.loads((run_dir / "record.json").read_text(encoding="utf-8"))
            contradicting = {e for c in record["contradicted_claims"] for e in c["contradicting_evidence"]}
            self.assertTrue(contradicting)
            self.assertFalse({m["id"] for m in record["missing_evidence"]} & contradicting)
            for entry in record["missing_evidence"]:
                self.assertIn(entry["absence_type"], {"documented_absence", "not_supplied", "not_in_record"})

    def test_every_superseded_report_is_kept_with_a_reason(self):
        for run_dir in RUNS:
            record = json.loads((run_dir / "record.json").read_text(encoding="utf-8"))
            on_disk = sorted(f"superseded/{p.name}" for p in (run_dir / "superseded").glob("*.md"))
            self.assertEqual([entry["file"] for entry in record["superseded_reports"]], on_disk)
            for entry in record["superseded_reports"]:
                self.assertGreater(len(entry["reason"]), 40, entry["file"])

    def test_runs_are_not_part_of_the_submission(self):
        """Run records are never submission documents; inside the project ZIP they stay verified, NON-FINAL copies.

        Phase 5A (approved by the author): the project ZIP now carries runs/ so the unzipped dashboard
        can show the recorded agent run and its tests can verify it. That is only allowed when every
        archived run file is byte-identical to the verified working tree and every archived record is
        marked NON-FINAL; no run record may ever sit among the files in submission/.

        Phase 5B (approved by the author): "byte-identical" now means identical to the declared
        privacy-safe distribution. Every run file is the canonical bytes, except the four declared
        reports, which must be the canonical bytes with exactly the declared project-root substitution
        (re-checked here) and must match DISTRIBUTION_REDACTIONS.json in the archive.
        """
        import build_submission

        self.assertFalse(list((ROOT / "submission").rglob("record.json")))
        self.assertFalse(list((ROOT / "submission").rglob("live-check.json")))
        archives = list((ROOT / "submission").glob("*.zip"))
        distribution = build_submission.distribution_files() if archives else {}
        for archive in archives:
            with zipfile.ZipFile(archive) as bundle:
                manifest = json.loads(bundle.read(build_submission.ROOT_FOLDER + build_submission.MANIFEST_NAME))
                declared = {entry["path"]: entry for entry in manifest["files"]}
                runs = [n for n in bundle.namelist() if (n.startswith("runs/") or "/runs/" in n) and not n.endswith("/")]
                for name in runs:
                    relative = name.split("/runs/", 1)[1] if "/runs/" in name else name[len("runs/"):]
                    source = ROOT / "runs" / relative
                    self.assertTrue(source.is_file(), f"{archive.name}: {name} has no verified source")
                    archived = bundle.read(name)
                    self.assertEqual(archived, distribution["runs/" + relative], f"{archive.name}: {name} differs from the verified run")
                    if "runs/" + relative in declared:
                        entry = declared["runs/" + relative]
                        if str(ROOT.resolve()).encode() in source.read_bytes():  # source repository: re-check the exact substitution
                            build_submission.check_redaction(source.read_bytes(), archived, str(ROOT.resolve()), entry["replacements"])
                        self.assertEqual(build_submission.sha256(archived), entry["redacted_sha256"], name)
                    else:
                        self.assertEqual(archived, source.read_bytes(), f"{archive.name}: {name} is not a declared redaction")
                    if name.endswith(("record.json", "live-check.json")):
                        self.assertIn("NON-FINAL", json.loads(bundle.read(name))["status"], name)
        for run_dir in RUNS:
            self.assertEqual(run_record.verify_run(run_dir)["result"], "PASS", run_dir.name)


class RunRecordCheckerTests(unittest.TestCase):
    """The checker itself must reject fabricated quotes, a re-worded verdict, and absence-as-contradiction."""

    def setUp(self):
        self.sources = load_sources()
        self.case = evaluate_case({})

    def test_fabricated_or_misplaced_line_cited_quote_is_rejected(self):
        for text in ('"Production access requires multifactor authentication." (security_note.md:L6-L6)',
                     'security_note.md:L7-L7: "Production access requires multi-factor authentication and is logged."'):
            count, failures = run_record.check_cited_quotes("t", text, self.sources)
            self.assertEqual((count, len(failures)), (1, 1), text)

    def test_quote_is_not_bound_to_a_following_sentence_label(self):
        text = ('contract_terms.md:L9-L9: "TalentSignal AI may add or replace subprocessors after providing 15 days\' notice." '
                'contract_terms.md:L17-L17: "Aggregate liability is capped at fees paid during the previous six months."')
        count, failures = run_record.check_cited_quotes("t", text, self.sources)
        self.assertEqual((count, failures), (2, []))

    def test_unlocated_quotation_is_rejected(self):
        pack = [line for lines in self.sources.values() for line in lines]
        _, failures = run_record.check_all_quotes("t", 'The vendor says "the model was audited by a third party".',
                                                  pack, run_record.engine_strings(self.case))
        self.assertEqual(len(failures), 1)

    def test_reworded_verdict_is_rejected(self):
        record = {"deterministic_verdict": {"recommendation": self.case["decision"]["recommendation"]}}
        officer = "## Decision\nAPPROVE the pilot now.\n## Rules Applied\nR-04\n"
        failures = run_record.check_verdict(record, self.case, officer)
        self.assertTrue(any("recommendation" in f for f in failures))
        self.assertTrue(any("R-05" in f for f in failures))

    def test_missing_evidence_listed_as_contradiction_is_rejected(self):
        skeptic = "## Contradictions Found\n- C-01 · M-01 shows the claim is false\n## Next\n"
        self.assertEqual(run_record.check_separation(skeptic, self.case),
                         ["skeptic lists missing evidence M-01 under Contradictions Found"])

    def test_missing_evidence_named_only_to_disclaim_contradiction_is_accepted(self):
        skeptic = ("## Contradictions Found\n- C-01 · E-001 defeats the claim. "
                   "The absent audit (E-002, M-01) is a missing-evidence issue, not a second contradiction.\n## Next\n")
        self.assertEqual(run_record.check_separation(skeptic, self.case), [])

    def test_single_line_label_is_checked(self):
        count, failures = run_record.check_cited_quotes(
            "t", '("no plan yet for monitoring selection rates", use_case.md:L9)', self.sources)
        self.assertEqual((count, len(failures)), (1, 1))

    def test_report_line_citation_must_match_that_report_line(self):
        reports = {"1-advocate.md": ["## Position", "Retention is 90 days plus 30 days of backups."]}
        good = '1-advocate.md:L2: "Retention is 90 days plus 30 days of backups"'
        bad = '1-advocate.md:L1: "Retention is 90 days plus 30 days of backups"'
        self.assertEqual(run_record.check_cited_quotes("t", good, self.sources, reports), (1, []))
        self.assertEqual(len(run_record.check_cited_quotes("t", bad, self.sources, reports)[1]), 1)
        # A report a later agent has not seen yet is not a valid source.
        self.assertEqual(len(run_record.check_cited_quotes("t", good, self.sources, {})[1]), 1)

    def test_self_reference_needs_the_text_elsewhere_in_the_report(self):
        own = 'Rows marked "cited by ID only" are listed. | E-004 | yes (cited by ID only) |'
        self.assertEqual(run_record.check_all_quotes("t", own, [], [])[1], [])
        self.assertEqual(len(run_record.check_all_quotes("t", 'Rows marked "cited by ID only" are listed.', [], [])[1]), 1)

    def test_quote_of_an_earlier_report_is_accepted_only_verbatim(self):
        prior = ["A shadow pilot cannot harm applicants because rankings cannot remove anyone."]
        located, failures = run_record.check_all_quotes("t", 'The advocate says "cannot harm applicants".', [], [], prior)
        self.assertEqual(failures, [])
        self.assertIn("earlier agent report", located[0]["found"])
        _, failures = run_record.check_all_quotes("t", 'The advocate says "will never harm applicants".', [], [], prior)
        self.assertEqual(len(failures), 1)


if __name__ == "__main__":
    unittest.main()
