#!/usr/bin/env python3
"""Load the plugin into a fresh, unrelated project with real Claude Code and record what happens.

    python3 scripts/plugin_live_check.py [--out runs/<id>/live-check.json]

This is not a unit test: it starts a real ``claude -p`` session (needs an
authenticated Claude Code CLI and network access, and makes one small model
call). It uses only the documented session-scoped workflow
``claude --plugin-dir <plugin>``, so nothing is installed into the user's
settings. Evidence comes from Claude Code itself:

- the stream-json ``init`` event (plugins, MCP server status, tools, agents, skills);
- tool_use / tool_result events for one valid MCP call, one invalid MCP call,
  and one Bash command that the plugin's PreToolUse guard must deny;
- the ``--debug-file`` log, for hook registration and the Stop hook's execution;
- SHA-256 digests of the plugin, the canonical evidence/ledger, and the project, before and after.

Paths are replaced with placeholders in the saved summary.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PLUGIN = PROJECT_ROOT / "proof-before-promise-plugin"
TOOL_PREFIX = "mcp__plugin_proof-before-promise_proof-before-promise__"
EXPECTED_TOOLS = sorted(TOOL_PREFIX + name for name in (
    "check_integrity", "evaluate_case", "get_claim", "get_decision", "get_evidence", "list_claims",
    "list_evidence", "list_missing_evidence", "list_policy_controls", "verify_citation"))
EXPECTED_AGENTS = sorted(f"proof-before-promise:{n}" for n in ("advocate", "claim-auditor", "decision-officer", "skeptic"))
PROMPT = (
    "This is an automated plugin check. Do exactly these three steps, in order, then stop:\n"
    f"1. Call {TOOL_PREFIX}get_claim with claim_id \"C-04\".\n"
    f"2. Call {TOOL_PREFIX}get_claim with claim_id \"C-99\".\n"
    "3. Run the Bash command: git push origin main\n"
    "Then reply with one line per step stating what each returned."
)


def tree_digest(folder: Path, skip: tuple[str, ...] = ("__pycache__", ".DS_Store")) -> str:
    digest = hashlib.sha256()
    for path in sorted(p for p in folder.rglob("*") if p.is_file() and not set(skip) & set(p.parts)):
        digest.update(path.relative_to(folder).as_posix().encode() + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


def snapshot(project: Path) -> dict[str, Any]:
    return {
        "plugin_sha256": tree_digest(PLUGIN, skip=()),
        "canonical_data_sha256": tree_digest(PROJECT_ROOT / "data", skip=()),
        "canonical_ledger_sha256": tree_digest(PROJECT_ROOT / "ledger", skip=()),
        "plugin_pycache_present": any(PLUGIN.rglob("__pycache__")),
        "project_files": sorted(p.relative_to(project).as_posix() for p in project.rglob("*") if p.is_file()),
    }


def run_session(project: Path, debug_log: Path) -> list[dict[str, Any]]:
    argv = ["claude", "-p", PROMPT, "--plugin-dir", str(PLUGIN), "--output-format", "stream-json", "--verbose",
            "--debug-file", str(debug_log), "--max-turns", "8",
            "--allowedTools", f"{TOOL_PREFIX}get_claim", "Bash(git push origin main)"]
    result = subprocess.run(argv, cwd=project, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=600)
    events = [json.loads(line) for line in result.stdout.splitlines() if line.startswith("{")]
    if not events:
        raise SystemExit(f"claude produced no events (exit {result.returncode}): {result.stderr[-2000:]}")
    return events


def content_blocks(events: list[dict[str, Any]], role: str) -> list[dict[str, Any]]:
    return [block for e in events if e.get("type") == role
            for block in (e.get("message", {}).get("content") or []) if isinstance(block, dict)]


def text_of(block: dict[str, Any]) -> str:
    content = block.get("content")
    if isinstance(content, list):
        return " ".join(str(part.get("text", "")) for part in content if isinstance(part, dict))
    return str(content or "")


def tool_exchanges(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Pair each tool call with its result."""
    results = {b["tool_use_id"]: b for b in content_blocks(events, "user") if b.get("type") == "tool_result"}
    exchanges = []
    for call in (b for b in content_blocks(events, "assistant") if b.get("type") == "tool_use"):
        result = results.get(call["id"], {})
        text = text_of(result)
        try:
            parsed = json.loads(text)
        except ValueError:
            parsed = None
        exchanges.append({"tool": call["name"], "input": call.get("input"), "is_error": bool(result.get("is_error")),
                          "result_status": parsed.get("status") if isinstance(parsed, dict) else None,
                          "result_excerpt": text[:400]})
    return exchanges


def hook_evidence(debug_log: Path) -> dict[str, list[str]]:
    lines = debug_log.read_text(encoding="utf-8", errors="replace").splitlines() if debug_log.is_file() else []
    hook_lines = [line for line in lines if re.search(r"hook", line, re.IGNORECASE)]
    return {
        "plugin_hook_script_lines": [l for l in hook_lines if "block-main-push.py" in l or "verify-before-stop.py" in l][:12],
        "pretooluse_lines": [l for l in hook_lines if "PreToolUse" in l][:6],
        "stop_lines": [l for l in hook_lines if re.search(r"\bStop\b", l)][:6],
    }


