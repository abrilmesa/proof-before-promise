#!/usr/bin/env python3
"""Stop hook: refuse to end a Claude turn while ProofBeforePromise checks fail.

Runs three gates — the unit tests, the independent citation checker, and the
submission verifier (without ``--release``; the sample artifact is regenerated
only at packaging time). When any gate fails, the hook returns
``{"decision": "block", "reason": ...}`` so Claude Code feeds the failures
back to Claude and the turn continues.

Loop guard: Claude Code sets ``stop_hook_active`` when a turn is continuing
because of a Stop hook. The hook counts consecutive blocks per session in a
state file and, after ``MAX_CONSECUTIVE_BLOCKS``, lets the turn end with a
visible warning for the human instead of blocking forever. A passing run, or
a fresh stop (``stop_hook_active`` false), resets the count.

Recursion guard: checks run with ``PBP_STOP_HOOK_RUNNING=1``; if the hook
starts with that variable set (for example, from inside the test suite it is
running), it exits immediately.

Test-only overrides: ``PBP_STOP_HOOK_CHECKS`` (JSON list of ``[label, argv]``)
and ``PBP_STOP_HOOK_STATE`` (state-file path).

Portability: when installed as a plugin, the hook can fire in a project that is
not a ProofBeforePromise project at all. It then allows silently, because
there are no gates to run. A project counts as foreign only when *none* of
``PROJECT_MARKERS`` exists; if any marker exists (for example, the verifier
was deleted but the ledger remains), the gates run and a missing file fails.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

MAX_CONSECUTIVE_BLOCKS = 3
CHECK_TIMEOUT_SECONDS = 240
OUTPUT_TAIL_LINES = 40
RUNNING_ENV = "PBP_STOP_HOOK_RUNNING"
CHECKS_ENV = "PBP_STOP_HOOK_CHECKS"
STATE_ENV = "PBP_STOP_HOOK_STATE"

DEFAULT_CHECKS: tuple[tuple[str, list[str]], ...] = (
    ("unit tests", [sys.executable, "-m", "unittest", "discover", "-s", "tests"]),
    ("independent citation checker", [sys.executable, "scripts/verify_citations.py"]),
    ("submission verifier", [sys.executable, "scripts/verify_submission.py"]),
)


PROJECT_MARKERS = ("engine.py", "ledger", "scripts/verify_submission.py")


def is_proof_before_promise_project(root: Path) -> bool:
    """True when any ProofBeforePromise marker exists, so a partly deleted project still runs its gates."""
    return any((root / marker).exists() for marker in PROJECT_MARKERS)


def project_root() -> Path:
    """Locate the project from Claude Code's environment or this file's location."""
    configured = os.environ.get("CLAUDE_PROJECT_DIR")
    return Path(configured).resolve() if configured else Path(__file__).resolve().parents[1]


def load_payload(raw: str) -> dict[str, Any]:
    """Parse the hook input; a missing or malformed payload is treated as empty."""
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def configured_checks() -> list[tuple[str, list[str]]]:
    """Return the gates to run, honoring the test-only override."""
    override = os.environ.get(CHECKS_ENV)
    if override:
        return [(str(label), [str(part) for part in argv]) for label, argv in json.loads(override)]
    return [(label, list(argv)) for label, argv in DEFAULT_CHECKS]


def run_check(label: str, argv: list[str], root: Path) -> dict[str, Any]:
    """Run one gate and capture its exit code and the tail of its output."""
    env = {**os.environ, RUNNING_ENV: "1"}
    try:
        result = subprocess.run(argv, cwd=root, env=env, capture_output=True, text=True,
                                timeout=CHECK_TIMEOUT_SECONDS, check=False)
        returncode, output = result.returncode, "\n".join(p for p in (result.stdout, result.stderr) if p)
    except subprocess.TimeoutExpired:
        returncode, output = 124, f"timed out after {CHECK_TIMEOUT_SECONDS}s"
    except OSError as exc:
        returncode, output = 127, f"could not start: {exc}"
    tail = "\n".join(output.strip().splitlines()[-OUTPUT_TAIL_LINES:])
    return {"label": label, "command": " ".join(argv), "returncode": returncode, "output": tail}


def state_path(root: Path) -> Path:
    """Keep loop-guard state out of the tracked tree."""
    override = os.environ.get(STATE_ENV)
    if override:
        return Path(override)
    if (root / ".git").is_dir():
        return root / ".git" / "pbp-stop-hook-state.json"
    digest = hashlib.sha256(str(root).encode("utf-8")).hexdigest()[:12]
    return Path(tempfile.gettempdir()) / f"pbp-stop-hook-{digest}.json"


def read_state(path: Path) -> dict[str, int]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return {str(k): int(v) for k, v in data.items()}
    except (OSError, ValueError, AttributeError):
        return {}


def write_state(path: Path, state: dict[str, int]) -> None:
    try:
        path.write_text(json.dumps(state, sort_keys=True), encoding="utf-8")
    except OSError:
        pass  # The guard degrades to stop_hook_active semantics if state is unwritable.


def failure_report(failures: list[dict[str, Any]], attempt: int) -> str:
    """Explain exactly which gates failed and what they printed."""
    sections = [
        f"ProofBeforePromise verification failed (block {attempt} of {MAX_CONSECUTIVE_BLOCKS}). "
        "Fix the cause — do not weaken, skip, or delete a check — then finish the turn."
    ]
    for item in failures:
        sections.append(f"✗ {item['label']} (exit {item['returncode']})\n$ {item['command']}\n{item['output']}")
    return "\n\n".join(sections)


def decide(payload: dict[str, Any], failures: list[dict[str, Any]], state: dict[str, int]) -> tuple[dict[str, Any] | None, dict[str, int]]:
    """Return the hook response (None to allow silently) and the updated state."""
    session = str(payload.get("session_id") or "unknown-session")
    state = dict(state)
    previous = state.get(session, 0) if payload.get("stop_hook_active") else 0
    if not failures:
        state.pop(session, None)
        return None, state
    if previous >= MAX_CONSECUTIVE_BLOCKS:
        state.pop(session, None)
        labels = ", ".join(item["label"] for item in failures)
        return {
            "systemMessage": (
                f"⚠ ProofBeforePromise checks still failing after {MAX_CONSECUTIVE_BLOCKS} attempts ({labels}). "
                "The turn is ending so a human can intervene. Do not treat this work as verified."
            )
        }, state
    state[session] = previous + 1
    return {"decision": "block", "reason": failure_report(failures, previous + 1)}, state


def main() -> int:
    if os.environ.get(RUNNING_ENV):
        return 0
    payload = load_payload(sys.stdin.read())
    root = project_root()
    if not is_proof_before_promise_project(root):
        return 0
    results = [run_check(label, argv, root) for label, argv in configured_checks()]
    failures = [item for item in results if item["returncode"] != 0]
    path = state_path(root)
    response, state = decide(payload, failures, read_state(path))
    write_state(path, state)
    if response is not None:
        print(json.dumps(response))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
