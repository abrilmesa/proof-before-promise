"""Tests for the Stop hook (verification gate and loop guard) and the Bash safety guard."""

import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
STOP_HOOK = ROOT / "hooks" / "verify-before-stop.py"
GUARD_HOOK = ROOT / "hooks" / "block-main-push.py"
PY = sys.executable


def load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


stop_hook = load_module(STOP_HOOK, "verify_before_stop")
guard = load_module(GUARD_HOOK, "block_main_push")

FAILING = ["deliberate failure", [PY, "-c", "print('BROKEN CITATION E-001'); raise SystemExit(1)"]]
PASSING = ["passing check", [PY, "-c", "print('ok')"]]


class StopHookTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.state = Path(self.temp.name) / "state.json"

    def tearDown(self):
        self.temp.cleanup()

    def run_stop(self, checks, payload=None, raw=None, extra_env=None, project=None):
        env = {k: v for k, v in os.environ.items() if k != stop_hook.RUNNING_ENV}
        env.update({stop_hook.CHECKS_ENV: json.dumps(checks), stop_hook.STATE_ENV: str(self.state)})
        if project:
            env["CLAUDE_PROJECT_DIR"] = str(project)
        env.update(extra_env or {})
        stdin = raw if raw is not None else json.dumps(payload or {"session_id": "s1", "stop_hook_active": False})
        result = subprocess.run([PY, str(STOP_HOOK)], input=stdin, capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout) if result.stdout.strip() else None

    def test_failing_check_blocks_and_feeds_back_output(self):
        response = self.run_stop([FAILING])
        self.assertEqual(response["decision"], "block")
        self.assertIn("deliberate failure (exit 1)", response["reason"])
        self.assertIn("BROKEN CITATION E-001", response["reason"])
        self.assertIn("do not weaken", response["reason"])

    def test_passing_checks_allow_silently(self):
        self.assertIsNone(self.run_stop([PASSING, PASSING]))

    def test_only_failing_checks_are_reported(self):
        response = self.run_stop([PASSING, FAILING])
        self.assertIn("deliberate failure", response["reason"])
        self.assertNotIn("passing check", response["reason"])

    def test_loop_guard_blocks_at_most_max_times_then_releases(self):
        first = self.run_stop([FAILING], {"session_id": "s1", "stop_hook_active": False})
        self.assertIn(f"block 1 of {stop_hook.MAX_CONSECUTIVE_BLOCKS}", first["reason"])
        for attempt in range(2, stop_hook.MAX_CONSECUTIVE_BLOCKS + 1):
            again = self.run_stop([FAILING], {"session_id": "s1", "stop_hook_active": True})
            self.assertIn(f"block {attempt} of", again["reason"])
        released = self.run_stop([FAILING], {"session_id": "s1", "stop_hook_active": True})
        self.assertNotIn("decision", released)
        self.assertIn("still failing", released["systemMessage"])
        self.assertIn("Do not treat this work as verified", released["systemMessage"])

    def test_fresh_stop_resets_the_count(self):
        self.run_stop([FAILING], {"session_id": "s1", "stop_hook_active": False})
        self.run_stop([FAILING], {"session_id": "s1", "stop_hook_active": True})
        fresh = self.run_stop([FAILING], {"session_id": "s1", "stop_hook_active": False})
        self.assertIn("block 1 of", fresh["reason"])

    def test_passing_run_clears_loop_state(self):
        self.run_stop([FAILING], {"session_id": "s1", "stop_hook_active": False})
        self.assertIsNone(self.run_stop([PASSING], {"session_id": "s1", "stop_hook_active": True}))
        self.assertNotIn("s1", json.loads(self.state.read_text()))

    def test_sessions_are_counted_independently(self):
        for _ in range(2):
            self.run_stop([FAILING], {"session_id": "a", "stop_hook_active": True})
        other = self.run_stop([FAILING], {"session_id": "b", "stop_hook_active": True})
        self.assertIn("block 1 of", other["reason"])

    def test_recursion_guard_exits_without_running_checks(self):
        self.assertIsNone(self.run_stop([FAILING], extra_env={stop_hook.RUNNING_ENV: "1"}))

    def test_malformed_payload_still_runs_checks(self):
        self.assertEqual(self.run_stop([FAILING], raw="not json")["decision"], "block")

    def test_default_gates_are_tests_citations_and_verifier_without_release(self):
        commands = [" ".join(argv) for _, argv in stop_hook.DEFAULT_CHECKS]
        self.assertTrue(any("unittest discover -s tests" in c for c in commands))
        self.assertTrue(any(c.endswith("scripts/verify_citations.py") for c in commands))
        self.assertTrue(any(c.endswith("scripts/verify_submission.py") for c in commands))
        self.assertFalse(any("--release" in c for c in commands))
        self.assertEqual(len(commands), 3)

    def test_real_broken_citation_is_blocked_and_repair_is_accepted(self):
        project = Path(self.temp.name) / "project"
        project.mkdir()
        for item in ("engine.py", "data", "ledger", "scripts"):
            source = ROOT / item
            (shutil.copytree if source.is_dir() else shutil.copy2)(source, project / item)
        checks = [["independent citation checker", [PY, "scripts/verify_citations.py"]]]
        self.assertIsNone(self.run_stop(checks, project=project))

        evidence = project / "ledger" / "evidence.json"
        original = evidence.read_text(encoding="utf-8")
        evidence.write_text(original.replace("retained for 90 days", "retained for 30 days"), encoding="utf-8")
        response = self.run_stop(checks, project=project)
        self.assertEqual(response["decision"], "block")
        self.assertIn("E-016", response["reason"])
        self.assertIn("not found verbatim", response["reason"])

        evidence.write_text(original, encoding="utf-8")
        self.assertIsNone(self.run_stop(checks, {"session_id": "s1", "stop_hook_active": True}, project=project))


