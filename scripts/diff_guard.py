#!/usr/bin/env python3
"""Flag changes in a git diff that could weaken tests, verifiers, or hooks.

A removed line that reappears elsewhere in the diff (moved or re-indented)
is not flagged. Everything reported needs an explicit human-readable
justification before the change can be called verified.

Usage:
    python3 scripts/diff_guard.py            # compare the working tree with main
    python3 scripts/diff_guard.py <base>     # compare with another ref

Exit codes: 0 no findings, 1 findings, 2 git unavailable.
"""

from __future__ import annotations

import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
GUARDED_PATHS = ("tests", "scripts", "hooks", ".claude", "engine.py", "ledger", "CLAUDE.md")

REMOVAL_RULES = (
    ("tests/", re.compile(r"^\s*def test_\w+"), "test method removed"),
    ("tests/", re.compile(r"\bself\.assert\w*\(|\bassert\s"), "assertion removed"),
    ("tests/required_tests.json", re.compile(r'"[\w.]+"'), "required test dropped from manifest"),
    ("scripts/verify_", re.compile(r"\brequire\(|failures\.append\("), "verifier check removed"),
    ("scripts/verify_submission.py", re.compile(r'^\s*"[^"]+\.\w+",\s*$'), "required file dropped"),
    ("hooks/", re.compile(r'"deny"|"block"|return f?"'), "hook refusal path removed"),
    ("hooks/verify-before-stop.py", re.compile(r"scripts/verify_|unittest"), "Stop-hook gate removed"),
    (".claude/settings.json", re.compile(r"hooks/"), "hook registration removed"),
)
ADDITION_RULES = (
    ("tests/", re.compile(r"@unittest\.skip|\.skipTest\(|@unittest\.expectedFailure|@skip"), "test skipped or marked expected-failure"),
    ("hooks/verify-before-stop.py", re.compile(r"""["']--release["']"""), "Stop hook now uses --release (artifact is intentionally stale)"),
    ("tests/", re.compile(r"assertTrue\(True\)|assert True\b"), "vacuous assertion added"),
)


def parse_diff(text: str) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """Return (file, line) pairs for removed and added lines in a unified diff."""
    removed, added, current = [], [], ""
    for line in text.splitlines():
        if line.startswith("+++ "):
            current = line[6:] if line.startswith("+++ b/") else line[4:]
        elif line.startswith("--- "):
            continue
        elif line.startswith("-"):
            removed.append((current, line[1:]))
        elif line.startswith("+"):
            added.append((current, line[1:]))
    return removed, added


def analyze_diff(text: str) -> list[str]:
    """Return one finding per potentially weakening change."""
    removed, added = parse_diff(text)
    # Trailing commas are ignored so appending to a JSON/Python list is not a "removal".
    surviving = Counter(line.strip().rstrip(",") for _, line in added)
    findings = []
    for path, line in removed:
        normalized = line.strip().rstrip(",")
        if surviving[normalized] > 0:
            surviving[normalized] -= 1
            continue
        for prefix, pattern, label in REMOVAL_RULES:
            if path.startswith(prefix) and pattern.search(line):
                findings.append(f"{label}: {path}: -{normalized}")
                break
    for path, line in added:
        for prefix, pattern, label in ADDITION_RULES:
            if path.startswith(prefix) and pattern.search(line):
                findings.append(f"{label}: {path}: +{line.strip()}")
                break
    return findings


def git_diff(base: str) -> str | None:
    try:
        result = subprocess.run(["git", "diff", base, "--", *GUARDED_PATHS], cwd=PROJECT_ROOT,
                                capture_output=True, text=True, check=False)
    except OSError:
        return None
    return result.stdout if result.returncode == 0 else None


def main(argv: list[str]) -> int:
    base = argv[0] if argv else "main"
    diff = git_diff(base)
    if diff is None:
        print(f"UNAVAILABLE — could not run `git diff {base}`; review changed files manually.")
        return 2
    findings = analyze_diff(diff)
    if findings:
        print(f"REVIEW REQUIRED — {len(findings)} potentially weakening change(s) versus {base}:")
        for finding in findings:
            print(f"- {finding}")
        return 1
    print(f"PASS — no removed tests, assertions, verifier checks, hook gates, or added skips versus {base}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
