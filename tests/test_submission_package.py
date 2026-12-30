"""The submission package: a clean, deterministic ZIP and judge documents that state only true numbers."""

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import build_submission  # noqa: E402
import build_writeup  # noqa: E402
from engine import build_report  # noqa: E402

SUBMISSION = ROOT / "submission"


class ArchiveContentTests(unittest.TestCase):
    def test_exclusions(self):
        for name in (".git/config", "web/__pycache__/x.pyc", "scripts/a.pyc", ".DS_Store", "data/.DS_Store",
                     ".claude/settings.local.json", "submission/old.zip", "notes.tmp", "draft.md~"):
            self.assertTrue(build_submission.is_excluded(name), name)
        for name in ("README.md", "runs/x/record.json", "proof-before-promise-plugin/assets/icon.png", ".claude/agents/skeptic.md"):
            self.assertFalse(build_submission.is_excluded(name), name)

    def test_planned_members_include_every_required_file_and_nothing_excluded(self):
        from verify_submission import REQUIRED_FILES
        members = set(build_submission.archive_members())
        self.assertEqual([f for f in REQUIRED_FILES if f not in members], [])
        self.assertFalse([m for m in members if build_submission.is_excluded(m)])
        for folder in ("proof-before-promise-plugin/", "ledger/", "tests/", "runs/", "web/", "submission/screenshots/"):
            self.assertTrue(any(m.startswith(folder) for m in members), folder)

    def test_build_is_deterministic(self):
        with tempfile.TemporaryDirectory() as temp:
            first, second = Path(temp) / "a.zip", Path(temp) / "b.zip"
            build_submission.build(first)
            build_submission.build(second)
            self.assertEqual(first.read_bytes(), second.read_bytes())
            with zipfile.ZipFile(first) as bundle:
                names = bundle.namelist()
            self.assertEqual(names, sorted(names))
            self.assertTrue(all(n.startswith("ProofBeforePromise/") for n in names))

    def test_the_committed_archive_is_the_only_zip_and_has_no_junk(self):
        archives = sorted(SUBMISSION.glob("*.zip"))
        expected = ["ProofBeforePromise_AbrilMesa_Submission.zip"]
        if (ROOT / ".git").exists():
            self.assertEqual([a.name for a in archives], expected)  # the repository must carry the archive
        else:
            self.assertIn([a.name for a in archives], ([], expected))  # an unzipped copy cannot contain itself
        for archive in archives:
            with zipfile.ZipFile(archive) as bundle:
                names = bundle.namelist()
            self.assertFalse([n for n in names if build_submission.is_excluded(n.split("/", 1)[1])])

    def test_member_list_works_without_git(self):
        with tempfile.TemporaryDirectory() as temp:
            copy = Path(temp) / "copy"
            (copy / "web" / "__pycache__").mkdir(parents=True)
            (copy / "README.md").write_text("x", encoding="utf-8")
            (copy / "web" / "app.js").write_text("x", encoding="utf-8")
            (copy / "web" / "__pycache__" / "a.pyc").write_bytes(b"x")
            (copy / ".DS_Store").write_bytes(b"x")
            self.assertEqual(build_submission.archive_members(copy), ["README.md", "web/app.js"])


class JudgeDocumentTests(unittest.TestCase):
    def setUp(self):
        self.report = build_report()
        self.tests = build_writeup.test_count()

    def test_documented_test_counts_match_the_suite(self):
        for document in ("START_HERE.md", "mygrowthplan_description.md"):
            text = (SUBMISSION / document).read_text(encoding="utf-8")
            counts = [int(n) for n in re.findall(r"(\d+) (?:automated )?tests", text)]
            self.assertTrue(counts, document)
            self.assertEqual(set(counts), {self.tests}, document)

    def test_documents_state_the_engine_verdict_and_gates(self):
        decision = self.report["decision"]
        for document in ("START_HERE.md", "mygrowthplan_description.md", "demo_script.md", "demo_shot_list.md"):
            text = (SUBMISSION / document).read_text(encoding="utf-8")
            self.assertIn(decision["recommendation"].upper(), text.upper(), document)
        start = (SUBMISSION / "START_HERE.md").read_text(encoding="utf-8")
        for gate in decision["pilot_blocked_by"]:
            self.assertIn(gate, start)
        integrity = self.report["integrity"]
        self.assertIn(f"{integrity['citations_verified']}/{integrity['citations_checked']}", start)

    def test_every_linked_local_file_exists(self):
        for document in SUBMISSION.glob("*.md"):
            for target in re.findall(r"\]\(([^)#:]+)\)", document.read_text(encoding="utf-8")):
                self.assertTrue((document.parent / target).exists(), f"{document.name} links to missing {target}")

    def test_writeup_source_has_only_known_placeholders_and_a_real_source(self):
        source = build_writeup.SOURCE.read_text(encoding="utf-8")
        self.assertEqual(sorted(set(re.findall(r"\{\{(\w+)\}\}", source)) - set(build_writeup.values())), [])
        self.assertIn("https://ai-act-service-desk.ec.europa.eu/en/employment-0", source)
        self.assertIn("fictional", source)

    def test_writeup_pdf_is_two_or_three_pages(self):
        pages = build_writeup.page_count((SUBMISSION / "ProofBeforePromise_Writeup.pdf").read_bytes())
        self.assertIn(pages, (2, 3))

    def test_screenshots_are_real_pngs(self):
        shots = sorted((SUBMISSION / "screenshots").glob("*.png"))
        self.assertEqual(len(shots), len(build_submission_shots()))
        for shot in shots:
            self.assertEqual(shot.read_bytes()[:8], b"\x89PNG\r\n\x1a\n", shot.name)

    def test_demo_quotes_appear_in_the_recorded_run(self):
        reports = ROOT / "runs" / "2026-11-13-PBP-2026-001-decision-room"
        advocate = (reports / "reports" / "1-advocate.md").read_text(encoding="utf-8")
        skeptic = (reports / "reports" / "2-skeptic.md").read_text(encoding="utf-8")
        superseded = (reports / "superseded" / "4-claim-auditor.initial.md").read_text(encoding="utf-8")
        self.assertIn("breaks the buyer's 30-day policy", advocate)
        self.assertIn('"breaks the policy"', superseded)
        self.assertIn("not safe enough as written", skeptic)


def build_submission_shots():
    import capture_screenshots
    return capture_screenshots.SHOTS


if __name__ == "__main__":
    unittest.main()
