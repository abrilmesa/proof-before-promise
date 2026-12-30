"""Release-only freshness checks: the package a judge opens must match the code that was verified."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import verify_submission  # noqa: E402
from plugin_live_check import tree_digest  # noqa: E402


class ArchiveFreshnessTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        base = Path(self.temp.name)
        self.project, self.submission = base / "project", base / "submission"
        (self.project / "web").mkdir(parents=True)
        self.submission.mkdir()
        (self.project / "README.md").write_text("current\n", encoding="utf-8")
        (self.project / "web" / "app.js").write_text("console.log(1);\n", encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def archive(self, members: dict[str, bytes]) -> None:
        with zipfile.ZipFile(self.submission / "bundle.zip", "w") as bundle:
            bundle.writestr("ProofBeforePromise/", b"")
            for name, data in members.items():
                bundle.writestr(f"ProofBeforePromise/{name}", data)

    def problems(self) -> list[str]:
        return verify_submission.archive_problems(self.submission, self.project, ("README.md", "web/app.js"))

    def test_identical_archive_passes(self):
        self.archive({"README.md": b"current\n", "web/app.js": b"console.log(1);\n"})
        self.assertEqual(self.problems(), [])

    def test_changed_deleted_and_missing_files_are_each_reported(self):
        self.archive({"README.md": b"old\n", "agents/devils-advocate.md": b"stale\n"})
        problems = " | ".join(self.problems())
        self.assertIn("1 differ from the working tree: ['README.md']", problems)
        self.assertIn("1 no longer exist: ['agents/devils-advocate.md']", problems)
        self.assertIn("1 required files are missing from the archive: ['web/app.js']", problems)

    def test_release_flag_turns_archive_problems_into_failures(self):
        result = subprocess.run([sys.executable, str(ROOT / "scripts" / "verify_submission.py"), "--release"],
                                capture_output=True, text=True, timeout=300)
        default = subprocess.run([sys.executable, str(ROOT / "scripts" / "verify_submission.py")],
                                 capture_output=True, text=True, timeout=300)
        stale_archive = bool(verify_submission.archive_problems())
        self.assertEqual(result.returncode != 0, stale_archive or bool(verify_submission.sample_report_problem(
            verify_submission.build_report())) or bool(verify_submission.live_check_problems()))
        if stale_archive:
            self.assertIn("differ from the working tree", result.stdout)
            self.assertIn("WARNING (fails under --release)", default.stdout)
        self.assertEqual(default.returncode, 0, default.stdout)


class LiveEvidenceFreshnessTests(unittest.TestCase):
    def test_evidence_recorded_against_a_different_plugin_is_reported(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            plugin = base / "plugin"
            shutil.copytree(ROOT / "proof-before-promise-plugin", plugin, ignore=shutil.ignore_patterns("__pycache__"))
            run = base / "runs" / "live"
            run.mkdir(parents=True)
            evidence = run / "live-check.json"
            evidence.write_text(json.dumps({"digests_after": {"plugin_sha256": tree_digest(plugin, skip=())}}), encoding="utf-8")
            self.assertEqual(verify_submission.live_check_problems(base / "runs", plugin), [])
            (plugin / "README.md").write_text("changed\n", encoding="utf-8")
            problems = verify_submission.live_check_problems(base / "runs", plugin)
            self.assertEqual(len(problems), 1)
            self.assertIn("recorded against a different plugin", problems[0])


if __name__ == "__main__":
    unittest.main()
