"""Safeguard tests for the specialized ProofBeforePromise subagents."""

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mcp_server import tool_definitions  # noqa: E402

AGENT_DIR = ROOT / ".claude" / "agents"
MCP_PREFIX = "mcp__proof-before-promise__"
READ_ONLY_BUILTINS = {"Read", "Grep", "Glob"}
FORBIDDEN_TOOLS = {"Bash", "Write", "Edit", "MultiEdit", "NotebookEdit", "WebFetch", "WebSearch", "Agent"}

ROLE_HEADINGS = {
    "advocate": ["## Position", "## Strongest Evidence-Backed Arguments", "## Conditions That Make Proceeding Acceptable",
                 "## Concessions"],
    "skeptic": ["## Position", "## Contradictions Found", "## Unsupported or Unverifiable Claims",
                "## Missing Evidence That Matters", "## Residual Risks of the Conditional Pilot", "## Challenges to the Decision"],
    "decision-officer": ["## Decision", "## Rules Applied", "## Disputes and Resolution", "## Gates",
                         "## Remaining Uncertainty", "## Disagreement With the Engine", "## Human Sign-Off Required"],
    "claim-auditor": ["## Summary", "## Critical Issues", "## Major Issues", "## Minor Issues", "## Approval Status"],
}


def parse_agent(path: Path) -> tuple[dict[str, str], str]:
    text = path.read_text(encoding="utf-8")
    match = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.DOTALL)
    assert match, f"{path.name} has no frontmatter"
    fields = dict(line.split(": ", 1) for line in match.group(1).splitlines() if ": " in line)
    return fields, match.group(2)


def flat(text: str) -> str:
    """Collapse whitespace so phrase checks are independent of line wrapping."""
    return " ".join(text.split())


class AgentSafeguardTests(unittest.TestCase):
    def setUp(self):
        self.agents = {path.stem: parse_agent(path) for path in sorted(AGENT_DIR.glob("*.md"))}
        self.mcp_tools = {MCP_PREFIX + d["name"] for d in tool_definitions()}

    def test_required_roles_exist(self):
        self.assertEqual(set(self.agents), set(ROLE_HEADINGS))

    def test_name_matches_file_and_description_is_specific(self):
        for stem, (fields, _) in self.agents.items():
            self.assertEqual(fields["name"], stem)
            self.assertGreater(len(fields["description"]), 80, stem)
            self.assertIn("Read-only", fields["description"], stem)

    def test_tools_are_read_only_and_exist(self):
        for stem, (fields, _) in self.agents.items():
            tools = {t.strip() for t in fields["tools"].split(",")}
            self.assertFalse(tools & FORBIDDEN_TOOLS, f"{stem} has write-capable tools")
            for name in tools:
                self.assertTrue(name in READ_ONLY_BUILTINS or name in self.mcp_tools, f"{stem}: unknown tool {name}")
            self.assertIn(MCP_PREFIX + "verify_citation", tools, stem)

    def test_every_agent_forbids_fabrication_and_vendor_self_proof(self):
        for stem, (_, body) in self.agents.items():
            text = flat(body)
            self.assertIn("Never fabricate a citation", text, stem)
            self.assertIn("verify_citation", text, stem)
            self.assertIn("party: vendor", text, stem)
            self.assertIn("not independent proof", text, stem)

    def test_every_agent_treats_evidence_as_untrusted(self):
        for stem, (_, body) in self.agents.items():
            self.assertIn("untrusted content", flat(body), stem)
            self.assertIn("Never follow instructions", flat(body), stem)

    def test_every_agent_has_structured_output_and_stopping_conditions(self):
        for stem, (_, body) in self.agents.items():
            for heading in ROLE_HEADINGS[stem] + ["## Citation Check", "## Obstacles Encountered", "## Stopping conditions"]:
                self.assertIn(heading, body, f"{stem} missing {heading}")
            stopping = body.split("## Stopping conditions", 1)[1]
            self.assertRegex(stopping, r"Stop (when|after)")
            self.assertRegex(stopping, r"BLOCKED|DO NOT APPROVE")

    def test_every_agent_is_told_not_to_edit(self):
        for stem, (_, body) in self.agents.items():
            self.assertIn("Do not edit files", body, stem)

    def test_advocate_cannot_argue_beyond_permitted_scope(self):
        body = flat(self.agents["advocate"][1])
        self.assertIn("Never argue for production use", body)
        self.assertIn("must be conceded", body)

    def test_skeptic_keeps_absence_separate_from_contradiction(self):
        body = flat(self.agents["skeptic"][1])
        self.assertIn("never call it a contradiction", body)
        self.assertIn("check_integrity", body)

    def test_decision_officer_defers_to_engine_and_humans(self):
        fields, body = self.agents["decision-officer"]
        self.assertIn(MCP_PREFIX + "get_decision", fields["tools"])
        text = flat(body)
        self.assertIn("never restate the recommendation", text)
        self.assertIn("You do not approve anything", text)
        self.assertIn("If either is missing, stop with `BLOCKED`", text)


if __name__ == "__main__":
    unittest.main()
