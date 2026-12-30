"""The plugin must run from its own directory, in any project, without this repository.

Each isolated test copies the plugin to a temporary directory outside the
repository, launches it exactly as its own configuration says (with
${CLAUDE_PLUGIN_ROOT} substituted), and works from an empty project folder.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import sync_plugin  # noqa: E402
from engine import evidence_digest, ledger_digest  # noqa: E402

PLUGIN = ROOT / "proof-before-promise-plugin"
PLUGIN_ROOT_VAR = "${CLAUDE_PLUGIN_ROOT}"
EXPECTED_TOOLS = {"evaluate_case", "get_claim", "list_evidence", "list_claims", "get_evidence", "verify_citation",
                  "list_missing_evidence", "list_policy_controls", "get_decision", "check_integrity"}
SEMVER = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")


def tree_digest(folder: Path) -> str:
    """Digest of every file name and byte under a folder."""
    digest = hashlib.sha256()
    for path in sorted(p for p in folder.rglob("*") if p.is_file()):
        digest.update(path.relative_to(folder).as_posix().encode() + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


def isolated_env(**extra: str) -> dict[str, str]:
    """A minimal environment: no repository on any path, no bytecode written into the plugin."""
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "PYTHONDONTWRITEBYTECODE": "1", "HOME": tempfile.gettempdir()}
    env.update(extra)
    return env


def plugin_command(plugin_root: Path, entry: str) -> list[str]:
    """Resolve a plugin config command the way Claude Code does: substitute the plugin root."""
    return [part.replace(PLUGIN_ROOT_VAR, str(plugin_root)) for part in entry]


class IsolatedPlugin(unittest.TestCase):
    """Copy the plugin and create an empty project, both outside the repository."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        base = Path(self.temp.name)
        self.plugin = base / "installed-plugin"
        self.project = base / "unrelated-project"
        shutil.copytree(PLUGIN, self.plugin, ignore=shutil.ignore_patterns("__pycache__", ".DS_Store"))
        self.project.mkdir()
        self.assertFalse(str(self.plugin).startswith(str(ROOT)))

    def tearDown(self):
        self.temp.cleanup()

    def mcp_session(self, messages: list[dict]) -> list[dict]:
        config = json.loads((self.plugin / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]["proof-before-promise"]
        argv = plugin_command(self.plugin, [config["command"], *config["args"]])
        # Use only the environment the plugin config declares (plus PATH), as Claude Code would add it.
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": tempfile.gettempdir(), **config.get("env", {})}
        result = subprocess.run(argv, input="".join(json.dumps(m) + "\n" for m in messages), capture_output=True,
                                text=True, timeout=60, cwd=self.project, env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        return [json.loads(line) for line in result.stdout.splitlines()]


class IsolatedStartupTests(IsolatedPlugin):
    def test_server_starts_from_the_plugin_and_exposes_exactly_ten_read_only_tools(self):
        before = tree_digest(self.plugin)
        responses = self.mcp_session([
            {"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        ])
        self.assertEqual([r["id"] for r in responses], [1, 2])
        self.assertEqual(responses[0]["result"]["serverInfo"]["name"], "proof-before-promise")
        tools = responses[1]["result"]["tools"]
        self.assertEqual({tool["name"] for tool in tools}, EXPECTED_TOOLS)
        self.assertEqual(len(tools), 10)
        for tool in tools:
            self.assertTrue(tool["annotations"]["readOnlyHint"], tool["name"])
            self.assertFalse(tool["annotations"].get("destructiveHint", False), tool["name"])
        self.assertEqual(tree_digest(self.plugin), before, "starting the server modified the plugin")
        self.assertEqual(list(self.project.iterdir()), [], "starting the server wrote into the project")

    def test_valid_call_succeeds_and_invalid_calls_return_structured_errors(self):
        before = tree_digest(self.plugin)
        responses = {r["id"]: r for r in self.mcp_session([
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "get_claim", "arguments": {"claim_id": "C-04"}}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "get_claim", "arguments": {"claim_id": "C-99"}}},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "get_claim", "arguments": {"claim_id": "bad"}}},
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "delete_claim", "arguments": {}}},
            {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "check_integrity", "arguments": {}}},
        ])}
        valid = responses[1]["result"]
        self.assertFalse(valid.get("isError", False))
        self.assertEqual(valid["structuredContent"]["status"], "Contradicted")
        self.assertTrue(responses[2]["result"]["isError"])                 # unknown entity: tool-level error
        self.assertIn("C-01", json.dumps(responses[2]["result"]))          # ...listing the valid IDs
        self.assertEqual(responses[3]["error"]["code"], -32602)            # schema violation: invalid params
        self.assertIn("error", responses[4])                               # unknown tool: protocol error
        integrity = responses[5]["result"]["structuredContent"]
        self.assertEqual(integrity["status"], "PASS")
        self.assertEqual(tree_digest(self.plugin), before)
        self.assertEqual(list(self.project.iterdir()), [])

    def test_bundled_case_is_the_canonical_case(self):
        result = self.mcp_session([{"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                    "params": {"name": "evaluate_case", "arguments": {}}}])[0]["result"]["structuredContent"]
        self.assertEqual(result["meta"]["evidence_sha256"], evidence_digest())
        self.assertEqual(result["meta"]["ledger_sha256"], ledger_digest())
        self.assertEqual(result["decision"]["recommendation"], "APPROVE WITH CONDITIONS")

    def test_server_does_not_need_this_repository(self):
        hidden = Path(self.temp.name) / "no-repo-here"
        shutil.copytree(self.plugin, hidden)
        result = subprocess.run([sys.executable, "-c",
                                 "import sys, runpy; sys.argv=[sys.argv[1]]; "
                                 "import builtins; real=builtins.__import__\n"
                                 "def guard(name, *a, **k):\n"
                                 "    m = real(name, *a, **k)\n"
                                 f"    f = getattr(m, '__file__', None) or ''\n"
                                 f"    assert not f.startswith({str(ROOT)!r}), f'imported from repo: {{f}}'\n"
                                 "    return m\n"
                                 "builtins.__import__=guard; runpy.run_path(sys.argv[0], run_name='__main__')",
                                 str(hidden / "runtime" / "mcp_server.py")],
                                input='{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"check_integrity","arguments":{}}}\n',
                                capture_output=True, text=True, timeout=60, cwd=self.project, env=isolated_env())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["result"]["structuredContent"]["status"], "PASS")


class PluginRootPathTests(unittest.TestCase):
    def config_paths(self) -> list[str]:
        texts = [(PLUGIN / ".mcp.json").read_text(encoding="utf-8"), (PLUGIN / "hooks" / "hooks.json").read_text(encoding="utf-8")]
        return [match for text in texts for match in re.findall(r"\$\{CLAUDE_PLUGIN_ROOT\}/([\w./-]+)", text)]

    def test_configs_use_only_the_plugin_root(self):
        for name in (".mcp.json", "hooks/hooks.json"):
            text = (PLUGIN / name).read_text(encoding="utf-8")
            self.assertNotIn("CLAUDE_PROJECT_DIR", text, name)
            self.assertIn(PLUGIN_ROOT_VAR, text, name)
        self.assertEqual(len(self.config_paths()), 3)

    def test_mcp_server_is_told_not_to_write_into_the_plugin(self):
        server = json.loads((PLUGIN / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]["proof-before-promise"]
        self.assertEqual(server["env"], {"PYTHONDONTWRITEBYTECODE": "1"})

    def test_every_plugin_root_path_resolves_inside_the_plugin(self):
        for relative in self.config_paths():
            target = (PLUGIN / relative).resolve()
            self.assertTrue(target.is_file(), relative)
            self.assertTrue(str(target).startswith(str(PLUGIN.resolve())), relative)

    def test_no_plugin_file_names_this_repository_or_a_home_directory(self):
        for path in sorted(p for p in PLUGIN.rglob("*") if p.is_file() and "__pycache__" not in p.parts):
            text = path.read_bytes().decode("utf-8", errors="replace")
            self.assertNotIn(str(ROOT), text, path.name)
            self.assertNotRegex(text, r"/Users/[A-Za-z]|/home/[A-Za-z]", path.name)


class ManifestTests(unittest.TestCase):
    def setUp(self):
        self.manifest = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))

    def test_manifest_metadata(self):
        self.assertEqual(self.manifest["name"], "proof-before-promise")
        self.assertRegex(self.manifest["version"], SEMVER)
        self.assertGreater(tuple(map(int, self.manifest["version"].split("."))), (1, 1, 0))
        self.assertEqual(self.manifest["author"], {"name": "Abril Mesa"})
        self.assertEqual(self.manifest["license"], "MIT")
        self.assertIn("Self-contained", self.manifest["description"])

    def test_mit_license_file(self):
        text = (PLUGIN / "LICENSE").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("MIT License\n"))
        self.assertIn("Copyright (c) 2026 Abril Mesa", text)
        self.assertIn('THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND', text)


