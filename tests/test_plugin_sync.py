"""The plugin in proof-before-promise-plugin/ must mirror the canonical project setup.

The project files (.claude/agents, .claude/skills, hooks/, .claude/settings.json,
.mcp.json, and the MCP runtime) are the source of truth; the plugin is generated
from them by scripts/sync_plugin.py. These tests fail if the copy drifts, keeps
stale content, or loses a read-only or hook safeguard.

Phase 3C: a plugin's MCP tools are named ``mcp__plugin_<plugin>_<server>__<tool>``
by Claude Code (observed with ``claude -p --plugin-dir``), so plugin agents differ
from the canonical agents on the ``tools:`` line only, and the MCP server runs from
the plugin's own ``runtime/`` via ``${CLAUDE_PLUGIN_ROOT}``.
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

from test_agents import FORBIDDEN_TOOLS, MCP_PREFIX, READ_ONLY_BUILTINS, parse_agent  # noqa: E402

PLUGIN = ROOT / "proof-before-promise-plugin"
CANONICAL_AGENTS = ROOT / ".claude" / "agents"
CANONICAL_SKILLS = ROOT / ".claude" / "skills"
CANONICAL_HOOKS = ROOT / "hooks"
PY = sys.executable
# Observed in Claude Code 2.1.325 for this plugin's server; written out literally so the
# test does not depend on the sync script's own transform.
PLUGIN_MCP_PREFIX = "mcp__plugin_proof-before-promise_proof-before-promise__"

EXPECTED_PLUGIN_FILES = {
    ".claude-plugin/plugin.json",
    ".mcp.json",
    "agents/advocate.md",
    "agents/claim-auditor.md",
    "agents/decision-officer.md",
    "agents/skeptic.md",
    "hooks/block-main-push.py",
    "hooks/hooks.json",
    "hooks/verify-before-stop.py",
    "skills/verify-analysis/SKILL.md",
    # Phase 3C: license, plugin README, and the bundled read-only MCP runtime.
    "LICENSE",
    "README.md",
    "runtime/mcp_server.py",
    "runtime/engine.py",
    "runtime/scripts/verify_citations.py",
    *(f"runtime/{p.relative_to(ROOT).as_posix()}" for p in sorted(ROOT.glob("data/*.md"))),
    *(f"runtime/{p.relative_to(ROOT).as_posix()}" for p in sorted(ROOT.glob("ledger/*.json"))),
    # Phase 3D: catalog icon (PNG, referenced by plugin.json) and its editable vector source.
    "assets/icon.png",
    "assets/icon.svg",
}
BUNDLED_EVIDENCE = ("runtime/data/", "runtime/ledger/")
IGNORED_PARTS = {"__pycache__", ".DS_Store"}


def plugin_files() -> set[str]:
    """Every file in the plugin, relative to its root, ignoring OS and cache noise."""
    return {
        path.relative_to(PLUGIN).as_posix()
        for path in PLUGIN.rglob("*")
        if path.is_file() and not IGNORED_PARTS & set(path.parts) and path.suffix != ".pyc"
    }


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def hook_wiring(config: dict, root_variable: str) -> list[tuple]:
    """Reduce a hooks config to (event, matcher, script, timeout) with the root variable removed."""
    wiring = []
    for event, groups in sorted(config["hooks"].items()):
        for group in groups:
            for hook in group["hooks"]:
                command = hook["command"]
                if root_variable not in command:
                    raise AssertionError(f"{event} hook does not use {root_variable}: {command}")
                script = command.replace(root_variable, "<ROOT>")
                wiring.append((event, group.get("matcher", ""), hook["type"], script, hook.get("timeout")))
    return wiring


def run_script(script: Path, payload: dict, extra_env: dict[str, str]) -> subprocess.CompletedProcess:
    env = {key: value for key, value in os.environ.items() if not key.startswith("PBP_STOP_HOOK")}
    env.update(extra_env)
    return subprocess.run([PY, str(script)], input=json.dumps(payload), capture_output=True,
                          text=True, env=env, cwd=ROOT, timeout=60, check=False)


class PluginMatchesCanonicalTests(unittest.TestCase):
    def test_plugin_agents_are_byte_identical_to_project_agents(self):
        """Byte-identical on every line except ``tools:``, where only the MCP tool prefix changes."""
        canonical = {path.name: path.read_text(encoding="utf-8") for path in CANONICAL_AGENTS.glob("*.md")}
        copied = {path.name: path.read_text(encoding="utf-8") for path in (PLUGIN / "agents").glob("*.md")}
        self.assertEqual(set(copied), set(canonical))
        for name, content in canonical.items():
            source, plugin = content.split("\n"), copied[name].split("\n")
            self.assertEqual(len(plugin), len(source), name)
            differing = [i for i, (a, b) in enumerate(zip(source, plugin)) if a != b]
            self.assertEqual([source[i].split(":")[0] for i in differing], ["tools"], f"{name}: only tools: may differ")
            line = differing[0]
            self.assertEqual(plugin[line], source[line].replace(MCP_PREFIX, PLUGIN_MCP_PREFIX), name)

    def test_plugin_skills_are_byte_identical_to_project_skills(self):
        canonical = {p.relative_to(CANONICAL_SKILLS).as_posix(): p.read_bytes() for p in CANONICAL_SKILLS.rglob("*") if p.is_file()}
        copied = {p.relative_to(PLUGIN / "skills").as_posix(): p.read_bytes() for p in (PLUGIN / "skills").rglob("*") if p.is_file()}
        self.assertEqual(set(copied), set(canonical))
        for name, content in canonical.items():
            self.assertEqual(copied[name], content, f"plugin skills/{name} differs")

    def test_plugin_hook_scripts_are_byte_identical_to_project_hooks(self):
        canonical = {p.name: p.read_bytes() for p in CANONICAL_HOOKS.glob("*.py")}
        copied = {p.name: p.read_bytes() for p in (PLUGIN / "hooks").glob("*.py")}
        self.assertEqual(set(copied), set(canonical))
        for name, content in canonical.items():
            self.assertEqual(copied[name], content, f"plugin hooks/{name} differs from hooks/{name}")

    def test_plugin_hook_wiring_matches_project_settings(self):
        project = hook_wiring(load_json(ROOT / ".claude" / "settings.json"), '"$CLAUDE_PROJECT_DIR')
        plugin = hook_wiring(load_json(PLUGIN / "hooks" / "hooks.json"), '"${CLAUDE_PLUGIN_ROOT}')
        self.assertEqual(plugin, project)
        self.assertEqual({entry[0] for entry in plugin}, {"PreToolUse", "Stop"})

    def test_plugin_mcp_config_matches_project_server(self):
        project = load_json(ROOT / ".mcp.json")["mcpServers"]
        plugin = load_json(PLUGIN / ".mcp.json")["mcpServers"]
        self.assertEqual(set(plugin), set(project))
        for name, server in project.items():
            self.assertEqual(plugin[name]["command"], server["command"], name)
            self.assertEqual(len(plugin[name]["args"]), len(server["args"]), name)
            for plugin_arg, project_arg in zip(plugin[name]["args"], server["args"]):
                self.assertEqual(plugin_arg, "${CLAUDE_PLUGIN_ROOT}/runtime/" + project_arg,
                                 f"{name}: server must run from the plugin's bundled runtime")
                bundled = PLUGIN / "runtime" / project_arg
                self.assertEqual(bundled.read_bytes(), (ROOT / project_arg).read_bytes(), project_arg)
            self.assertNotIn("CLAUDE_PROJECT_DIR", (PLUGIN / ".mcp.json").read_text(encoding="utf-8"))


class NoStaleContentTests(unittest.TestCase):
    def test_plugin_contains_exactly_the_synchronized_files(self):
        self.assertEqual(plugin_files(), EXPECTED_PLUGIN_FILES)

    def test_no_devils_advocate_content_remains(self):
        pattern = re.compile(r"devil", re.IGNORECASE)
        for relative in plugin_files():
            self.assertNotRegex(relative, pattern)
            # Scan raw bytes so binary files (the PNG icon) are checked too.
            self.assertNotRegex((PLUGIN / relative).read_bytes(), re.compile(rb"devil", re.IGNORECASE), relative)

    def test_submission_verifier_no_longer_requires_the_stale_agent(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        from verify_submission import REQUIRED_FILES
        self.assertFalse([name for name in REQUIRED_FILES if "devils-advocate" in name])
        # The bundled evidence pack and ledger are guaranteed by the verifier's plugin-drift check instead.
        for relative in EXPECTED_PLUGIN_FILES:
            if not relative.startswith(BUNDLED_EVIDENCE):
                self.assertIn(f"proof-before-promise-plugin/{relative}", REQUIRED_FILES)


class ManifestAndStructureTests(unittest.TestCase):
    def setUp(self):
        self.manifest = load_json(PLUGIN / ".claude-plugin" / "plugin.json")

    def test_manifest_fields(self):
        self.assertRegex(self.manifest["name"], r"^[a-z0-9]+(-[a-z0-9]+)+$")
        self.assertRegex(self.manifest["version"], r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")
        self.assertEqual(self.manifest["author"], {"name": "Abril Mesa"})
        description = self.manifest["description"]
        self.assertGreater(len(description), 80)
        for word in ("advocate", "skeptic", "decision-officer", "claim-auditor", "verify-analysis", "MCP", "Not legal advice"):
            self.assertIn(word, description)

    def test_manifest_name_matches_mcp_server_and_has_no_unknown_keys(self):
        self.assertEqual(self.manifest["name"], next(iter(load_json(ROOT / ".mcp.json")["mcpServers"])))
        self.assertLessEqual(set(self.manifest), {"name", "version", "description", "author", "license", "homepage", "repository", "keywords",
                                                  "icon"})  # Phase 3D: documented by the plugin validator

    def test_component_directories_sit_at_plugin_root_not_inside_manifest_dir(self):
        self.assertEqual([p.name for p in (PLUGIN / ".claude-plugin").iterdir() if p.name != ".DS_Store"], ["plugin.json"])
        for directory in ("agents", "skills", "hooks"):
            self.assertTrue((PLUGIN / directory).is_dir(), directory)
        for path in (PLUGIN / "skills").iterdir():
            if path.is_dir():
                self.assertTrue((path / "SKILL.md").is_file(), path.name)

    def test_every_json_file_parses(self):
        for relative in EXPECTED_PLUGIN_FILES:
            if relative.endswith(".json"):
                self.assertIsInstance(load_json(PLUGIN / relative), dict, relative)


class PluginSafeguardTests(unittest.TestCase):
    def test_plugin_agents_are_read_only(self):
        for path in sorted((PLUGIN / "agents").glob("*.md")):
            fields, body = parse_agent(path)
            tools = {t.strip() for t in fields["tools"].split(",")}
            self.assertFalse(tools & FORBIDDEN_TOOLS, path.name)
            self.assertTrue(all(t in READ_ONLY_BUILTINS or t.startswith(PLUGIN_MCP_PREFIX) for t in tools), path.name)
            self.assertIn(PLUGIN_MCP_PREFIX + "verify_citation", tools, path.name)
            self.assertIn("Read-only", fields["description"], path.name)
            self.assertIn("Do not edit files", body, path.name)

    def test_plugin_guard_denies_push_to_main_and_project_erasure(self):
        guard = PLUGIN / "hooks" / "block-main-push.py"
        for command in ("git push origin main", "rm -rf data", "git reset --hard"):
            result = run_script(guard, {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(ROOT)},
                                {"CLAUDE_PROJECT_DIR": str(ROOT)})
            decision = json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"]
            self.assertEqual(decision, "deny", command)

    def test_plugin_guard_allows_normal_commands(self):
        result = run_script(PLUGIN / "hooks" / "block-main-push.py",
                            {"tool_name": "Bash", "tool_input": {"command": "python3 -m unittest"}, "cwd": str(ROOT)},
                            {"CLAUDE_PROJECT_DIR": str(ROOT)})
        self.assertEqual(result.stdout.strip(), "")

    def test_plugin_stop_hook_blocks_on_a_failing_gate(self):
        with tempfile.TemporaryDirectory() as temp:
            failing = json.dumps([["deliberate failure", [PY, "-c", "raise SystemExit(1)"]]])
            result = run_script(PLUGIN / "hooks" / "verify-before-stop.py", {"session_id": "plugin-test"},
                                {"CLAUDE_PROJECT_DIR": str(ROOT), "PBP_STOP_HOOK_CHECKS": failing,
                                 "PBP_STOP_HOOK_STATE": str(Path(temp) / "state.json")})
        response = json.loads(result.stdout)
        self.assertEqual(response["decision"], "block")
        self.assertIn("deliberate failure", response["reason"])

    def test_plugin_stop_hook_runs_the_three_gates_without_release(self):
        source = (PLUGIN / "hooks" / "verify-before-stop.py").read_text(encoding="utf-8")
        for gate in ('"unittest", "discover"', "scripts/verify_citations.py", "scripts/verify_submission.py"):
            self.assertIn(gate, source)
        self.assertNotIn('"--release"', source)
        self.assertIn("MAX_CONSECUTIVE_BLOCKS = 3", source)


if __name__ == "__main__":
    unittest.main()