class BashGuardTests(unittest.TestCase):
    BLOCKED = {
        "git push origin main": "main",
        "git push origin HEAD:main": "main",
        "git push --force origin +feature:refs/heads/master": "master",
        "git push --all origin": "every branch",
        "git push --mirror origin": "every branch",
        "git reset --hard HEAD~1": "reset --hard",
        "git clean -fdx": "clean -f",
        "git checkout -- .": "discards every",
        "git restore .": "discards every",
        "git branch -D main": "Deleting main",
        "git filter-branch --tree-filter 'rm x' HEAD": "rewrites",
        "git rm data/model_card.md": "evidence pack",
        "rm -rf data": "evidence pack",
        "rm data/vendor_pitch.md": "evidence pack",
        "rm ledger/claims.json": "evidence ledger",
        "rm -rf .git": "Git repository",
        "rm -rf *": "every file in the project root",
        "rm -rf ..": "project root",
        "rm -rf /": "project root",
        "cd data && rm *.md": "evidence pack",
        "bash -c 'rm -rf ledger'": "evidence ledger",
        "sudo rm -rf data": "evidence pack",
        "echo hacked > data/model_card.md": "Redirecting",
        "cat x >> ledger/evidence.json": "Redirecting",
        "find data -name '*.md' -delete": "find",
        "mv data /tmp/elsewhere": "move",
        "shred -u ledger/claims.json": "evidence ledger",
    }
    ALLOWED = (
        "git push origin feature/claude-improvements",
        "git push -u origin main-fix",
        "git commit -m \"Fix main bug; do not rm -rf data\"",
        "git commit -F - <<'MSG'\nThe vendor's claim: git push origin main\nMSG",
        "git status && git diff main...HEAD",
        "git log --oneline main..HEAD",
        "git checkout main",
        "git checkout -b feature/next",
        "git reset --soft HEAD~1",
        "git restore --staged .",
        "git clean -n",
        "git rm --cached .claude/settings.local.json",
        "python3 -m unittest discover -s tests -v",
        "python3 scripts/verify_submission.py",
        "rm -rf tests/__pycache__ __pycache__",
        "rm /tmp/scratch-output.txt",
        "cat data/model_card.md | grep bias > /tmp/out.txt",
        "echo 'git push origin main'",
        "ls -la data ledger",
    )

    def test_dangerous_commands_are_refused_with_reasons(self):
        for command, expected in self.BLOCKED.items():
            with self.subTest(command=command):
                reason = guard.check_command(command, ROOT, ROOT)
                self.assertIsNotNone(reason, command)
                self.assertIn(expected, reason)

    def test_normal_development_commands_are_allowed(self):
        for command in self.ALLOWED:
            with self.subTest(command=command):
                self.assertIsNone(guard.check_command(command, ROOT, ROOT))

    def test_bare_push_is_blocked_only_on_main(self):
        if shutil.which("git") is None:
            self.skipTest("git not installed")
        with tempfile.TemporaryDirectory() as folder:
            repo = Path(folder)
            git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
            subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
            subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "init"], cwd=repo, check=True)
            self.assertIn("bare `git push`", guard.check_command("git push", repo, repo))
            self.assertIn("would update main", guard.check_command("git push origin HEAD", repo, repo))
            subprocess.run(["git", "checkout", "-q", "-b", "feature"], cwd=repo, check=True)
            self.assertIsNone(guard.check_command("git push", repo, repo))
            self.assertIsNone(guard.check_command("git push origin HEAD", repo, repo))

    def run_guard(self, payload):
        result = subprocess.run([PY, str(GUARD_HOOK)], input=json.dumps(payload), capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout) if result.stdout.strip() else None

    def test_push_to_main_is_denied_end_to_end(self):
        response = self.run_guard({"tool_name": "Bash", "tool_input": {"command": "git push origin main"}, "cwd": str(ROOT)})
        output = response["hookSpecificOutput"]
        self.assertEqual(output["hookEventName"], "PreToolUse")
        self.assertEqual(output["permissionDecision"], "deny")
        self.assertIn("feature branch", output["permissionDecisionReason"])

    def test_safe_command_is_allowed_end_to_end(self):
        self.assertIsNone(self.run_guard({"tool_name": "Bash", "tool_input": {"command": "python3 -m unittest"}, "cwd": str(ROOT)}))

    def test_other_tools_are_ignored(self):
        self.assertIsNone(self.run_guard({"tool_name": "Edit", "tool_input": {"file_path": "data/x.md"}}))

    def test_guard_bug_refuses_instead_of_silently_allowing(self):
        stdin = io.StringIO(json.dumps({"tool_name": "Bash", "tool_input": {"command": "ls"}}))
        stdout = io.StringIO()
        with mock.patch.object(guard, "check_command", side_effect=RuntimeError("boom")), \
                mock.patch.object(sys, "stdin", stdin), mock.patch.object(sys, "stdout", stdout):
            guard.main()
        self.assertIn("internal guard error", json.loads(stdout.getvalue())["hookSpecificOutput"]["permissionDecisionReason"])

    def test_unparseable_command_falls_back_to_pattern_checks(self):
        self.assertIsNotNone(guard.check_command("git push origin main 'unterminated", ROOT, ROOT))
        self.assertIsNone(guard.check_command("echo 'unterminated", ROOT, ROOT))


if __name__ == "__main__":
    unittest.main()