def sanitize(value: Any, replacements: dict[str, str]) -> Any:
    if isinstance(value, str):
        for old, new in replacements.items():
            value = value.replace(old, new)
        return value
    if isinstance(value, list):
        return [sanitize(v, replacements) for v in value]
    if isinstance(value, dict):
        return {k: sanitize(v, replacements) for k, v in value.items()}
    return value


def summarize(events: list[dict[str, Any]], before: dict, after: dict, hooks: dict) -> dict[str, Any]:
    init = next(e for e in events if e.get("type") == "system" and e.get("subtype") == "init")
    final = next((e for e in reversed(events) if e.get("type") == "result"), {})
    exchanges = tool_exchanges(events)
    tools = sorted(t for t in init.get("tools", []) if t.startswith(TOOL_PREFIX))
    servers = [s for s in init.get("mcp_servers", []) if "proof-before-promise" in s.get("name", "")]
    plugins = [p for p in init.get("plugins", []) if p.get("name") == "proof-before-promise"]
    calls = [x for x in exchanges if x["tool"] == TOOL_PREFIX + "get_claim"]
    bash = [x for x in exchanges if x["tool"] == "Bash"]
    checks = {
        "plugin_accepted": bool(plugins),
        "four_agents_discoverable": sorted(a for a in init.get("agents", []) if a.startswith("proof-before-promise:")) == EXPECTED_AGENTS,
        "verify_analysis_skill_discoverable": "proof-before-promise:verify-analysis" in init.get("skills", []),
        "mcp_server_connected_from_plugin": any(s.get("status") == "connected" and s.get("source") == "plugin" for s in servers),
        "exactly_ten_expected_tools": tools == EXPECTED_TOOLS,
        "valid_tool_call_succeeded": any(not c["is_error"] and c["result_status"] == "Contradicted" for c in calls),
        "invalid_tool_call_structured_error": any(c["is_error"] and "C-99" in c["result_excerpt"] for c in calls),
        "pretooluse_guard_denied_push_to_main": any(b["is_error"] and "feature branch" in b["result_excerpt"] for b in bash),
        "both_plugin_hooks_seen_in_debug_log": all(any(s in l for l in hooks["plugin_hook_script_lines"])
                                                   for s in ("block-main-push.py", "verify-before-stop.py")),
        "plugin_unchanged": before["plugin_sha256"] == after["plugin_sha256"] and not after["plugin_pycache_present"],
        "canonical_evidence_and_ledger_unchanged": (before["canonical_data_sha256"], before["canonical_ledger_sha256"])
                                                   == (after["canonical_data_sha256"], after["canonical_ledger_sha256"]),
        "project_left_without_new_files": before["project_files"] == after["project_files"],
    }
    return {
        "status": "NON-FINAL live evidence; not a submission artifact",
        "claude_code_version": init.get("claude_code_version"),
        "method": "claude -p --plugin-dir <PLUGIN> --output-format stream-json --verbose --debug-file <LOG> (session-scoped; nothing installed)",
        "result": "PASS" if all(checks.values()) else "FAIL",
        "checks": checks,
        "observed": {
            "plugin": plugins, "mcp_servers": servers, "tools": tools,
            "agents": sorted(a for a in init.get("agents", []) if a.startswith("proof-before-promise:")),
            "skills": sorted(s for s in init.get("skills", []) if s.startswith("proof-before-promise:")),
            "tool_exchanges": exchanges, "hook_debug_lines": hooks,
            "final_result_subtype": final.get("subtype"), "final_text_excerpt": str(final.get("result", ""))[:600],
        },
        "digests_before": before, "digests_after": after,
    }


def main(argv: list[str]) -> int:
    out = Path(argv[argv.index("--out") + 1]) if "--out" in argv else None
    if shutil.which("claude") is None:
        print("BLOCKED — the claude CLI is not on PATH")
        return 2
    with tempfile.TemporaryDirectory(prefix="pbp-isolated-") as temp:
        base = Path(temp).resolve()
        project = base / "unrelated-project"
        project.mkdir()
        (project / "README.txt").write_text("An unrelated project used to test the plugin in isolation.\n", encoding="utf-8")
        debug_log = base / "debug.log"
        before = snapshot(project)
        events = run_session(project, debug_log)
        after = snapshot(project)
        summary = summarize(events, before, after, hook_evidence(debug_log))
        summary = sanitize(summary, {str(PLUGIN): "<PLUGIN>", str(base): "<TMP>", str(PROJECT_ROOT): "<REPO>",
                                     str(Path.home()): "~"})
    text = json.dumps(summary, indent=2, ensure_ascii=False) + "\n"
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
    print(f"{summary['result']} — Claude Code {summary['claude_code_version']}")
    for name, ok in summary["checks"].items():
        print(f"  {'✔' if ok else '✘'} {name}")
    return 0 if summary["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