class SynchronizationTests(unittest.TestCase):
    def test_plugin_has_no_drift(self):
        self.assertEqual(sync_plugin.drift(), [])

    def test_every_packaged_copy_is_byte_identical_to_its_canonical_source(self):
        copies = sync_plugin.copied_files()
        self.assertEqual(sum(1 for name in copies if name.startswith("runtime/data/")), len(list(ROOT.glob("data/*.md"))))
        self.assertEqual(sum(1 for name in copies if name.startswith("runtime/ledger/")), len(list(ROOT.glob("ledger/*.json"))))
        for name in ("runtime/mcp_server.py", "runtime/engine.py", "runtime/scripts/verify_citations.py",
                     "hooks/block-main-push.py", "hooks/verify-before-stop.py", "skills/verify-analysis/SKILL.md"):
            self.assertIn(name, copies)
        for relative, source in copies.items():
            self.assertEqual((PLUGIN / relative).read_bytes(), source.read_bytes(), relative)

    def test_drift_and_stale_files_are_detected_then_repaired_in_a_copy(self):
        with tempfile.TemporaryDirectory() as temp:
            copy = Path(temp) / "plugin"
            shutil.copytree(PLUGIN, copy, ignore=shutil.ignore_patterns("__pycache__"))
            (copy / "runtime" / "data" / "model_card.md").write_text("tampered\n", encoding="utf-8")
            (copy / "runtime" / "engine.py").unlink()
            (copy / "agents" / "devils-advocate.md").write_text("stale\n", encoding="utf-8")
            problems = sync_plugin.drift(copy)
            self.assertIn("differs from canonical: runtime/data/model_card.md", problems)
            self.assertIn("missing: runtime/engine.py", problems)
            self.assertIn("stale (not generated from a canonical file): agents/devils-advocate.md", problems)
            sync_plugin.sync(copy)
            self.assertEqual(sync_plugin.drift(copy), [])
        self.assertEqual(sync_plugin.drift(), [], "repairing a copy must not touch the real plugin")

    def test_agent_rewrite_changes_only_the_frontmatter_tools_line(self):
        text = ("---\nname: x\ntools: Read, mcp__proof-before-promise__get_claim\n---\n\n"
                "Call `mcp__proof-before-promise__get_claim` when needed.\n")
        rewritten = sync_plugin.rewrite_agent(text, "proof-before-promise")
        self.assertIn("tools: Read, mcp__plugin_proof-before-promise_proof-before-promise__get_claim\n", rewritten)
        self.assertTrue(rewritten.endswith("Call `mcp__proof-before-promise__get_claim` when needed.\n"))

    def test_check_command_passes_on_the_synced_plugin_and_changes_nothing(self):
        before = tree_digest(PLUGIN)
        result = subprocess.run([sys.executable, str(ROOT / "scripts" / "sync_plugin.py"), "--check"],
                                capture_output=True, text=True, timeout=60, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("PASS", result.stdout)
        self.assertEqual(tree_digest(PLUGIN), before)


class LiveEvidenceTests(unittest.TestCase):
    """The saved live-install evidence must stay sanitized, non-final, and out of the submission."""

    def test_live_evidence_is_sanitized_non_final_and_passing(self):
        evidence = sorted((ROOT / "runs").glob("*/live-check.json"))
        self.assertTrue(evidence, "no live-check.json under runs/")
        for path in evidence:
            text = path.read_text(encoding="utf-8")
            self.assertNotRegex(text, r"/Users/[A-Za-z]|/home/[A-Za-z]|/private/var/|/tmp/", path.parent.name)
            record = json.loads(text)
            self.assertIn("NON-FINAL", record["status"])
            self.assertEqual(record["result"], "PASS")
            self.assertTrue(all(record["checks"].values()), [k for k, v in record["checks"].items() if not v])
            self.assertEqual(len(record["checks"]), 12)


class ForeignProjectHookTests(IsolatedPlugin):
    """Inside a project that is not ProofBeforePromise, the plugin's hooks must stay safe and quiet."""

    def run_hook(self, script: str, payload: dict, **env: str) -> subprocess.CompletedProcess:
        command = json.loads((self.plugin / "hooks" / "hooks.json").read_text(encoding="utf-8"))
        registered = [h["command"] for groups in command["hooks"].values() for g in groups for h in g["hooks"]]
        line = next(c for c in registered if script in c)
        argv = plugin_command(self.plugin, line.replace('"', "").split())
        return subprocess.run(argv, input=json.dumps(payload), capture_output=True, text=True, timeout=60,
                              cwd=self.project, env=isolated_env(CLAUDE_PROJECT_DIR=str(self.project), **env))

    def test_stop_hook_allows_silently_in_a_foreign_project_without_running_gates(self):
        failing = json.dumps([["would block", [sys.executable, "-c", "raise SystemExit(1)"]]])
        state = str(Path(self.temp.name) / "state.json")
        result = self.run_hook("verify-before-stop.py", {"session_id": "s"},
                               PBP_STOP_HOOK_CHECKS=failing, PBP_STOP_HOOK_STATE=state)
        self.assertEqual((result.returncode, result.stdout), (0, ""))
        self.assertFalse(Path(state).exists(), "no gate should have run")

    def test_stop_hook_still_blocks_a_partly_deleted_proof_before_promise_project(self):
        (self.project / "ledger").mkdir()
        failing = json.dumps([["would block", [sys.executable, "-c", "raise SystemExit(1)"]]])
        result = self.run_hook("verify-before-stop.py", {"session_id": "s"}, PBP_STOP_HOOK_CHECKS=failing,
                               PBP_STOP_HOOK_STATE=str(Path(self.temp.name) / "state.json"))
        self.assertEqual(json.loads(result.stdout)["decision"], "block")

    def test_bash_guard_protects_the_foreign_project(self):
        for command in ("git push origin main", "git reset --hard", f"rm -rf {self.project}"):
            result = self.run_hook("block-main-push.py", {"tool_name": "Bash", "tool_input": {"command": command},
                                                          "cwd": str(self.project)})
            self.assertEqual(json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"], "deny", command)
        allowed = self.run_hook("block-main-push.py", {"tool_name": "Bash", "tool_input": {"command": "ls -la"},
                                                       "cwd": str(self.project)})
        self.assertEqual(allowed.stdout.strip(), "")


if __name__ == "__main__":
    unittest.main()
