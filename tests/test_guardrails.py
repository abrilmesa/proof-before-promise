"""Guardrails that fail if tests, verifier checks, hooks, or the skill are removed or weakened."""

import inspect
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import diff_guard  # noqa: E402
import verify_submission  # noqa: E402

MANIFEST = ROOT / "tests" / "required_tests.json"


def discovered_test_ids() -> set[str]:
    tests_dir = str(ROOT / "tests")
    suite = unittest.defaultTestLoader.discover(tests_dir, top_level_dir=tests_dir)
    ids, stack = set(), [suite]
    while stack:
        item = stack.pop()
        if isinstance(item, unittest.TestSuite):
            stack.extend(item)
        else:
            ids.add(item.id())
    return ids


class NoWeakeningTests(unittest.TestCase):
    def test_every_required_test_still_exists(self):
        required = set(json.loads(MANIFEST.read_text(encoding="utf-8"))["required_tests"])
        missing = sorted(required - discovered_test_ids())
        self.assertEqual(missing, [], "Required tests were removed or renamed")

    def test_manifest_is_not_trivially_small(self):
        required = json.loads(MANIFEST.read_text(encoding="utf-8"))["required_tests"]
        self.assertGreaterEqual(len(required), 100)

    def test_no_test_is_unconditionally_skipped_or_expected_to_fail(self):
        markers = re.compile(r"^\s*@unittest\.(skip|skipIf|skipUnless|expectedFailure)\b", re.MULTILINE)
        for path in sorted((ROOT / "tests").glob("test_*.py")):
            self.assertIsNone(markers.search(path.read_text(encoding="utf-8")), path.name)

    def test_verifier_runs_every_check_group(self):
        source = inspect.getsource(verify_submission.verify)
        for name in ("verify_integrity", "verify_derivations", "verify_missing_evidence",
                     "verify_controls_and_gates", "verify_reproducibility", "verify_packaging",
                     "verify_plugin_sync"):
            self.assertIn(f"{name}(", source)

    def test_hooks_are_registered_with_absolute_project_paths(self):
        settings = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))["hooks"]
        stop = [h["command"] for group in settings["Stop"] for h in group["hooks"]]
        bash = [h["command"] for group in settings["PreToolUse"] if group["matcher"] == "Bash" for h in group["hooks"]]
        self.assertIn('python3 "$CLAUDE_PROJECT_DIR/hooks/verify-before-stop.py"', stop)
        self.assertIn('python3 "$CLAUDE_PROJECT_DIR/hooks/block-main-push.py"', bash)
        self.assertNotIn("--release", json.dumps(settings))


class DiffGuardTests(unittest.TestCase):
    def diff(self, path: str, body: str) -> str:
        return f"diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n@@ -1,3 +1,3 @@\n{body}\n"

    def test_removed_test_and_assertion_are_flagged(self):
        findings = diff_guard.analyze_diff(self.diff("tests/test_x.py", "-    def test_gate(self):\n-        self.assertEqual(a, b)"))
        self.assertTrue(any("test method removed" in f for f in findings))
        self.assertTrue(any("assertion removed" in f for f in findings))

    def test_moved_or_reindented_line_is_not_flagged(self):
        body = "-        self.assertIn(code, {403, 404})\n+            self.assertIn(code, {403, 404})"
        self.assertEqual(diff_guard.analyze_diff(self.diff("tests/test_app.py", body)), [])

    def test_added_skip_is_flagged(self):
        findings = diff_guard.analyze_diff(self.diff("tests/test_x.py", "+    @unittest.skip('later')"))
        self.assertTrue(any("skipped" in f for f in findings))

    def test_removed_verifier_check_and_required_file_are_flagged(self):
        body = '-    require(ok, "must cite", failures)\n-    "ledger/claims.json",'
        findings = diff_guard.analyze_diff(self.diff("scripts/verify_submission.py", body))
        self.assertTrue(any("verifier check removed" in f for f in findings))
        self.assertTrue(any("required file dropped" in f for f in findings))

    def test_dropped_manifest_entry_is_flagged(self):
        findings = diff_guard.analyze_diff(self.diff("tests/required_tests.json", '-    "tests.test_engine.ReportEngineTests.test_x",'))
        self.assertTrue(any("manifest" in f for f in findings))

    def test_release_flag_in_stop_hook_code_is_flagged_but_docs_are_not(self):
        code = diff_guard.analyze_diff(self.diff("hooks/verify-before-stop.py", '+    [sys.executable, "scripts/verify_submission.py", "--release"],'))
        docs = diff_guard.analyze_diff(self.diff("hooks/verify-before-stop.py", "+submission verifier (without ``--release``)"))
        self.assertTrue(code)
        self.assertEqual(docs, [])

    def test_appending_to_a_list_is_not_a_removal_but_dropping_an_entry_is(self):
        appended = '-    "tests.a.T.test_one"\n+    "tests.a.T.test_one",\n+    "tests.a.T.test_two"'
        dropped = '-    "tests.a.T.test_one",\n-    "tests.a.T.test_two"\n+    "tests.a.T.test_one"'
        self.assertEqual(diff_guard.analyze_diff(self.diff("tests/required_tests.json", appended)), [])
        findings = diff_guard.analyze_diff(self.diff("tests/required_tests.json", dropped))
        self.assertEqual(len(findings), 1)
        self.assertIn("test_two", findings[0])

    def test_clean_addition_passes(self):
        self.assertEqual(diff_guard.analyze_diff(self.diff("tests/test_x.py", "+    def test_new(self):\n+        self.assertTrue(x)")), [])


class VerificationSkillTests(unittest.TestCase):
    def setUp(self):
        self.text = (ROOT / ".claude" / "skills" / "verify-analysis" / "SKILL.md").read_text(encoding="utf-8")
        self.frontmatter = self.text.split("---")[1]

    def test_trigger_description_names_guarded_areas(self):
        self.assertIn("name: verify-analysis", self.frontmatter)
        for area in ("engine.py", "ledger/", "hooks/", "scripts/", "tests/", "CLAUDE.md", "before saying work is done"):
            self.assertIn(area, self.frontmatter)

    def test_procedure_runs_gates_reads_diff_and_reports_evidence(self):
        for required in ("python3 -m unittest discover -s tests -v", "python3 scripts/verify_citations.py",
                         "python3 scripts/verify_submission.py", "git diff", "python3 scripts/diff_guard.py",
                         "## Verification result", "## Evidence", "## Diff review", "## Obstacles encountered",
                         "Never report PASS"):
            self.assertIn(required, self.text)


if __name__ == "__main__":
    unittest.main()
